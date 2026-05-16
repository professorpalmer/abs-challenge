"use client";

import { useState, useMemo } from "react";
import type { ChallengeRow } from "@/lib/types";

/**
 * Pitch search: filter the labeled challenge sample by player. Renders the
 * pitch on the strike zone with each level's predicted P(overturn) as a
 * horizontal bar.
 */
export function ChallengeSample({ sample }: { sample: ChallengeRow[] }) {
  const [query, setQuery] = useState("");
  const [selectedIdx, setSelectedIdx] = useState(0);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return sample.slice(0, 50);
    return sample
      .filter((r) =>
        [r.challenger_name, r.batter_name, r.pitcher_name]
          .filter(Boolean)
          .some((n) => n!.toLowerCase().includes(q))
      )
      .slice(0, 50);
  }, [sample, query]);

  const sel = filtered[Math.min(selectedIdx, filtered.length - 1)];

  const W = 280;
  const H = 280;
  const X_MIN = -1.5;
  const X_MAX = 1.5;
  const Z_MIN = -0.5;
  const Z_MAX = 5.0;
  const PLATE_HALF = 8.5 / 12;
  const xS = (x: number) => ((x - X_MIN) / (X_MAX - X_MIN)) * W;
  const zS = (z: number) => H - ((z - Z_MIN) / (Z_MAX - Z_MIN)) * H;

  const levels: ("L0" | "L1" | "L2" | "L3" | "L4" | "L5" | "L6")[] = [
    "L0", "L1", "L2", "L3", "L4", "L5", "L6",
  ];

  return (
    <div className="rounded-lg border border-rule bg-surface p-6">
      <div className="flex flex-wrap items-center gap-3 mb-5">
        <input
          type="text"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setSelectedIdx(0);
          }}
          placeholder="Search by challenger, batter, or pitcher name..."
          className="flex-1 min-w-[240px] rounded-md border border-rule bg-bg px-3 py-2 text-sm text-ink placeholder:text-ink-faint focus:border-zone focus:outline-none"
        />
        <div className="font-mono text-[11px] text-ink-faint">
          {filtered.length} of {sample.length} matches
        </div>
      </div>

      {sel ? (
        <div className="grid gap-6 md:grid-cols-[1fr_1fr]">
          <div>
            <div className="font-mono text-[10px] uppercase tracking-widest text-ink-faint">
              {sel.game_date.slice(0, 10)} · inning {sel.inning} · {sel.balls}-{sel.strikes} · {sel.outs} out
            </div>
            <div className="font-display text-lg text-ink mt-1 leading-snug">
              {sel.challenger_name ?? "—"} <span className="text-ink-faint">({sel.challenger_role})</span> challenged
              <br />
              {sel.original_call_code === "C" ? "called strike" : "called ball"} on{" "}
              {sel.batter_name} vs {sel.pitcher_name}
            </div>
            <div
              className="mt-2 font-display text-2xl"
              style={{
                color: sel.overturned ? "var(--color-strike)" : "var(--color-overturn)",
              }}
            >
              {sel.overturned ? "OVERTURNED" : "CONFIRMED"}
            </div>

            <svg viewBox={`0 0 ${W} ${H}`} className="mt-4 w-full max-w-xs">
              <rect x={0} y={0} width={W} height={H} fill="var(--color-bg)" />
              <g stroke="var(--color-rule)" strokeWidth="0.5" opacity="0.5">
                {Array.from({ length: 6 }).map((_, i) => (
                  <line key={`gx${i}`} x1={(i * W) / 5} y1={0} x2={(i * W) / 5} y2={H} />
                ))}
              </g>
              <rect
                x={xS(-PLATE_HALF)}
                y={zS(sel.sz_top)}
                width={xS(PLATE_HALF) - xS(-PLATE_HALF)}
                height={zS(sel.sz_bot) - zS(sel.sz_top)}
                fill="none"
                stroke="var(--color-zone)"
                strokeWidth="2"
              />
              <circle
                cx={xS(sel.plate_x)}
                cy={zS(sel.plate_z)}
                r={9}
                fill={sel.original_call_code === "C" ? "var(--color-strike)" : "var(--color-ball)"}
                stroke="var(--color-ink)"
                strokeWidth="1.5"
              />
            </svg>
          </div>

          <div>
            <div className="font-mono text-[10px] uppercase tracking-widest text-ink-faint mb-3">
              Each level&apos;s P(overturn) for this pitch
            </div>
            <div className="space-y-2">
              {levels.map((lk) => {
                const v = sel[`p_${lk}`] ?? 0;
                return (
                  <div key={lk} className="grid grid-cols-[36px_1fr_50px] items-center gap-3">
                    <div className="font-mono text-xs text-ink-muted">{lk}</div>
                    <div className="h-2 rounded-sm bg-bg overflow-hidden">
                      <div
                        className="h-full"
                        style={{
                          width: `${v * 100}%`,
                          background: lk === "L6" ? "var(--color-zone)" : "var(--color-ink-muted)",
                          opacity: lk === "L6" ? 1 : 0.6,
                        }}
                      />
                    </div>
                    <div className="text-right font-mono tabular text-xs text-ink">
                      {(v * 100).toFixed(0)}%
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="mt-4 grid grid-cols-3 gap-2 text-[11px] font-mono">
              {filtered.slice(0, 24).map((r, i) => (
                <button
                  key={i}
                  onClick={() => setSelectedIdx(i)}
                  className={
                    "rounded px-2 py-1 truncate text-left " +
                    (i === selectedIdx
                      ? "bg-zone/10 text-zone border border-zone"
                      : "text-ink-muted hover:text-ink border border-rule")
                  }
                >
                  {r.challenger_name?.split(" ").pop() ?? "?"} · {r.overturned ? "✓" : "×"}
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <p className="text-ink-muted">No matches.</p>
      )}
    </div>
  );
}
