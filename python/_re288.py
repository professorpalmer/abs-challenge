"""
_re288.py · Run-expectancy lookup by (count, base/out state).

The "RE288" framework: 288 = 24 base-out states * 12 count states. Each
cell gives the expected runs scored in the remainder of the inning given
that you're in that state.

For challenge decisioning, what we really need is the *delta* in run
expectancy when the count changes. E.g., a 1-1 ball overturned to a strike
moves the count to 1-2, and RE(1-2, base/out) < RE(1-1, base/out). The
difference is the "run value of the called pitch."

We use Tom Tango's published RE288 numbers from his RE288 chart article.
The numbers below are batter-perspective (runs scored by the offense in
the remainder of the inning given the state). Higher values are better
for the batter.

To compute the value of flipping a call:
  delta_runs(B->S) = RE(count + strike, base/out) - RE(count + ball,  base/out)
  (negative for batter, positive for fielder)

Source values: Tango's 2019 RE288 (representative; small variation by era).
Values are in runs.
"""
from __future__ import annotations

import numpy as np

# Base/out states: 8 base configs (000..111) x 3 outs (0,1,2) = 24
# Order: outs major, bases minor
# Base codes: 0=empty, 1=1B, 2=2B, 3=3B, 4=1+2, 5=1+3, 6=2+3, 7=loaded

# Source: tangotiger.com/index.php/site/article/re288 (2019 representative)
# Format: re24[base_idx][outs]
RE24 = np.array([
    # base_idx 0..7    outs=0     outs=1     outs=2
    [0.503, 0.270, 0.105],   # _ _ _   (empty)
    [0.884, 0.534, 0.227],   # 1 _ _
    [1.144, 0.704, 0.330],   # _ 2 _
    [1.401, 0.951, 0.376],   # _ _ 3
    [1.494, 0.946, 0.434],   # 1 2 _
    [1.836, 1.169, 0.488],   # 1 _ 3
    [2.026, 1.430, 0.578],   # _ 2 3
    [2.282, 1.563, 0.766],   # 1 2 3
])


def base_index(on_1b: int, on_2b: int, on_3b: int) -> int:
    """Convert runner flags to the 8-state base index, matching RE24 order."""
    if not on_1b and not on_2b and not on_3b:
        return 0
    if on_1b and not on_2b and not on_3b:
        return 1
    if not on_1b and on_2b and not on_3b:
        return 2
    if not on_1b and not on_2b and on_3b:
        return 3
    if on_1b and on_2b and not on_3b:
        return 4
    if on_1b and not on_2b and on_3b:
        return 5
    if not on_1b and on_2b and on_3b:
        return 6
    return 7


def re24(on_1b: int, on_2b: int, on_3b: int, outs: int) -> float:
    """Run expectancy at the start of a PA. We use this as the base for
    count-conditional approximations below."""
    return float(RE24[base_index(on_1b, on_2b, on_3b)][outs])


# ---------------------------------------------------------------------------
# Count-conditional run values (approximate). Tango publishes count
# multipliers; we apply them as offsets from the "fresh PA" RE24 estimate.
#
# These are the average "run value of the count itself" -- how much better
# (positive) or worse (negative) for the batter the count is, relative to
# starting a fresh PA. Aggregate values from Tango's RE288 work, scaled to
# the average MLB run environment.
# ---------------------------------------------------------------------------
COUNT_VALUE = {
    # (balls, strikes): batter-perspective run value relative to 0-0 start
    (0, 0):  0.000,
    (0, 1): -0.039,
    (0, 2): -0.103,
    (1, 0):  0.034,
    (1, 1): -0.014,
    (1, 2): -0.080,
    (2, 0):  0.083,
    (2, 1):  0.034,
    (2, 2): -0.046,
    (3, 0):  0.213,
    (3, 1):  0.139,
    (3, 2):  0.073,
}


def count_value(balls: int, strikes: int) -> float:
    """Batter-perspective run value of being in this count, vs 0-0 fresh."""
    if balls >= 4 or strikes >= 3:
        return 0.0  # PA-ending, no count value
    return COUNT_VALUE.get((balls, strikes), 0.0)


def delta_runs_strike(balls: int, strikes: int) -> float:
    """The run value (batter-perspective, signed) of one additional strike
    in this count. Negative for the batter; positive for the defense."""
    if strikes >= 2:
        # Would be a strikeout -> change is end-of-PA. Use the average run
        # value of a strikeout vs a ball-call here (which would move to 3-2
        # or similar). Hard-code a representative end-of-PA delta:
        return -0.30
    new_cv = count_value(balls, strikes + 1)
    old_cv = count_value(balls, strikes)
    return new_cv - old_cv


def delta_runs_ball(balls: int, strikes: int) -> float:
    """The run value (batter-perspective) of one additional ball."""
    if balls >= 3:
        return 0.30  # walk == similar magnitude as a strikeout flip
    new_cv = count_value(balls + 1, strikes)
    old_cv = count_value(balls, strikes)
    return new_cv - old_cv


def call_swing_run_value(original_call: str, balls: int, strikes: int) -> float:
    """If the original call was X and gets overturned to Y, how many runs
    swing in the CHALLENGING team's favor? Always returns a non-negative
    number: the magnitude of the call swing.

    - original_call='C' (called strike): batter challenged; flipping to ball
      gives the batter |delta_ball - delta_strike| runs.
    - original_call='B' (called ball): fielding side challenged; flipping to
      strike gives them |delta_strike - delta_ball| runs.
    """
    d_strike = delta_runs_strike(balls, strikes)
    d_ball = delta_runs_ball(balls, strikes)
    # Magnitude of the swing
    return float(abs(d_strike - d_ball))
