"""
export_app_data.py · Build the JSON payload the Next.js app consumes.

We bundle:
  - meta: dataset summary + overturn rates by role
  - validation_metrics: per-level Brier / log loss / AUC on both splits
  - challenges_sample: a sample of labeled challenges with each level's
                       P(overturn) prediction, plus enough state for the
                       Pitch Lab nearest-neighbor lookup
  - empirical_zone: 2D grid of (plate_x, plate_z_norm) -> P(called strike)
                    computed from L4's spatial logistic, for the heatmap
  - policy_surface: (challenges_left, remaining_pitches) -> threshold
  - tango_breakeven: comparison curve for the policy explorer
  - catcher_skill: ranked table for the catcher leaderboard
  - manager_audit: per-team summary for the audit table

All values are clean JSON (no NaN, no Inf, integer types coerced).
"""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import models as _models  # noqa: F401
from models import (  # noqa
    L0Model,
    L1Model,
    L2Model,
    L3Model,
    L4Model,
    L5Model,
    L6Model,
    predict_l1, predict_l2, predict_l3, predict_l4, predict_l5, predict_l6,
    predict_empirical_strike_prob,
)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

SAMPLE_TARGET = 800  # how many challenges to ship in the sample (max)


def _clean(o):
    if isinstance(o, float):
        if np.isnan(o) or np.isinf(o):
            return None
        return o
    if isinstance(o, (np.floating,)):
        v = float(o)
        return None if (np.isnan(v) or np.isinf(v)) else v
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return [_clean(x) for x in o.tolist()]
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    if hasattr(o, "isoformat"):
        return str(o)
    return o


def build_empirical_zone(l4: L4Model) -> list[dict]:
    """Compute P(called strike) for a 2D grid of (plate_x, plate_z_norm)."""
    xs = np.linspace(-1.5, 1.5, 25)
    zs = np.linspace(-0.5, 1.5, 25)
    rows = []
    for x in xs:
        for z in zs:
            # Synthesize a DataFrame row for predict_empirical_strike_prob.
            df = pd.DataFrame({
                "plate_x": [x],
                "plate_z": [z * (3.2 - 1.6) + 1.6],
                "sz_top": [3.2],
                "sz_bot": [1.6],
            })
            p = predict_empirical_strike_prob(l4, df)[0]
            rows.append({"plate_x": float(x), "plate_z_norm": float(z), "p_strike": float(p)})
    return rows


