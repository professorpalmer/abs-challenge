"""
_parse.py · Turn one MLB Stats API feed/live blob into rows of pitches and
ABS challenge events.

ABS challenge identification (verified empirically against 2026 data):

  play["about"]["hasReview"] == True
    AND play["result"]["description"] matches "<player> challenged (pitch result), ..."
    AND play["reviewDetails"]["reviewType"] is set
    -> this is an ABS pitch challenge

The label:
  play["reviewDetails"]["isOverturned"]  -> True if challenge succeeded, else False

The challenger (cleanly):
  play["reviewDetails"]["player"]["id"]    -> challenger player ID
  play["reviewDetails"]["challengeTeamId"] -> challenging team ID

The challenged pitch:
  The LAST pitch in playEvents whose details.call.code is in {B, C} (called ball
  or called strike). ABS rules require challenges be initiated immediately after
  the call, so the challenged pitch is the most recent called pitch in the play.

The original call (what the ump said before the challenge):
  If isOverturned: original call is the FLIP of the displayed call.
  Else: original call IS the displayed call.

We classify challenger_role by comparing reviewDetails.player.id to the
batter/pitcher IDs. ABS allows only batter/catcher/pitcher; the catcher is
inferred by elimination.

We also emit one row per pitch for the larger "opportunity universe" feature
matrix downstream.
"""
from __future__ import annotations

import re
from typing import Any


PITCH_RESULT_RE = re.compile(
    r"challenged \(pitch result\), call on the field was (?P<outcome>confirmed|overturned)",
    re.IGNORECASE,
)


def _coord(pitch_data: dict, key: str) -> float | None:
    coords = (pitch_data or {}).get("coordinates", {}) or {}
    v = coords.get(key)
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _breaks(pitch_data: dict, key: str) -> float | None:
    b = (pitch_data or {}).get("breaks", {}) or {}
    v = b.get(key)
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _pitch_row(
    ev: dict,
    p: dict,
    game_meta: dict,
) -> dict:
    """One pitch row. Shared between the pitches universe and challenge rows."""
    details = ev.get("details", {}) or {}
    pitch_data = ev.get("pitchData", {}) or {}
    count = ev.get("count", {}) or {}
    call = (details.get("call") or {}).get("code")
    call_desc = (details.get("call") or {}).get("description")
    ptype = (details.get("type") or {}).get("code")
    pname = (details.get("type") or {}).get("description")

    about = p.get("about", {}) or {}
    matchup = p.get("matchup", {}) or {}
    batter = matchup.get("batter", {}) or {}
    pitcher = matchup.get("pitcher", {}) or {}

    return {
        **game_meta,
        "inning": about.get("inning"),
        "half": about.get("halfInning"),
        "at_bat_index": about.get("atBatIndex"),
        "pitch_number": ev.get("pitchNumber"),
        "play_event_index": ev.get("index"),
        "play_id": ev.get("playId"),
        "batter_id": batter.get("id"),
        "batter_name": batter.get("fullName"),
        "pitcher_id": pitcher.get("id"),
        "pitcher_name": pitcher.get("fullName"),
        "bat_side": (matchup.get("batSide", {}) or {}).get("code"),
        "pitch_hand": (matchup.get("pitchHand", {}) or {}).get("code"),
        "balls": count.get("balls"),
        "strikes": count.get("strikes"),
        "outs": count.get("outs"),
        "on_1b": 1 if matchup.get("postOnFirst") else 0,
        "on_2b": 1 if matchup.get("postOnSecond") else 0,
        "on_3b": 1 if matchup.get("postOnThird") else 0,
        "call_code": call,
        "call_desc": call_desc,
        "is_strike": bool(details.get("isStrike")),
        "is_ball": bool(details.get("isBall")),
        "is_in_play": bool(details.get("isInPlay")),
        "pitch_type": ptype,
        "pitch_name": pname,
        "release_speed": pitch_data.get("startSpeed"),
        "release_spin_rate": _breaks(pitch_data, "spinRate"),
        "spin_axis": _breaks(pitch_data, "spinDirection"),
        "pfx_x": _coord(pitch_data, "pfxX"),
        "pfx_z": _coord(pitch_data, "pfxZ"),
        "plate_x": _coord(pitch_data, "pX"),
        "plate_z": _coord(pitch_data, "pZ"),
        "sz_top": pitch_data.get("strikeZoneTop"),
        "sz_bot": pitch_data.get("strikeZoneBottom"),
        "extension": pitch_data.get("extension"),
        "release_pos_x": _coord(pitch_data, "x0"),
        "release_pos_y": _coord(pitch_data, "y0"),
        "release_pos_z": _coord(pitch_data, "z0"),
    }


