"""
01_eda.py · Probe the 2026 ABS challenge schema.

Pulls a small sample (one regular-season day) of MLB Stats API feed/live
data, parses pitch + challenge rows, and prints:

  - Total games / pitches / challenges
  - Per-pitch challenge rate
  - Overturn rate (the league prior; should be ~50%)
  - Challenger role breakdown (batter / catcher / pitcher)
  - Call code distribution on challenged pitches (B vs S; should match the
    "called the wrong way for the challenging team" pattern)
  - A few example challenge rows

This is the schema sanity check before we go fetch the entire training
window. If anything looks wrong, we catch it here.

Writes:
  data/eda_sample_pitches.parquet
  data/eda_sample_challenges.parquet
  data/eda_summary.json
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

from _parse import parse_feed
from _savant import game_feed, games_on_date

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(parents=True, exist_ok=True)

PROBE_DATES = [
    "2026-04-15",  # MLB regular season
    "2026-03-15",  # spring training 2026
]


def main() -> None:
    all_pitches: list[dict] = []
    all_challenges: list[dict] = []

    for date in PROBE_DATES:
        print(f"\n=== Fetching {date} ===")
        games = games_on_date(date, game_types=("R", "S"))
        print(f"  {len(games)} games")
        for g in games:
            try:
                feed = game_feed(int(g["gamePk"]))
            except Exception as e:
                print(f"  skip game {g['gamePk']}: {e}")
                continue
            pitches, challenges = parse_feed(feed)
            all_pitches.extend(pitches)
            all_challenges.extend(challenges)
            time.sleep(0.4)  # polite
        print(f"  cumulative pitches={len(all_pitches)} challenges={len(all_challenges)}")

    pitches_df = pd.DataFrame(all_pitches)
    chal_df = pd.DataFrame(all_challenges)

    pitches_df.to_parquet(DATA / "eda_sample_pitches.parquet", index=False)
    chal_df.to_parquet(DATA / "eda_sample_challenges.parquet", index=False)

    print("\n=== Summary ===")
    print(f"pitches: {len(pitches_df):,}")
    print(f"challenged pitches: {len(chal_df):,}")
    if len(chal_df):
        print(f"overturn rate: {chal_df['overturned'].mean():.1%}")
        print(f"challenger role breakdown:")
        print(chal_df["challenger_role"].value_counts().to_string())
        print(f"call code on challenged pitches:")
        print(chal_df["call_code"].value_counts().to_string())
        print("\nfirst 5 challenge rows:")
        cols = [
            "game_date", "inning", "balls", "strikes", "outs",
            "batter_name", "pitcher_name",
            "challenger_name", "challenger_role",
            "call_desc", "plate_x", "plate_z", "sz_top", "sz_bot",
            "outcome",
        ]
        cols = [c for c in cols if c in chal_df.columns]
        print(chal_df[cols].head(5).to_string())

    summary = {
        "probe_dates": PROBE_DATES,
        "n_pitches": int(len(pitches_df)),
        "n_challenges": int(len(chal_df)),
        "overturn_rate": float(chal_df["overturned"].mean()) if len(chal_df) else None,
        "challenger_role_counts": chal_df["challenger_role"].value_counts().to_dict() if len(chal_df) else {},
        "challenge_rate_per_pitch": float(len(chal_df) / max(len(pitches_df), 1)),
        "call_codes_on_challenges": chal_df["call_code"].value_counts().to_dict() if len(chal_df) else {},
        "original_call_codes_on_challenges": chal_df["original_call_code"].value_counts().to_dict() if len(chal_df) and "original_call_code" in chal_df.columns else {},
        "outcome_counts": chal_df["outcome"].value_counts().to_dict() if len(chal_df) else {},
    }
    with (DATA / "eda_summary.json").open("w") as f:
        json.dump(summary, f, indent=2, default=float)
    print(f"\nWrote {DATA / 'eda_summary.json'}")


if __name__ == "__main__":
    main()
