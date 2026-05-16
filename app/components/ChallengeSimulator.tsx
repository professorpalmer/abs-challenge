"use client";

import { useMemo, useState, useRef, useEffect } from "react";
import type { ChallengeRow, PolicyCell } from "@/lib/types";

/**
 * Pitch Lab: drag a "pitch" around the strike zone. We surface:
 *   - Predicted P(overturn) from L6 by nearest-neighbor lookup on the
 *     challenges sample (no model serving needed; this is a static-site
 *     interactive)
 *   - The original call we'd assume (strike if pitch is in zone; ball if out)
 *   - The recommended action under our policy, given user-configurable
 *     inning + challenges remaining
 *
 * This is the headline interactive widget.
 */
export function ChallengeSimulator({
  sample,
  policySurface,
}: {
  sample: ChallengeRow[];
  policySurface: PolicyCell[];
}) {
  const W = 380;
  const H = 380;
  const X_MIN = -1.5;
  const X_MAX = 1.5;
  const Z_MIN = -0.5;
  const Z_MAX = 5.0;
  const PLATE_HALF = 8.5 / 12;
  const SZ_TOP_DEFAULT = 3.2;
  const SZ_BOT_DEFAULT = 1.6;

  const [px, setPx] = useState(0.7); // ft
  const [pz, setPz] = useState(1.55); // ft (just below zone bottom edge)
  const [callOverride, setCallOverride] = useState<"auto" | "B" | "C">("auto");
  const [inning, setInning] = useState(7);
  const [challengesLeft, setChallengesLeft] = useState(2);

  const dragging = useRef(false);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const xS = (x: number) => ((x - X_MIN) / (X_MAX - X_MIN)) * W;
  const zS = (z: number) => H - ((z - Z_MIN) / (Z_MAX - Z_MIN)) * H;
  const xInv = (sx: number) => (sx / W) * (X_MAX - X_MIN) + X_MIN;
  const zInv = (sy: number) => Z_MAX - (sy / H) * (Z_MAX - Z_MIN);

  // Predicted P(overturn) -- nearest-neighbor across the sample
  // (the right comparison is "what's the model's prediction for a pitch
  // near here?"). We compute weighted-knn over (px, pz_norm, original_call_match).
  const inZone =
    px >= -PLATE_HALF && px <= PLATE_HALF && pz >= SZ_BOT_DEFAULT && pz <= SZ_TOP_DEFAULT;
  const autoCall: "B" | "C" = inZone ? "C" : "B";
  const callCode: "B" | "C" = callOverride === "auto" ? autoCall : callOverride;

  const pOverturn = useMemo(() => {
    if (sample.length === 0) return 0.5;
    // Filter to same call code
    const matched = sample.filter((s) => s.original_call_code === callCode && s.p_L6 !== undefined);
    if (matched.length === 0) return 0.5;
    // Find nearest 12 by squared distance in (plate_x, normalized_pz)
    const target_pz_norm = (pz - SZ_BOT_DEFAULT) / (SZ_TOP_DEFAULT - SZ_BOT_DEFAULT);
    const scored = matched
      .map((s) => {
        const s_pz_norm = (s.plate_z - s.sz_bot) / (s.sz_top - s.sz_bot);
        const d2 = (s.plate_x - px) ** 2 + (s_pz_norm - target_pz_norm) ** 2;
        return { d2, p: s.p_L6 as number };
      })
      .sort((a, b) => a.d2 - b.d2)
      .slice(0, 12);
    let wsum = 0;
    let psum = 0;
    for (const r of scored) {
      const w = 1 / (1e-6 + r.d2);
      wsum += w;
      psum += w * r.p;
    }
    return wsum > 0 ? psum / wsum : 0.5;
  }, [sample, px, pz, callCode]);

  // Look up the policy threshold
  const remainingPitchesEst = Math.max(1, (9 - inning) * 7);
  const threshold = useMemo(() => {
    const matches = policySurface.filter((c) => c.challenges_left === challengesLeft);
    if (matches.length === 0) return 0.5;
    let best = matches[0];
    let bestD = Math.abs(best.remaining_pitches - remainingPitchesEst);
    for (const m of matches) {
      const d = Math.abs(m.remaining_pitches - remainingPitchesEst);
      if (d < bestD) {
        bestD = d;
        best = m;
      }
    }
    return best.best_threshold;
  }, [policySurface, challengesLeft, remainingPitchesEst]);

  const shouldChallenge = challengesLeft > 0 && pOverturn >= threshold;

  // Drag handlers
  const handleMove = (clientX: number, clientY: number) => {
    if (!svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const sx = ((clientX - rect.left) / rect.width) * W;
    const sy = ((clientY - rect.top) / rect.height) * H;
    const newPx = Math.max(X_MIN, Math.min(X_MAX, xInv(sx)));
    const newPz = Math.max(Z_MIN, Math.min(Z_MAX, zInv(sy)));
    setPx(newPx);
    setPz(newPz);
  };

  useEffect(() => {
    const up = () => (dragging.current = false);
    const move = (e: MouseEvent) => {
      if (dragging.current) handleMove(e.clientX, e.clientY);
    };
    const tmove = (e: TouchEvent) => {
      if (dragging.current && e.touches[0]) {
        handleMove(e.touches[0].clientX, e.touches[0].clientY);
      }
    };
    window.addEventListener("mouseup", up);
    window.addEventListener("mousemove", move);
    window.addEventListener("touchend", up);
    window.addEventListener("touchmove", tmove);
    return () => {
      window.removeEventListener("mouseup", up);
      window.removeEventListener("mousemove", move);
      window.removeEventListener("touchend", up);
      window.removeEventListener("touchmove", tmove);
    };
  }, []);

  return (
    <div className="rounded-lg border border-rule bg-surface p-6">
      <div className="grid gap-6 md:grid-cols-[1.05fr_1fr]">
        <div>
          <div className="mb-2 font-mono text-[10px] uppercase tracking-widest text-ink-faint">
            Drag the pitch
          </div>
          <svg
            ref={svgRef}
            viewBox={`0 0 ${W} ${H}`}
            className="w-full select-none touch-none cursor-crosshair"
            onMouseDown={(e) => {
              dragging.current = true;
              handleMove(e.clientX, e.clientY);
            }}
            onTouchStart={(e) => {
              dragging.current = true;
              if (e.touches[0]) handleMove(e.touches[0].clientX, e.touches[0].clientY);
            }}
          >
            <rect x={0} y={0} width={W} height={H} fill="var(--color-bg)" />
            {/* grid */}
            <g stroke="var(--color-rule)" strokeWidth="0.5" opacity="0.5">
              {Array.from({ length: 7 }).map((_, i) => (
                <line key={`gx${i}`} x1={(i * W) / 6} y1={0} x2={(i * W) / 6} y2={H} />
              ))}
              {Array.from({ length: 7 }).map((_, i) => (
                <line key={`gz${i}`} x1={0} y1={(i * H) / 6} x2={W} y2={(i * H) / 6} />
              ))}
            </g>

            {/* Strike zone */}
            <rect
              x={xS(-PLATE_HALF)}
              y={zS(SZ_TOP_DEFAULT)}
              width={xS(PLATE_HALF) - xS(-PLATE_HALF)}
              height={zS(SZ_BOT_DEFAULT) - zS(SZ_TOP_DEFAULT)}
              fill="none"
              stroke="var(--color-zone)"
              strokeWidth="2"
            />

            {/* Pitch ball */}
            <circle
              cx={xS(px)}
              cy={zS(pz)}
              r={11}
              fill={callCode === "C" ? "var(--color-strike)" : "var(--color-ball)"}
              stroke="var(--color-ink)"
              strokeWidth="1.5"
              style={{ cursor: "grab", filter: "drop-shadow(0 0 6px rgba(255,211,77,0.6))" }}
            />
            <circle
              cx={xS(px)}
              cy={zS(pz)}
              r={20}
              fill="none"
              stroke={callCode === "C" ? "var(--color-strike-soft)" : "var(--color-ball-soft)"}
              strokeWidth="1"
              opacity="0.4"
            />
          </svg>
          <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] font-mono">
            <div className="rounded bg-bg p-2 text-ink-muted">
              plate_x = <span className="text-ink tabular">{px.toFixed(2)} ft</span>
            </div>
            <div className="rounded bg-bg p-2 text-ink-muted">
              plate_z = <span className="text-ink tabular">{pz.toFixed(2)} ft</span>
            </div>
          </div>
        </div>

        <div className="space-y-5">
          {/* Predicted P(overturn) bar */}
          <div>
            <div className="flex justify-between font-mono text-[10px] uppercase tracking-widest text-ink-faint">
              <span>P(overturn) · our model</span>
              <span className="text-ink tabular">{(pOverturn * 100).toFixed(0)}%</span>
            </div>
            <div className="mt-2 h-3 rounded-sm bg-bg overflow-hidden">
              <div
                className="h-full"
                style={{
                  width: `${pOverturn * 100}%`,
                  background:
                    "linear-gradient(90deg, var(--color-ball), var(--color-overturn))",
                }}
              />
            </div>
          </div>

          {/* Threshold */}
          <div>
            <div className="flex justify-between font-mono text-[10px] uppercase tracking-widest text-ink-faint">
              <span>Policy threshold @ this game state</span>
              <span className="text-zone tabular">{(threshold * 100).toFixed(0)}%</span>
            </div>
            <p className="mt-2 text-[12px] text-ink-muted leading-relaxed">
              With {challengesLeft} challenge{challengesLeft === 1 ? "" : "s"} left and
              roughly {remainingPitchesEst} ABS-eligible pitches remaining (~inning {inning}),
              you need at least {(threshold * 100).toFixed(0)}% confidence in an overturn
              for the EV to be positive after option cost. Tango&apos;s myopic formula would
              say lower &mdash; but it doesn&apos;t price in the option to save the challenge
              for a better pitch.
            </p>
          </div>

          {/* Verdict */}
          <div
            className="rounded-md border p-4"
            style={{
              borderColor: shouldChallenge ? "var(--color-strike-soft)" : "var(--color-rule)",
              background: shouldChallenge
                ? "rgba(181,232,83,0.08)"
                : "var(--color-bg)",
            }}
          >
            <div className="font-mono text-[10px] uppercase tracking-widest text-ink-faint">
              Verdict
            </div>
            <div
              className="mt-1 font-display text-2xl"
              style={{ color: shouldChallenge ? "var(--color-strike)" : "var(--color-ink-muted)" }}
            >
              {shouldChallenge ? "Challenge it." : "Save the challenge."}
            </div>
          </div>

          {/* Controls */}
          <div className="space-y-3">
            <div>
              <div className="font-mono text-[10px] uppercase tracking-widest text-ink-faint">
                Original call
              </div>
              <div className="mt-1 flex gap-2">
                {(["auto", "C", "B"] as const).map((c) => (
                  <button
                    key={c}
                    onClick={() => setCallOverride(c)}
                    className={
                      "rounded px-3 py-1.5 text-[12px] font-mono tabular border " +
                      (callOverride === c
                        ? "border-zone text-zone bg-zone/10"
                        : "border-rule text-ink-muted hover:text-ink")
                    }
                  >
                    {c === "auto" ? `auto (${autoCall === "C" ? "strike" : "ball"})` : c === "C" ? "called strike" : "called ball"}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <div className="font-mono text-[10px] uppercase tracking-widest text-ink-faint">
                Inning <span className="text-ink tabular">{inning}</span>
              </div>
              <input
                type="range"
                min={1}
                max={9}
                value={inning}
                onChange={(e) => setInning(Number(e.target.value))}
                className="w-full accent-zone"
              />
            </div>
            <div>
              <div className="font-mono text-[10px] uppercase tracking-widest text-ink-faint">
                Challenges left <span className="text-ink tabular">{challengesLeft}</span>
              </div>
              <input
                type="range"
                min={0}
                max={2}
                value={challengesLeft}
                onChange={(e) => setChallengesLeft(Number(e.target.value))}
                className="w-full accent-zone"
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