def _find_challenged_pitch(play_events: list[dict]) -> dict | None:
    """Return the last pitch event in the play whose call was a called ball/
    called strike. ABS challenges must come immediately after a call, so the
    challenged pitch is always the most recent called pitch in the play."""
    for ev in reversed(play_events):
        if not ev.get("isPitch"):
            continue
        call = ((ev.get("details") or {}).get("call") or {}).get("code")
        if call in ("B", "C"):
            return ev
    return None


def _challenger_role(challenger_id: int | None, batter_id: int | None, pitcher_id: int | None) -> str:
    """Role inference: ABS allows only batter/catcher/pitcher. By elimination,
    if not batter and not pitcher then catcher."""
    if challenger_id is None:
        return "UNKNOWN"
    if batter_id and challenger_id == batter_id:
        return "BATTER"
    if pitcher_id and challenger_id == pitcher_id:
        return "PITCHER"
    return "CATCHER"


def parse_feed(feed: dict) -> tuple[list[dict], list[dict]]:
    """Return (pitches, challenges) extracted from one game feed/live JSON.

    pitches: every pitch in the game (the opportunity universe)
    challenges: one row per ABS pitch challenge, joined to the challenged
                pitch's features, plus challenger info, original call, outcome
    """
    pitches: list[dict] = []
    challenges: list[dict] = []

    game = feed.get("gameData", {})
    gpk = game.get("game", {}).get("pk")
    game_meta = {
        "game_pk": gpk,
        "game_type": game.get("game", {}).get("type"),
        "game_date": game.get("datetime", {}).get("officialDate"),
        "home_team": game.get("teams", {}).get("home", {}).get("name"),
        "away_team": game.get("teams", {}).get("away", {}).get("name"),
        "home_team_id": game.get("teams", {}).get("home", {}).get("id"),
        "away_team_id": game.get("teams", {}).get("away", {}).get("id"),
        "venue": game.get("venue", {}).get("name"),
        "season": game.get("game", {}).get("season"),
    }

    plays = feed.get("liveData", {}).get("plays", {}).get("allPlays", [])

    for p in plays:
        about = p.get("about", {}) or {}
        review = p.get("reviewDetails") or {}
        result = p.get("result", {}) or {}
        play_events = p.get("playEvents", []) or []

        # Emit pitch rows for every pitch in the play.
        for ev in play_events:
            if ev.get("isPitch"):
                pitches.append(_pitch_row(ev, p, game_meta))

        # Identify ABS pitch challenge.
        has_review = bool(about.get("hasReview"))
        if not has_review:
            continue
        desc = (result.get("description") or "")
        m = PITCH_RESULT_RE.search(desc)
        if not m:
            # has_review but not "pitch result" → it's a replay review (tag play
            # etc.). Skip.
            continue

        challenger = review.get("player") or {}
        challenger_id = challenger.get("id")
        challenger_name = challenger.get("fullName")
        challenge_team_id = review.get("challengeTeamId")
        is_overturned = bool(review.get("isOverturned"))

        matchup = p.get("matchup", {}) or {}
        batter_id = (matchup.get("batter") or {}).get("id")
        pitcher_id = (matchup.get("pitcher") or {}).get("id")
        role = _challenger_role(challenger_id, batter_id, pitcher_id)

        # Find the challenged pitch.
        ch_pitch = _find_challenged_pitch(play_events)
        if ch_pitch is None:
            # Shouldn't happen, but be safe; skip the row.
            continue

        ch_row = _pitch_row(ch_pitch, p, game_meta)

        # Recover the ORIGINAL call (what the ump said before the challenge).
        # If overturned, the displayed call is the flipped one.
        displayed = ch_row["call_code"]
        if is_overturned:
            original_call = "C" if displayed == "B" else "B" if displayed == "C" else displayed
        else:
            original_call = displayed
        ch_row["original_call_code"] = original_call
        ch_row["displayed_call_code"] = displayed

        ch_row.update({
            "challenger_id": challenger_id,
            "challenger_name": challenger_name,
            "challenger_role": role,
            "challenge_team_id": challenge_team_id,
            # The team that DIDN'T benefit from the original call (== challenging team).
            "outcome": "overturned" if is_overturned else "confirmed",
            "overturned": 1 if is_overturned else 0,
            "review_type": review.get("reviewType"),
        })
        challenges.append(ch_row)

    return pitches, challenges
