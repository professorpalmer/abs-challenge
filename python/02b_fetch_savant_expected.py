"""
02b_fetch_savant_expected.py · Pull MLB's own "Expected Challenges" leaderboard.

This is the public benchmark we're targeting. Savant publishes per-player-
season aggregates:

  - n_challenges, n_overturns, n_confirms  (actuals)
  - exp_chal, exp_overturns, exp_confirms  (their model's expectations)
  - total_vs_expected, net_for, net_against (run-value-style summaries)
  - rate_overturns                          (observed overturn rate)

Our model produces per-PITCH P(overturn). Summed by player, that's directly
comparable to Savant's exp_overturns. The headline benchmark in the writeup:
how does our aggregated player expectation compare to Savant's on held-out
data?

Endpoints:
  https://baseballsavant.mlb.com/leaderboard/abs-challenges?type=batter&year=2026&csv=true
  https://baseballsavant.mlb.com/leaderboard/abs-challenges?type=catcher&year=2026&csv=true
  https://baseballsavant.mlb.com/leaderboard/abs-challenges?type=pitcher&year=2026&csv=true
  https://baseballsavant.mlb.com/leaderboard/abs-challenges?type=team&year=2026&csv=true

Outputs:
  data/savant_benchmark/{type}_{year}.csv
  data/savant_benchmark.parquet   (consolidated, all roles + both years)
"""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "savant_benchmark"
OUT.mkdir(parents=True, exist_ok=True)

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; abs-challenge-project)"}
URL = "https://baseballsavant.mlb.com/leaderboard/abs-challenges"

ROLES = ["batter", "catcher", "pitcher", "team"]
YEARS = [2026]
# Levels: MLB, AAA. We focus on MLB. (level filter is on the page; csv is
# already filtered to MLB by default.)


def fetch_one(role: str, year: int) -> pd.DataFrame:
    params = {"type": role, "year": str(year), "csv": "true"}
    # Some role/year combos may also need a level= or game_type=. The default
    # MLB regular season is what we want.
    r = requests.get(URL, params=params, headers=UA, timeout=60)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    df.columns = [c.strip().lstrip("\ufeff") for c in df.columns]
    df["role"] = role
    df["year"] = year
    return df


def main() -> None:
    frames: list[pd.DataFrame] = []
    for role in ROLES:
        for year in YEARS:
            try:
                df = fetch_one(role, year)
                path = OUT / f"{role}_{year}.csv"
                df.to_csv(path, index=False)
                print(f"  {role} {year}: {len(df)} rows  -> {path.name}")
                frames.append(df)
            except Exception as e:
                print(f"  {role} {year}: ERROR {e}")

    if frames:
        all_df = pd.concat(frames, ignore_index=True)
        all_df.to_parquet(DATA / "savant_benchmark.parquet", index=False)
        print(f"\nWrote {DATA / 'savant_benchmark.parquet'} ({len(all_df)} rows)")
        # Quick stats
        for role in ROLES:
            sub = all_df[all_df["role"] == role]
            if len(sub):
                n = sub["n_challenges"].sum()
                ov = sub["n_overturns"].sum()
                exp_ov = sub.get("exp_overturns", pd.Series(dtype=float)).sum()
                print(f"  {role}: {len(sub)} entities, {int(n)} challenges, "
                      f"{int(ov)} overturns, savant exp_overturns={exp_ov:.1f}")


if __name__ == "__main__":
    main()
