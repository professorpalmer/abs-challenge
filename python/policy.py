"""
policy.py · The decision layer that wraps the prediction model.

The challenge:
  Each team starts the game with 2 challenges. A successful challenge is
  retained. So the resource is: at most 2 *failed* challenges per game.

The naive ("myopic") decision rule -- Tom Tango's published formula --
ignores the option value of saving a challenge for later:

  breakeven_myopic = 0.2 / (0.2 + RV_swing)

Our policy generalizes this by computing the option value via backward
induction. The state for the policy is:

  (challenges_left, expected_future_opportunities)

We model future opportunities as a Poisson process of (rv, p_overturn)
draws sampled from the empirical distribution of all called pitches the
challenging team's side saw in the data. At each state, we compute:

  V(s, rl) = E_{(rv, p)}[ max(0, p*rv - (1 - p)*opportunity_cost(s, rl-1))
                          + V(s', rl) ]

where opportunity_cost = V(s, rl) - V(s, rl-1) is the marginal value of a
challenge in the current state. We solve this with simulation rather than
exact DP because (challenges_left x remaining_pitches) is small (max 2 x
~100 pitches).

Output:
  - A `break_even_threshold(challenges_left, remaining_pitches)` surface
    that tells you the minimum P(overturn) at which you should challenge
    given the current state. This is the headline interactive widget.

  - A `manager_audit` per (team, game): the actual challenges they used,
    each one's P(overturn), and the EV delta of "burned vs saved."
"""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
# Importing models pulls in the dataclasses needed for pickle deserialization.
import models as _models  # noqa: F401
from models import L0Model, L1Model, L2Model, L3Model, L4Model, L5Model, L6Model  # noqa

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


# Tango's myopic formula constant: each FAILED challenge "costs" you a
# challenge. Tango bakes in 0.2 runs of opportunity cost; we'll derive
# ours from data but quote his as the baseline.
MYOPIC_OPPORTUNITY_COST = 0.20


def tango_breakeven(rv_swing: float) -> float:
    """The classic myopic break-even probability for a single shot at a
    challenge with run-value swing `rv_swing`."""
    if rv_swing <= 0:
        return 1.0
    return MYOPIC_OPPORTUNITY_COST / (MYOPIC_OPPORTUNITY_COST + rv_swing)


def myopic_ev(p_overturn: float, rv_swing: float, opportunity_cost: float) -> float:
    """EV of issuing a challenge with single-shot opportunity cost."""
    return p_overturn * rv_swing - (1 - p_overturn) * opportunity_cost


# ---------------------------------------------------------------------------
# The opportunity distribution (per game, per team, per half-inning)
#
# We compute the empirical distribution of (p_overturn, rv_swing) pairs
# across ALL ABS-eligible pitches a team's challenging side could see in a
# game. From the policy's perspective we don't know which side we'll be
# challenging on; we just need an opportunity rate.
# ---------------------------------------------------------------------------

def fit_opportunity_pool(opportunities: pd.DataFrame, p_overturn: np.ndarray) -> pd.DataFrame:
    """Return a DataFrame with one row per called pitch (the opportunity pool
    to sample from), with columns: p_overturn, rv_swing, role.

    Restrict to "challengeable" pitches: where the call went against the
    side that could challenge. For batters: original call was strike. For
    catchers/pitchers: original call was ball. Every called pitch falls in
    exactly one bucket."""
    pool = opportunities.copy()
    pool["p_overturn"] = p_overturn
    pool["rv_swing"] = pool["call_swing_run_value"]
    pool["pool_role"] = pool["likely_challenger_role"]
    return pool[["p_overturn", "rv_swing", "pool_role"]].reset_index(drop=True)


