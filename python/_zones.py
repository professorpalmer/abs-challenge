"""
_zones.py · Strike zone geometry helpers.

The rulebook strike zone in ABS:
  - Width: 17 inches centered on the plate (8.5 in each side of center).
    In feet: 8.5/12 = 0.7083 ft, so plate_x in [-0.7083, +0.7083].
  - Vertical: sz_top to sz_bot, which are batter-specific. ABS sets top at
    53.5% of batter height and bottom at 27%. Captured per-pitch as the
    sz_top / sz_bot fields.
  - Depth: ABS captures the ball at the middle of the plate (8.5" deep
    into the plate). In Savant 2026, plate_x/plate_z are already aligned
    to mid-plate, so no further adjustment needed.

These constants and helpers are shared between feature engineering and the
zone heatmap in the web app.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

PLATE_HALF_WIDTH_FT = 8.5 / 12.0  # 0.70833


def signed_distance_to_zone(
    plate_x: pd.Series | np.ndarray,
    plate_z: pd.Series | np.ndarray,
    sz_top: pd.Series | np.ndarray,
    sz_bot: pd.Series | np.ndarray,
) -> dict[str, np.ndarray]:
    """Return signed distances to each zone edge.

    Sign convention: NEGATIVE = inside the zone (further from the edge in
    that direction); POSITIVE = outside the zone (further from the zone
    boundary in that direction).

    Returns dict with:
      dx_left, dx_right       horizontal distances to each edge
      dz_top, dz_bot          vertical distances
      dist_to_edge_signed     minimum signed distance (one composite scalar)
      in_zone                 boolean: pitch was inside the rulebook zone
    """
    plate_x = np.asarray(plate_x, dtype=float)
    plate_z = np.asarray(plate_z, dtype=float)
    sz_top = np.asarray(sz_top, dtype=float)
    sz_bot = np.asarray(sz_bot, dtype=float)

    # Signed: outside = positive, inside = negative
    dx_left = -PLATE_HALF_WIDTH_FT - plate_x  # >0 means pitch is left of zone
    dx_right = plate_x - PLATE_HALF_WIDTH_FT  # >0 means pitch is right of zone
    dz_top = plate_z - sz_top                  # >0 means pitch is above top
    dz_bot = sz_bot - plate_z                  # >0 means pitch is below bot

    # The signed distance from the zone: max of the 4 (positive if outside in
    # any dimension; negative if inside in all dimensions, equal to -depth)
    dist = np.maximum.reduce([dx_left, dx_right, dz_top, dz_bot])
    in_zone = dist <= 0

    return {
        "dx_left": dx_left,
        "dx_right": dx_right,
        "dz_top": dz_top,
        "dz_bot": dz_bot,
        "dist_to_edge_signed": dist,
        "in_zone": in_zone,
    }
