"use client";

import type { LevelMetric } from "@/lib/types";

/**
 * Bar chart: each level's holdout Brier score, lower is better. We also draw
 * a horizontal reference line at the league-rate Brier (L0) so the lift is
 * visually obvious.
 */
export function LeaderboardChart({ metrics }: { metrics: LevelMetric[] }) {
  const W = 720;
  const H = 280;
  const PAD = { l: 60, r: 30, t: 30, b: 50 };
  const innerW = W - PAD.l - PAD.r;
  const innerH = H - PAD.t - PAD.b;

  const maxBrier = Math.max(...metrics.map((m) => m.brier));
  const minBrier = Math.min(...metrics.map((m) => m.brier));
  const range = maxBrier - minBrier;
  const yMin = Math.max(0, minBrier - range * 0.2);
  const yMax = maxBrier + range * 0.05;

  const xScale = (i: number) => PAD.l + (i + 0.5) * (innerW / metrics.length);
  const yScale = (v: number) => PAD.t + ((yMax - v) / (yMax - yMin)) * innerH;
  const barW = (innerW / metrics.length) * 0.55;

  const l0 = metrics.find((m) => m.name === "L0");

  return (
    <div className="rounded-lg border border-rule bg-surface p-4 md:p-6">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full">
        {/* y-axis */}
        <line x1={PAD.l} y1={PAD.t} x2={PAD.l} y2={H - PAD.b} stroke="var(--color-rule)" />
        {[yMin, (yMin + yMax) / 2, yMax].map((tv, i) => (
          <g key={i}>
            <line
              x1={PAD.l}
              y1={yScale(tv)}
              x2={W - PAD.r}
              y2={yScale(tv)}
              stroke="var(--color-rule)"
              strokeDasharray="2 3"
              opacity="0.5"
            />
            <text
              x={PAD.l - 8}
              y={yScale(tv) + 4}
              textAnchor="end"
              fontSize="10"
              fontFamily="var(--font-mono)"
              fill="var(--color-ink-faint)"
            >
              {tv.toFixed(3)}
            </text>
          </g>
        ))}
        <text
          x={PAD.l - 36}
          y={PAD.t - 12}
          fontSize="10"
          fontFamily="var(--font-mono)"
          fill="var(--color-ink-faint)"
          letterSpacing="2"
        >
          BRIER (lower = better)
        </text>

        {/* L0 baseline line */}
        {l0 && (
          <line
            x1={PAD.l}
            y1={yScale(l0.brier)}
            x2={W - PAD.r}
            y2={yScale(l0.brier)}
            stroke="var(--color-overturn-soft)"
            strokeWidth="1"
            strokeDasharray="4 4"
          />
        )}

        {/* Bars */}
        {metrics.map((m, i) => {
          const isBest = m.brier === minBrier;
          return (
            <g key={m.name}>
              <rect
                x={xScale(i) - barW / 2}
                y={yScale(m.brier)}
                width={barW}
                height={H - PAD.b - yScale(m.brier)}
                fill={isBest ? "var(--color-strike)" : "var(--color-ink-muted)"}
                opacity={isBest ? 0.95 : 0.65}
              />
              <text
                x={xScale(i)}
                y={yScale(m.brier) - 6}
                textAnchor="middle"
                fontSize="11"
                fontFamily="var(--font-mono)"
                fill="var(--color-ink)"
                className="tabular"
              >
                {m.brier.toFixed(4)}
              </text>
              <text
                x={xScale(i)}
                y={H - PAD.b + 16}
                textAnchor="middle"
                fontSize="12"
                fontFamily="var(--font-display)"
                fill="var(--color-ink)"
              >
                {m.name}
              </text>
              <text
                x={xScale(i)}
                y={H - PAD.b + 32}
                textAnchor="middle"
                fontSize="9"
                fontFamily="var(--font-mono)"
                fill="var(--color-ink-faint)"
              >
                AUC {m.auc.toFixed(2)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
