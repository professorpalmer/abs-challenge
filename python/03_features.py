"""
03_features.py · Per-pitch feature engineering.

Two outputs:

  features.parquet         labeled challenge events with features (for training)
  opportunities.parquet    every called ball/strike with features (for the
                           policy counterfactual; "what if this had been
                           challenged?")

Feature groups:

  Geometry
    plate_x, plate_z, sz_top, sz_bot     raw (kept for the model + the web zone heatmap)
    dx_left, dx_right, dz_top, dz_bot    signed distances to each rulebook edge
    dist_to_edge_signed                  composite signed dist (neg = inside zone)
    in_zone                              rulebook-zone boolean

  Count + situation
    balls, strikes, outs                 raw count/out state
    is_two_strike, is_three_ball
    inning_clamped                       min(inning, 12)
    on_1b, on_2b, on_3b
    n_runners                            sum of base flags
    score_diff_abs                       |home - away|
    score_state                          tie / lead_small / lead_big / trail_small / trail_big

  Pitch
    release_speed
    pfx_x, pfx_z                          movement
    pitch_type_group                      FB / BB / OS
    spin_axis                             (radians or degrees, raw)

  Challenge-only (labels + role)
    original_call_is_strike              for the labeled challenge events
    challenger_role                      BATTER / CATCHER / PITCHER
    call_swing_run_value                 magnitude of the run-value flip
    overturned                           label

  For opportunities, we don't have a challenger; we instead emit the role
  that *would* challenge given the call (BATTER if 'C', CATCHER if 'B' --
  the catcher is the most common fielding-side challenger).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from _zones import PLATE_HALF_WIDTH_FT, signed_distance_to_zone
from _re288 import call_swing_run_value

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


FB_TYPES = {"FF", "SI", "FT", "FC"}     # four-seam, sinker, two-seam, cutter
BB_TYPES = {"SL", "CU", "KC", "ST", "SV", "SC", "CS"}  # sliders, curves, sweeper, slurve
OS_TYPES = {"CH", "FS", "KN", "EP"}     # change, splitter, knuckle, eephus


def pitch_group(pt: str | None) -> str:
    if pt is None or (isinstance(pt, float) and np.isnan(pt)):
        return "UNK"
    pt = str(pt).upper().strip()
    if pt in FB_TYPES:
        return "FB"
    if pt in BB_TYPES:
        return "BB"
    if pt in OS_TYPES:
        return "OS"
    return "UNK"


def score_state(score_diff: float) -> str:
    """Bucket the offense's score situation."""
    if pd.isna(score_diff):
        return "unk"
    if score_diff == 0:
        return "tie"
    if abs(score_diff) <= 1:
        return ("lead_small" if score_diff > 0 else "trail_small")
    if abs(score_diff) <= 3:
        return ("lead_mid" if score_diff > 0 else "trail_mid")
    return ("lead_big" if score_diff > 0 else "trail_big")


def base_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add the geometry + count/situation + pitch features common to both
    challenge events and the broader opportunity universe."""
    out = df.copy()
    out = out.dropna(subset=["plate_x", "plate_z", "sz_top", "sz_bot"]).copy()

    z = signed_distance_to_zone(
        out["plate_x"].values,
        out["plate_z"].values,
        out["sz_top"].values,
        out["sz_bot"].values,
    )
    for k, v in z.items():
        out[k] = v

    out["is_two_strike"] = (out["strikes"] >= 2).astype(int)
    out["is_three_ball"] = (out["balls"] >= 3).astype(int)
    out["is_full_count"] = ((out["balls"] >= 3) & (out["strikes"] >= 2)).astype(int)
    out["inning_clamped"] = np.minimum(out["inning"].fillna(1), 12).astype(int)
    out["n_runners"] = out[["on_1b", "on_2b", "on_3b"]].sum(axis=1).astype(int)
    out["pitch_type_group"] = out["pitch_type"].apply(pitch_group)

    return out


def build_challenge_features(challenges: pd.DataFrame) -> pd.DataFrame:
    out = base_features(challenges)
    if "original_call_code" in out.columns:
        out["original_call_is_strike"] = (out["original_call_code"] == "C").astype(int)
    out["call_swing_run_value"] = out.apply(
        lambda r: call_swing_run_value(
            r.get("original_call_code") or "B",
            int(r["balls"]),
            int(r["strikes"]),
        ),
        axis=1,
    )
    return out


def build_opportunity_features(pitches: pd.DataFrame) -> pd.DataFrame:
    """For the policy counterfactual: every called ball/strike is a potential
    challenge opportunity. We tag who *would* challenge by call sign."""
    # Restrict to called pitches (B or C). Other call codes are swings, hits,
    # etc., which aren't ABS-eligible.
    opp = pitches[pitches["call_code"].isin(["B", "C"])].copy()
    opp = base_features(opp)
    opp["original_call_code"] = opp["call_code"]
    opp["original_call_is_strike"] = (opp["original_call_code"] == "C").astype(int)
    # Who would challenge? Batters challenge called strikes; catchers most
    # often challenge called balls. We tag the most-likely role.
    opp["likely_challenger_role"] = np.where(opp["original_call_code"] == "C", "BATTER", "CATCHER")
    opp["call_swing_run_value"] = opp.apply(
        lambda r: call_swing_run_value(r["original_call_code"], int(r["balls"]), int(r["strikes"])),
        axis=1,
    )
    return opp


def main() -> None:
    ch_path = DATA / "challenges.parquet"
    pi_path = DATA / "pitches_raw.parquet"
    if not ch_path.exists() or not pi_path.exists():
        raise SystemExit(
            f"Missing inputs. Expected {ch_path} and {pi_path}. "
            f"Run 02_fetch_challenges.py first."
        )

    challenges = pd.read_parquet(ch_path)
    pitches = pd.read_parquet(pi_path)
    print(f"Loaded {len(challenges):,} challenges, {len(pitches):,} pitches.")

    feats = build_challenge_features(challenges)
    feats.to_parquet(DATA / "features.parquet", index=False)
    print(f"  features.parquet: {len(feats):,} rows, {len(feats.columns)} cols")

    opps = build_opportunity_features(pitches)
    opps.to_parquet(DATA / "opportunities.parquet", index=False)
    print(f"  opportunities.parquet: {len(opps):,} rows")

    # Summary
    print(f"\n  Overall overturn rate: {feats['overturned'].mean():.1%}")
    print(f"  Inside-zone challenge rate: "
          f"{(feats['in_zone']).mean():.1%}")
    print(f"  Inside-zone overturn rate: "
          f"{feats[feats['in_zone']]['overturned'].mean():.1%}")
    print(f"  Outside-zone overturn rate: "
          f"{feats[~feats['in_zone']]['overturned'].mean():.1%}")
    print(f"  By challenger role:")
    print(feats.groupby("challenger_role")["overturned"].agg(["count", "mean"]).to_string())
    print(f"  By original call:")
    print(feats.groupby("original_call_code")["overturned"].agg(["count", "mean"]).to_string())


if __name__ == "__main__":
    main()
