"use client";

import { useMemo, useState } from "react";
import type { PolicyCell } from "@/lib/types";

/**
 * The policy surface: for each (challenges_left, remaining_pitches) cell,
 * we show the minimum P(overturn) at which our policy says "challenge it."
 *
 * The ELI5 sentence for each cell: "With X challenges left and ~Y pitches
 * to go, you need at least Z% confidence."
 */
export function PolicyExplorer({
  cells,
  tango,
}: {
  cells: PolicyCell[];
  tango: { rv_swing: number; threshold: number }[];
}) {
  const [cl, setCl] = useState(2);
  const filtered = cells
    .filter((c) => c.challenges_left === cl)
    .sort((a, b) => a.remaining_pitches - b.remaining_pitches);

  // Tango myopic for representative rv_swing values
  const tangoBaseline = useMemo(() => {
    const repr = tango.filter((r) => [0.1, 0.2, 0.3].some((v) => Math.abs(r.rv_swing - v) < 0.01));
    return repr;
  }, [tango]);

  const W = 700;
  const H = 260;
  const PAD = { l: 60, r: 30, t: 30, b: 50 };
  const innerW = W - PAD.l - PAD.r;
  const innerH = H - PAD.t - PAD.b;

  const xs = filtered.map((c) => c.remaining_pitches);
  const xMin = Math.min(...xs);
  const xMax = Math.max(...xs);
  const yMin = 0;
  const yMax = 1;
  const xScale = (v: number) => PAD.l + ((v - xMin) / (xMax - xMin || 1)) * innerW;
  const yScale = (v: number) => PAD.t + ((yMax - v) / (yMax - yMin)) * innerH;

  return (
    <div className="rounded-lg border border-rule bg-surface p-6">
      <div className="flex items-center justify-between mb-4">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-widest text-ink-faint">
            Threshold surface
          </div>
          <div className="font-display text-xl text-ink mt-1">
            How patient should you be with {cl} challenge{cl === 1 ? "" : "s"} left?
          </div>
        </div>
        <div className="flex gap-2">
          {[2, 1, 0].map((n) => (
            <button
              key={n}
              onClick={() => setCl(n)}
              className={
                "rounded px-3 py-1.5 text-[12px] font-mono tabular border " +
                (cl === n
                  ? "border-zone text-zone bg-zone/10"
                  : "border-rule text-ink-muted hover:text-ink")
              }
            >
              {n} left
            </button>
          ))}
        </div>
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="w-full">
        <line x1={PAD.l} y1={PAD.t} x2={PAD.l} y2={H - PAD.b} stroke="var(--color-rule)" />
        <line x1={PAD.l} y1={H - PAD.b} x2={W - PAD.r} y2={H - PAD.b} stroke="var(--color-rule)" />

        {/* y-axis ticks */}
        {[0, 0.25, 0.5, 0.75, 1].map((tv) => (
          <g key={tv}>
            <line
              x1={PAD.l}
              y1={yScale(tv)}
              x2={W - PAD.r}
              y2={yScale(tv)}
              stroke="var(--color-rule)"
              strokeDasharray="2 4"
              opacity="0.4"
            />
            <text
              x={PAD.l - 8}
              y={yScale(tv) + 4}
              textAnchor="end"
              fontSize="10"
              fontFamily="var(--font-mono)"
              fill="var(--color-ink-faint)"
            >
              {(tv * 100).toFixed(0)}%
            </text>
          </g>
        ))}

        {/* x-axis ticks */}
        {xs.map((xv) => (
          <text
            key={xv}
            x={xScale(xv)}
            y={H - PAD.b + 16}
            textAnchor="middle"
            fontSize="10"
            fontFamily="var(--font-mono)"
            fill="var(--color-ink-faint)"
          >
            {xv}
          </text>
        ))}
        <text
          x={(PAD.l + W - PAD.r) / 2}
          y={H - 8}
          textAnchor="middle"
          fontSize="10"
          fontFamily="var(--font-mono)"
          fill="var(--color-ink-faint)"
          letterSpacing="2"
        >
          REMAINING ABS-ELIGIBLE PITCHES
        </text>
        <text
          x={16}
          y={PAD.t - 12}
          fontSize="10"
          fontFamily="var(--font-mono)"
          fill="var(--color-ink-faint)"
          letterSpacing="2"
        >
          BREAK-EVEN P(overturn)
        </text>

        {/* Tango myopic baselines */}
        {tangoBaseline.map((b) => (
          <g key={`tango-${b.rv_swing}`}>
            <line
              x1={PAD.l}
              y1={yScale(b.threshold)}
              x2={W - PAD.r}
              y2={yScale(b.threshold)}
              stroke="var(--color-overturn-soft)"
              strokeDasharray="2 4"
              opacity="0.45"
            />
            <text
              x={W - PAD.r - 4}
              y={yScale(b.threshold) - 4}
              textAnchor="end"
              fontSize="9"
              fontFamily="var(--font-mono)"
              fill="var(--color-overturn-soft)"
              opacity="0.8"
            >
              Tango @ RV={b.rv_swing.toFixed(1)}
            </text>
          </g>
        ))}

        {/* Our policy curve */}
        {filtered.length > 1 && (
          <polyline
            points={filtered
              .map((c) => `${xScale(c.remaining_pitches)},${yScale(c.best_threshold)}`)
              .join(" ")}
            fill="none"
            stroke="var(--color-zone)"
            strokeWidth="2.5"
          />
        )}
        {filtered.map((c) => (
          <circle
            key={c.remaining_pitches}
            cx={xScale(c.remaining_pitches)}
            cy={yScale(c.best_threshold)}
            r={4}
            fill="var(--color-zone)"
          />
        ))}
      </svg>

      <p className="mt-4 text-[13px] text-ink-muted leading-relaxed max-w-2xl">
        When you have many opportunities left (right side of the chart), our
        policy demands more confidence than Tango&apos;s myopic formula because the
        option to wait is valuable. When the night is winding down (left side),
        the threshold drops toward the myopic line because future opportunities
        are vanishing. With 0 challenges left, the threshold is undefined &mdash; you
        physically can&apos;t challenge.
      </p>
    </div>
  );
}
