"use client";

import { useMemo } from "react";
import type { EmpiricalZoneCell } from "@/lib/types";

/**
 * Render the empirical strike zone as a 2D heatmap, with the rulebook zone
 * outlined for reference. Coordinates: x in ft (plate_x), z_norm in [0..1]
 * where 0 is the bottom of the zone and 1 is the top.
 */
export function ZoneHeatmap({
  cells,
  width = 360,
  height = 360,
  label,
}: {
  cells: EmpiricalZoneCell[];
  width?: number;
  height?: number;
  label?: string;
}) {
  // x range in ft -- show -1.5 to +1.5
  const X_MIN = -1.5;
  const X_MAX = 1.5;
  const Z_MIN = -0.5;
  const Z_MAX = 1.5;
  const xS = (x: number) => ((x - X_MIN) / (X_MAX - X_MIN)) * width;
  const zS = (z: number) => height - ((z - Z_MIN) / (Z_MAX - Z_MIN)) * height;

  const PLATE_HALF = 8.5 / 12; // ft

  // group cells into a 2D grid for rectangle rendering; we expect cells already
  // form a grid of unique (plate_x, plate_z_norm).
  const sortedX = useMemo(
    () => Array.from(new Set(cells.map((c) => c.plate_x))).sort((a, b) => a - b),
    [cells]
  );
  const sortedZ = useMemo(
    () => Array.from(new Set(cells.map((c) => c.plate_z_norm))).sort((a, b) => a - b),
    [cells]
  );
  const cellW = sortedX.length > 1 ? Math.abs(xS(sortedX[1]) - xS(sortedX[0])) : 8;
  const cellH = sortedZ.length > 1 ? Math.abs(zS(sortedZ[1]) - zS(sortedZ[0])) : 8;

  const colorFor = (p: number) => {
    // 0 -> deep blue (ball-call territory)
    // 0.5 -> dim
    // 1 -> hot gold/zone (strike-call territory)
    if (p > 0.5) {
      // strike side: bg -> zone
      const t = (p - 0.5) * 2;
      const r = Math.round(180 + (255 - 180) * t);
      const g = Math.round(155 + (211 - 155) * t);
      const b = Math.round(40 + (77 - 40) * t);
      return `rgba(${r}, ${g}, ${b}, ${0.35 + 0.55 * t})`;
    } else {
      const t = (0.5 - p) * 2;
      const r = Math.round(40 + (74 - 40) * t);
      const g = Math.round(60 + (127 - 60) * t);
      const b = Math.round(140 + (255 - 140) * t);
      return `rgba(${r}, ${g}, ${b}, ${0.25 + 0.45 * t})`;
    }
  };

  return (
    <div className="rounded-lg border border-rule bg-surface p-4">
      {label && (
        <div className="mb-2 font-mono text-[10px] uppercase tracking-widest text-ink-faint">
          {label}
        </div>
      )}
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full">
        {/* background */}
        <rect x={0} y={0} width={width} height={height} fill="var(--color-bg)" />
        {/* light grid */}
        <g stroke="var(--color-rule)" strokeWidth="0.5" opacity="0.5">
          {Array.from({ length: 7 }).map((_, i) => (
            <line
              key={`gx${i}`}
              x1={(i * width) / 6}
              y1={0}
              x2={(i * width) / 6}
              y2={height}
            />
          ))}
          {Array.from({ length: 7 }).map((_, i) => (
            <line
              key={`gz${i}`}
              x1={0}
              y1={(i * height) / 6}
              x2={width}
              y2={(i * height) / 6}
            />
          ))}
        </g>

        {/* Cells */}
        {cells.map((c, i) => (
          <rect
            key={i}
            x={xS(c.plate_x) - cellW / 2}
            y={zS(c.plate_z_norm) - cellH / 2}
            width={cellW + 0.5}
            height={cellH + 0.5}
            fill={colorFor(c.p_strike)}
          />
        ))}

        {/* Rulebook strike zone */}
        <rect
          x={xS(-PLATE_HALF)}
          y={zS(1)}
          width={xS(PLATE_HALF) - xS(-PLATE_HALF)}
          height={zS(0) - zS(1)}
          fill="none"
          stroke="var(--color-zone)"
          strokeWidth="2"
        />

        {/* Axis labels */}
        <text x={8} y={height - 8} fontSize="10" fill="var(--color-ink-faint)" fontFamily="var(--font-mono)">
          {X_MIN.toFixed(1)} ft
        </text>
        <text
          x={width - 50}
          y={height - 8}
          fontSize="10"
          fill="var(--color-ink-faint)"
          fontFamily="var(--font-mono)"
        >
          {X_MAX.toFixed(1)} ft
        </text>
      </svg>

      {/* Legend */}
      <div className="mt-3 flex items-center justify-between text-[10px] font-mono text-ink-faint">
        <span>BALL CALL TERRITORY</span>
        <div className="flex-1 mx-3 h-2 rounded-sm" style={{
          background: "linear-gradient(90deg, rgba(74,127,255,0.7), rgba(120,120,120,0.4), rgba(255,211,77,0.85))"
        }} />
        <span>STRIKE CALL TERRITORY</span>
      </div>
    </div>
  );
}