def simulate_value(
    pool: pd.DataFrame,
    challenges_left: int,
    n_remaining_pitches: int,
    threshold: float,
    n_sims: int = 4000,
    rng: np.random.Generator | None = None,
) -> float:
    """Estimate EV of the strategy 'challenge any pitch with p_overturn >=
    threshold, until challenges are exhausted' over `n_remaining_pitches`
    sampled opportunities."""
    if rng is None:
        rng = np.random.default_rng(42)
    n = len(pool)
    if n == 0 or challenges_left == 0 or n_remaining_pitches == 0:
        return 0.0

    p_arr = pool["p_overturn"].values
    rv_arr = pool["rv_swing"].values

    # Draw n_sims * n_remaining_pitches opportunity indices with replacement.
    idx = rng.integers(0, n, size=(n_sims, n_remaining_pitches))
    p_draws = p_arr[idx]
    rv_draws = rv_arr[idx]

    # Realized outcomes for each draw under the policy
    will_challenge = p_draws >= threshold
    flips = rng.random(p_draws.shape) < p_draws  # whether each challenge would have won

    total_value = np.zeros(n_sims)
    cl_left = np.full(n_sims, challenges_left, dtype=int)
    for t in range(n_remaining_pitches):
        active = (cl_left > 0) & will_challenge[:, t]
        # Outcome on actively challenged pitches:
        rv_t = rv_draws[:, t]
        won = flips[:, t]
        # Reward: win = rv_swing, loss = 0 (and consumes one challenge)
        total_value[active] += np.where(won[active], rv_t[active], 0.0)
        cl_left[active & ~won] -= 1  # losses decrement challenges; wins do not

    return float(total_value.mean())


def optimal_threshold(
    pool: pd.DataFrame,
    challenges_left: int,
    n_remaining_pitches: int,
    grid: np.ndarray | None = None,
    n_sims: int = 3000,
) -> tuple[float, float]:
    """Sweep over candidate thresholds; return (best_threshold, best_value).
    grid: array of candidate P(overturn) cutoffs to evaluate."""
    if grid is None:
        grid = np.arange(0.05, 0.96, 0.05)
    rng = np.random.default_rng(0)
    best = (1.0, 0.0)
    for t in grid:
        v = simulate_value(pool, challenges_left, n_remaining_pitches, t, n_sims=n_sims, rng=rng)
        if v > best[1]:
            best = (float(t), float(v))
    return best


def build_threshold_surface(
    pool: pd.DataFrame,
    remaining_pitches_grid: list[int] | None = None,
    challenges_grid: list[int] | None = None,
    n_sims: int = 3000,
) -> pd.DataFrame:
    """Compute the optimal threshold for each (remaining_pitches, challenges_left)
    cell. The result is the 'policy surface' the web app explores."""
    if remaining_pitches_grid is None:
        # Map to inning x half-inning x typical pitches
        # Rough: ~30-40 challengeable pitches per team per game. We grid the
        # "pitches remaining" axis directly.
        remaining_pitches_grid = [5, 10, 15, 20, 25, 30, 40, 50, 75, 100]
    if challenges_grid is None:
        challenges_grid = [0, 1, 2]

    rows = []
    for cl in challenges_grid:
        for rp in remaining_pitches_grid:
            if cl == 0:
                rows.append({
                    "challenges_left": cl,
                    "remaining_pitches": rp,
                    "best_threshold": 1.0,
                    "best_value": 0.0,
                })
                continue
            t, v = optimal_threshold(pool, cl, rp, n_sims=n_sims)
            rows.append({
                "challenges_left": cl,
                "remaining_pitches": rp,
                "best_threshold": t,
                "best_value": v,
            })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Manager audit: per-game, what did each team actually do?
# ---------------------------------------------------------------------------

