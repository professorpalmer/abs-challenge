"""
_savant.py · Shared HTTP helpers for MLB Stats API and Baseball Savant.

Two endpoints we lean on:
  - https://statsapi.mlb.com/api/v1/schedule           list games by date
  - https://statsapi.mlb.com/api/v1.1/game/{pk}/feed/live   full PBP with
    per-pitch hasReview flag (the ABS challenge label)

Plus Savant's pitch CSV endpoint for fast bulk pulls of pitch-level features.
We mostly stick to MLB Stats API because that's where the challenge flag lives.
"""
from __future__ import annotations

import time
from typing import Iterable

import requests

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; abs-challenge-project)"}
STATSAPI = "https://statsapi.mlb.com"
SAVANT = "https://baseballsavant.mlb.com"


def get_json(url: str, params: dict | None = None, retries: int = 3, sleep: float = 1.0) -> dict:
    """GET JSON with retries and polite spacing."""
    last_err = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=90)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            last_err = e
            time.sleep(sleep * (2**attempt))
    raise RuntimeError(f"GET {url} failed after {retries} retries: {last_err}")


def games_on_date(date_iso: str, game_types: Iterable[str] = ("R", "S")) -> list[dict]:
    """List games (id + meta) on a given date. game_types: R=regular, S=spring training."""
    out: list[dict] = []
    for gt in game_types:
        data = get_json(
            f"{STATSAPI}/api/v1/schedule",
            params={"sportId": 1, "date": date_iso, "gameType": gt},
        )
        for d in data.get("dates", []):
            for g in d.get("games", []):
                out.append({
                    "gamePk": g["gamePk"],
                    "gameDate": d["date"],
                    "gameType": g.get("gameType"),
                    "status": g.get("status", {}).get("abstractGameState"),
                    "home": g.get("teams", {}).get("home", {}).get("team", {}).get("name"),
                    "away": g.get("teams", {}).get("away", {}).get("team", {}).get("name"),
                })
    return out


def game_feed(game_pk: int) -> dict:
    """Pull the v1.1 feed/live (full PBP with per-pitch hasReview)."""
    return get_json(f"{STATSAPI}/api/v1.1/game/{game_pk}/feed/live")


def daterange(start_iso: str, end_iso: str):
    """Yield ISO date strings inclusive of both endpoints."""
    import datetime as dt
    s = dt.date.fromisoformat(start_iso)
    e = dt.date.fromisoformat(end_iso)
    cur = s
    while cur <= e:
        yield cur.isoformat()
        cur = cur + dt.timedelta(days=1)