def main() -> None:
    print("Loading inputs...")
    pred = pd.read_parquet(DATA / "predictions.parquet")
    pred["game_date"] = pd.to_datetime(pred["game_date"]).dt.strftime("%Y-%m-%d")
    features = pd.read_parquet(DATA / "features.parquet")
    features["game_date"] = pd.to_datetime(features["game_date"]).dt.strftime("%Y-%m-%d")
    metrics = json.loads((DATA / "validation_metrics.json").read_text())
    surface = pd.read_parquet(DATA / "policy_surface.parquet")
    audit = pd.read_parquet(DATA / "manager_audit.parquet")

    with open(DATA / "models.pkl", "rb") as f:
        models = pickle.load(f)
    l4 = models["l4"]

    # Sample the challenges: keep ALL holdout + a uniform sample from train
    holdout = pred[pred["split"] == "holdout"].copy()
    train = pred[pred["split"] == "train"].copy()
    if len(train) > SAMPLE_TARGET - len(holdout):
        train_keep = train.sample(n=SAMPLE_TARGET - len(holdout), random_state=42).copy()
    else:
        train_keep = train
    sample = pd.concat([holdout, train_keep], ignore_index=True)
    sample = sample.sort_values("game_date").reset_index(drop=True)

    sample_records = []
    for _, r in sample.iterrows():
        sample_records.append({
            "game_pk": int(r["game_pk"]),
            "game_date": str(r["game_date"]),
            "inning": int(r["inning"]) if pd.notna(r["inning"]) else None,
            "balls": int(r["balls"]) if pd.notna(r["balls"]) else None,
            "strikes": int(r["strikes"]) if pd.notna(r["strikes"]) else None,
            "outs": int(r["outs"]) if pd.notna(r["outs"]) else None,
            "plate_x": float(r["plate_x"]) if pd.notna(r["plate_x"]) else None,
            "plate_z": float(r["plate_z"]) if pd.notna(r["plate_z"]) else None,
            "sz_top": float(r["sz_top"]) if pd.notna(r["sz_top"]) else None,
            "sz_bot": float(r["sz_bot"]) if pd.notna(r["sz_bot"]) else None,
            "original_call_code": str(r["original_call_code"]) if pd.notna(r["original_call_code"]) else None,
            "challenger_role": str(r["challenger_role"]) if pd.notna(r["challenger_role"]) else "UNKNOWN",
            "challenger_name": str(r["challenger_name"]) if pd.notna(r["challenger_name"]) else None,
            "batter_name": str(r["batter_name"]) if pd.notna(r["batter_name"]) else None,
            "pitcher_name": str(r["pitcher_name"]) if pd.notna(r["pitcher_name"]) else None,
            "overturned": int(r["overturned"]),
            "split": str(r["split"]),
            "p_L0": float(r["p_L0"]),
            "p_L1": float(r["p_L1"]),
            "p_L2": float(r["p_L2"]),
            "p_L3": float(r["p_L3"]),
            "p_L4": float(r["p_L4"]),
            "p_L5": float(r["p_L5"]),
            "p_L6": float(r["p_L6"]),
        })

    # Empirical zone heatmap
    emp_zone = build_empirical_zone(l4)

    # Policy surface
    policy_rows = [
        {
            "challenges_left": int(r["challenges_left"]),
            "remaining_pitches": int(r["remaining_pitches"]),
            "best_threshold": float(r["best_threshold"]),
            "best_value": float(r["best_value"]),
        }
        for _, r in surface.iterrows()
    ]
    # Tango baseline for comparison
    from policy import tango_breakeven
    tango_rows = [{"rv_swing": rv, "threshold": tango_breakeven(rv)} for rv in np.arange(0.0, 0.85, 0.05)]

    # Catcher skill leaderboard. Aggregate by catcher challenger.
    catchers = features[features["challenger_role"] == "CATCHER"].copy()
    catchers["realized_rv"] = catchers["overturned"] * catchers["call_swing_run_value"]
    catcher_agg = catchers.groupby(["challenger_id", "challenger_name"]).agg(
        n_challenges=("overturned", "size"),
        n_overturns=("overturned", "sum"),
        challenge_value_runs=("realized_rv", "sum"),
    ).reset_index()
    catcher_agg["overturn_rate"] = catcher_agg["n_overturns"] / catcher_agg["n_challenges"]
    catcher_agg = catcher_agg[catcher_agg["n_challenges"] >= 4].copy()
    catcher_rows = [
        {
            "player_id": int(r["challenger_id"]),
            "name": str(r["challenger_name"]),
            "team_abbr": None,
            "n_challenges": int(r["n_challenges"]),
            "n_overturns": int(r["n_overturns"]),
            "overturn_rate": float(r["overturn_rate"]),
            "challenge_value_runs": float(r["challenge_value_runs"]),
            "framing_value_runs": None,
        }
        for _, r in catcher_agg.iterrows()
    ]

    # Manager audit per team
    team_id_to_name: dict[int, str] = {}
    for col_id, col_name in [("home_team_id", "home_team"), ("away_team_id", "away_team")]:
        sub = features[[col_id, col_name]].dropna()
        for tid, tname in zip(sub[col_id].astype(int), sub[col_name]):
            team_id_to_name[int(tid)] = str(tname)

    team_summary = audit.groupby("challenge_team_id").agg(
        n_challenges=("overturned", "size"),
        n_overturned=("overturned", "sum"),
        realized_runs=("realized_value", "sum"),
        avg_p_overturn=("p_overturn", "mean"),
        pct_above_threshold=("above_threshold", "mean"),
        challenge_ev=("challenge_ev", "sum"),
    ).reset_index()
    # EV delta vs policy: realized - what the policy's expected value would have been
    team_summary["ev_delta_vs_policy"] = team_summary["realized_runs"] - team_summary["challenge_ev"]
    audit_rows = [
        {
            "team_id": int(r["challenge_team_id"]),
            "team_name": team_id_to_name.get(int(r["challenge_team_id"]), f"team_{int(r['challenge_team_id'])}"),
            "n_challenges": int(r["n_challenges"]),
            "n_overturned": int(r["n_overturned"]),
            "realized_runs": float(r["realized_runs"]),
            "avg_p_overturn": float(r["avg_p_overturn"]),
            "pct_above_threshold": float(r["pct_above_threshold"]),
            "ev_delta_vs_policy": float(r["ev_delta_vs_policy"]),
        }
        for _, r in team_summary.iterrows()
    ]

    # Meta
    role_rate = (
        features.groupby("challenger_role")["overturned"].mean().to_dict()
    )
    train_start, train_end = (
        pred[pred["split"] == "train"]["game_date"].min(),
        pred[pred["split"] == "train"]["game_date"].max(),
    )
    holdout_start, holdout_end = (
        pred[pred["split"] == "holdout"]["game_date"].min(),
        pred[pred["split"] == "holdout"]["game_date"].max(),
    )

    pitches_count_path = DATA / "pitches_raw.parquet"
    n_pitches = 0
    if pitches_count_path.exists():
        n_pitches = len(pd.read_parquet(pitches_count_path, columns=["game_pk"]))

    payload = {
        "meta": {
            "n_pitches": int(n_pitches),
            "n_challenges": int(len(features)),
            "train_end": metrics["train_end"],
            "holdout_start": metrics["holdout_start"],
            "train_range": [str(train_start), str(train_end)],
            "holdout_range": [str(holdout_start), str(holdout_end)],
            "overall_overturn_rate": float(features["overturned"].mean()),
            "overturn_rate_by_role": {str(k): float(v) for k, v in role_rate.items()},
        },
        "validation_metrics": {
            "train": metrics["train"],
            "holdout": metrics["holdout"],
        },
        "challenges_sample": sample_records,
        "empirical_zone": emp_zone,
        "policy_surface": policy_rows,
        "tango_breakeven": tango_rows,
        "catcher_skill": catcher_rows,
        "manager_audit": audit_rows,
    }
    cleaned = _clean(payload)

    # Write into both data/ (canonical) and the Next.js public/
    out_path = DATA / "app_data.json"
    public_path = ROOT / "app" / "public" / "app_data.json"
    public_path.parent.mkdir(parents=True, exist_ok=True)
    blob = json.dumps(cleaned, separators=(",", ":"), allow_nan=False)
    out_path.write_text(blob)
    public_path.write_text(blob)
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"Wrote {out_path} ({size_mb:.2f} MB)")
    print(f"Wrote {public_path}")
    print(f"  challenges_sample: {len(sample_records)}")
    print(f"  empirical_zone cells: {len(emp_zone)}")
    print(f"  policy_surface cells: {len(policy_rows)}")
    print(f"  catcher_skill rows: {len(catcher_rows)}")
    print(f"  manager_audit rows: {len(audit_rows)}")


if __name__ == "__main__":
    main()