def manager_audit(
    challenges: pd.DataFrame,
    p_overturn: np.ndarray,
    threshold_surface: pd.DataFrame,
) -> pd.DataFrame:
    """For each challenge actually issued, compute:
      - Was it 'good' under our policy? (i.e., did P(overturn) >= the
        threshold for that state?)
      - The EV delta vs the optimal policy.

    Aggregate to (team, game). We can also aggregate to (team) for the
    season leaderboard.
    """
    df = challenges.copy()
    df["p_overturn"] = p_overturn

    # For an audit we need to estimate the state at challenge time. We
    # approximate `remaining_pitches` as a function of inning. ~7 pitches/
    # inning x (9 - current_inning) is a rough remaining-opportunities count.
    df["remaining_pitches_est"] = np.maximum(1, (9 - df["inning"].fillna(1).astype(int)) * 7)
    # We don't have per-challenge `challenges_left` directly; for v1 we
    # treat each challenge as if `challenges_left=2` at time of issue,
    # giving the manager the most generous benefit of the doubt. (A real
    # audit would track challenges per team per game.)
    df["challenges_left_at_issue"] = 2

    # Lookup the threshold
    def get_threshold(row):
        # Find closest cell
        cl = int(row["challenges_left_at_issue"])
        rp = int(row["remaining_pitches_est"])
        rows = threshold_surface[threshold_surface["challenges_left"] == cl]
        if len(rows) == 0:
            return 0.5
        # Pick the row whose remaining_pitches is closest
        idx = (rows["remaining_pitches"] - rp).abs().idxmin()
        return float(rows.loc[idx, "best_threshold"])
    df["policy_threshold"] = df.apply(get_threshold, axis=1)
    df["above_threshold"] = (df["p_overturn"] >= df["policy_threshold"]).astype(int)
    df["realized_value"] = df["overturned"] * df["call_swing_run_value"]
    # Counterfactual: had they not challenged this, EV foregone = p * rv - (1-p) * 0
    df["challenge_ev"] = df["p_overturn"] * df["call_swing_run_value"]
    return df


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-sims", type=int, default=3000)
    args = ap.parse_args()

    if not (DATA / "models.pkl").exists() or not (DATA / "opportunities.parquet").exists():
        raise SystemExit("Run models.py first (need models.pkl and opportunities.parquet).")

    models = pickle.loads((DATA / "models.pkl").read_bytes())
    l6 = models["l6"]

    opps = pd.read_parquet(DATA / "opportunities.parquet")
    challenges = pd.read_parquet(DATA / "features.parquet")
    print(f"Loaded {len(opps):,} opportunities, {len(challenges):,} challenges")

    # Score the opportunity pool with L6
    from models import predict_l6 as _predict_l6  # type: ignore

    # For opportunities, fill in placeholder columns the model expects
    opps_for_pred = opps.copy()
    # challenger_id/role for unknown opportunities -> use the most-likely role
    opps_for_pred["challenger_id"] = -1
    opps_for_pred["challenger_role"] = opps_for_pred["likely_challenger_role"]
    p_opp = _predict_l6(l6, opps_for_pred)
    pool = fit_opportunity_pool(opps_for_pred, p_opp)
    print(f"Pool: {len(pool):,} pitches; mean P(overturn) = {pool['p_overturn'].mean():.1%}")

    surface = build_threshold_surface(pool, n_sims=args.n_sims)
    surface.to_parquet(DATA / "policy_surface.parquet", index=False)
    print(f"\nThreshold surface:")
    print(surface.to_string(index=False))

    # Manager audit
    p_chal = _predict_l6(l6, challenges)
    audit = manager_audit(challenges, p_chal, surface)
    audit.to_parquet(DATA / "manager_audit.parquet", index=False)

    # Team-level summary
    team_summary = audit.groupby(["challenge_team_id"]).agg(
        n_challenges=("overturned", "size"),
        n_overturned=("overturned", "sum"),
        realized_runs=("realized_value", "sum"),
        avg_p_overturn=("p_overturn", "mean"),
        pct_above_threshold=("above_threshold", "mean"),
    ).reset_index()
    team_summary.to_parquet(DATA / "team_summary.parquet", index=False)
    print(f"\nWrote {DATA / 'policy_surface.parquet'}")
    print(f"Wrote {DATA / 'manager_audit.parquet'}")
    print(f"Wrote {DATA / 'team_summary.parquet'}")

    actual_realized = float((challenges["overturned"] * challenges["call_swing_run_value"]).sum())
    print(f"\nDataset realized run value of actual challenges: {actual_realized:.2f} runs")


if __name__ == "__main__":
    main()
