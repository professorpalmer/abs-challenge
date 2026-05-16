"use client";

import { useEffect, useState } from "react";

export function Hero() {
  // Background animation: pulse the zone outline and animate a pitch landing
  // near it.
  const [t, setT] = useState(0);
  useEffect(() => {
    let raf = 0;
    const start = performance.now();
    const loop = (now: number) => {
      setT(((now - start) / 1000) % 6);
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);

  // Pitch animates from upper-left toward a point that's just inside the bottom edge of the zone
  const progress = Math.min(1, t / 1.8); // 1.8s pitch
  const startX = 360;
  const startY = 80;
  const endX = 215;
  const endY = 318;
  const px = startX + (endX - startX) * progress;
  const py = startY + (endY - startY) * progress;

  const post = t > 2.5;
  const overturnFlash = t > 2.8 && t < 3.4;

  return (
    <section className="zone-bg border-b border-rule relative overflow-hidden">
      <div className="mx-auto max-w-5xl px-6 py-24 md:py-32 relative">
        <div className="grid gap-12 md:grid-cols-[1.3fr_1fr] md:items-center">
          <div>
            <div className="font-mono text-[11px] uppercase tracking-[0.2em] text-zone mb-4">
              MLB 2026 · ABS Challenge System
            </div>
            <h1 className="font-display text-[40px] md:text-[64px] leading-[1.02] tracking-tight text-ink">
              <span className="block">When should</span>
              <span className="block">a team <span className="text-zone">burn</span></span>
              <span className="block">a challenge?</span>
            </h1>
            <p className="mt-8 max-w-xl text-[15px] leading-relaxed text-ink-muted">
              MLB rolled out the Automated Ball-Strike challenge system for the 2026
              regular season. Each team gets two challenges per game, kept on
              success. So the question isn&apos;t <em>is this pitch a ball?</em> &mdash;
              it&apos;s <em>is this pitch worth burning a challenge on, given how many
              more I&apos;ll see tonight?</em>
            </p>
            <p className="mt-4 max-w-xl text-[15px] leading-relaxed text-ink-muted">
              We build a per-pitch overturn-probability model from scratch, layer
              by layer. Then we wrap it in a Bellman-style decision policy and
              grade the league&apos;s actual managers against it.
            </p>
            <div className="mt-10 flex flex-wrap items-center gap-6 text-[11px] font-mono uppercase tracking-widest text-ink-faint">
              <a href="#leaderboard" className="hover:text-zone">Leaderboard ↓</a>
              <a href="#pitch-lab" className="hover:text-zone">Pitch Lab ↓</a>
              <a href="#policy" className="hover:text-zone">Policy ↓</a>
              <a href="#audit" className="hover:text-zone">Manager Audit ↓</a>
            </div>
          </div>

          <div className="relative flex items-center justify-center">
            {/* Strike zone with a pitch animating in */}
            <svg viewBox="0 0 440 440" className="w-full max-w-md">
              {/* outer grid lines */}
              <g stroke="var(--color-rule)" strokeWidth="1" opacity="0.6">
                {Array.from({ length: 9 }).map((_, i) => (
                  <line key={`v${i}`} x1={40 + i * 45} y1={40} x2={40 + i * 45} y2={400} />
                ))}
                {Array.from({ length: 9 }).map((_, i) => (
                  <line key={`h${i}`} x1={40} y1={40 + i * 45} x2={400} y2={40 + i * 45} />
                ))}
              </g>

              {/* Rulebook strike zone */}
              <rect
                x={150}
                y={130}
                width={140}
                height={180}
                fill="none"
                stroke="var(--color-zone)"
                strokeWidth="2.5"
                className="pulse-zone"
              />
              <text
                x={150}
                y={120}
                fontSize="11"
                fontFamily="var(--font-mono)"
                fill="var(--color-zone)"
                opacity="0.7"
              >
                STRIKE ZONE
              </text>

              {/* Pitch trail */}
              <line
                x1={startX}
                y1={startY}
                x2={px}
                y2={py}
                stroke="var(--color-overturn-soft)"
                strokeWidth="1.5"
                opacity="0.5"
                strokeDasharray="3 4"
              />
              {/* The ball */}
              <circle
                cx={px}
                cy={py}
                r={7}
                fill={overturnFlash ? "var(--color-overturn)" : "var(--color-ink)"}
                stroke="var(--color-zone)"
                strokeWidth="1.5"
              />

              {/* Call card */}
              {post && (
                <g>
                  <rect
                    x={50}
                    y={350}
                    width={340}
                    height={60}
                    fill="var(--color-surface)"
                    stroke="var(--color-rule)"
                  />
                  <text
                    x={66}
                    y={372}
                    fontSize="10"
                    fontFamily="var(--font-mono)"
                    fill="var(--color-ink-faint)"
                    letterSpacing="2"
                  >
                    UMP&apos;S CALL
                  </text>
                  <text
                    x={66}
                    y={394}
                    fontSize="20"
                    fontFamily="var(--font-display)"
                    fill="var(--color-ball)"
                    fontWeight="500"
                  >
                    BALL
                  </text>
                  <text
                    x={216}
                    y={372}
                    fontSize="10"
                    fontFamily="var(--font-mono)"
                    fill="var(--color-ink-faint)"
                    letterSpacing="2"
                  >
                    AFTER CHALLENGE
                  </text>
                  <text
                    x={216}
                    y={394}
                    fontSize="20"
                    fontFamily="var(--font-display)"
                    fill="var(--color-strike)"
                    fontWeight="500"
                  >
                    STRIKE
                  </text>
                </g>
              )}
            </svg>
          </div>
        </div>
      </div>
    </section>
  );
}
