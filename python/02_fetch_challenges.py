"""
02_fetch_challenges.py · Pull every pitch + ABS challenge from the training
window. Resumable, polite, and partitioned by date.

Training window decision:
  - ST 2026: ABS in all games (system universal). 2026-02-21 to 2026-03-25.
  - Reg 2026: ABS in all games. 2026-03-27 to today.
  - ST 2025: ABS was only in ~60% of games (testbed). Skipped for v1 — adding
    it would mix in unlabeled pitches we can't distinguish from ABS-eligible
    ones without per-game flags. Future work.

Layout:
  data/pitches/{date}.parquet      one parquet per day (resumable)
  data/challenges/{date}.parquet
  data/pitches_raw.parquet         concatenation of all dates (built at end)
  data/challenges.parquet
  data/fetch_log.json              progress / errors

Cost estimate:
  ~85 days * ~15 games * ~3MB JSON = ~4GB raw downloaded
  At ~0.5s/game polite spacing: ~90 minutes total
  Restartable: if interrupted, re-running picks up where it left off.

Run:
  python 02_fetch_challenges.py
  python 02_fetch_challenges.py --start 2026-04-01 --end 2026-04-30 (for slices)
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from _parse import parse_feed
from _savant import daterange, game_feed, games_on_date

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PITCH_DIR = DATA / "pitches"
CHAL_DIR = DATA / "challenges"
PITCH_DIR.mkdir(parents=True, exist_ok=True)
CHAL_DIR.mkdir(parents=True, exist_ok=True)
LOG = DATA / "fetch_log.json"

DEFAULT_START = "2026-02-21"  # ST 2026 begins
DEFAULT_END = None  # auto = today

DAILY_SLEEP = 0.4  # polite between games


def fetch_day(date_iso: str, game_types: tuple[str, ...] = ("R", "S"), verbose: bool = True) -> tuple[int, int]:
    """Fetch all games on a date, write per-day parquet, return (pitches, challenges) counts."""
    pitch_path = PITCH_DIR / f"{date_iso}.parquet"
    chal_path = CHAL_DIR / f"{date_iso}.parquet"

    if pitch_path.exists() and chal_path.exists():
        if verbose:
            p_df = pd.read_parquet(pitch_path)
            c_df = pd.read_parquet(chal_path)
            print(f"  {date_iso}: cached ({len(p_df)} pitches, {len(c_df)} challenges)")
            return len(p_df), len(c_df)

    games = games_on_date(date_iso, game_types=game_types)
    games = [g for g in games if g.get("status") == "Final"]  # completed only
    if verbose:
        print(f"  {date_iso}: {len(games)} games")

    all_pitches: list[dict] = []
    all_challenges: list[dict] = []

    for g in games:
        try:
            feed = game_feed(int(g["gamePk"]))
        except Exception as e:
            if verbose:
                print(f"    skip {g['gamePk']}: {e}")
            continue
        pitches, challenges = parse_feed(feed)
        all_pitches.extend(pitches)
        all_challenges.extend(challenges)
        time.sleep(DAILY_SLEEP)

    p_df = pd.DataFrame(all_pitches)
    c_df = pd.DataFrame(all_challenges)
    if len(p_df):
        p_df.to_parquet(pitch_path, index=False)
    else:
        pd.DataFrame().to_parquet(pitch_path, index=False)
    if len(c_df):
        c_df.to_parquet(chal_path, index=False)
    else:
        pd.DataFrame().to_parquet(chal_path, index=False)
    return len(p_df), len(c_df)


def consolidate() -> None:
    """Concatenate all per-day parquets into pitches_raw.parquet and challenges.parquet."""
    pitch_files = sorted(PITCH_DIR.glob("*.parquet"))
    chal_files = sorted(CHAL_DIR.glob("*.parquet"))
    print(f"Consolidating {len(pitch_files)} pitch files, {len(chal_files)} challenge files...")

    pitch_frames = [pd.read_parquet(f) for f in pitch_files]
    pitch_frames = [df for df in pitch_frames if len(df)]
    chal_frames = [pd.read_parquet(f) for f in chal_files]
    chal_frames = [df for df in chal_frames if len(df)]

    if pitch_frames:
        all_pitches = pd.concat(pitch_frames, ignore_index=True)
        all_pitches.to_parquet(DATA / "pitches_raw.parquet", index=False)
        print(f"  pitches_raw.parquet: {len(all_pitches):,} rows")
    if chal_frames:
        all_chal = pd.concat(chal_frames, ignore_index=True)
        all_chal.to_parquet(DATA / "challenges.parquet", index=False)
        print(f"  challenges.parquet: {len(all_chal):,} rows ({all_chal['overturned'].mean():.1%} overturn rate)")


def main() -> None:
    import datetime as dt
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=DEFAULT_START)
    ap.add_argument("--end", default=DEFAULT_END or dt.date.today().isoformat())
    ap.add_argument("--game-types", nargs="+", default=["R", "S"])
    ap.add_argument("--consolidate-only", action="store_true")
    args = ap.parse_args()

    if args.consolidate_only:
        consolidate()
        return

    log: dict = {}
    if LOG.exists():
        log = json.loads(LOG.read_text())

    total_p = 0
    total_c = 0
    for date_iso in daterange(args.start, args.end):
        try:
            np_, nc = fetch_day(date_iso, game_types=tuple(args.game_types))
            total_p += np_
            total_c += nc
            log[date_iso] = {"pitches": np_, "challenges": nc}
        except Exception as e:
            log[date_iso] = {"error": str(e)}
            print(f"  ERROR on {date_iso}: {e}")
        LOG.write_text(json.dumps(log, indent=2))

    print(f"\nFetch complete. Total: {total_p:,} pitches, {total_c:,} challenges.")
    consolidate()


if __name__ == "__main__":
    main()
