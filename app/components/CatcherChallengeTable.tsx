"use client";

import type { CatcherSkill } from "@/lib/types";

export function CatcherChallengeTable({ rows }: { rows: CatcherSkill[] }) {
  const sorted = [...rows].sort((a, b) => b.challenge_value_runs - a.challenge_value_runs).slice(0, 25);
  return (
    <div className="rounded-lg border border-rule bg-surface overflow-hidden">
      <table className="w-full text-[13px]">
        <thead>
          <tr className="border-b border-rule">
            <th className="px-4 py-3 text-left font-mono text-[10px] uppercase tracking-widest text-ink-faint">Catcher</th>
            <th className="px-3 py-3 text-left font-mono text-[10px] uppercase tracking-widest text-ink-faint">Team</th>
            <th className="px-3 py-3 text-right font-mono text-[10px] uppercase tracking-widest text-ink-faint">N</th>
            <th className="px-3 py-3 text-right font-mono text-[10px] uppercase tracking-widest text-ink-faint">Won</th>
            <th className="px-3 py-3 text-right font-mono text-[10px] uppercase tracking-widest text-ink-faint">Overturn rate</th>
            <th className="px-3 py-3 text-right font-mono text-[10px] uppercase tracking-widest text-ink-faint">Challenge RV</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r, i) => (
            <tr key={r.player_id} className={i % 2 === 0 ? "bg-bg/30" : ""}>
              <td className="px-4 py-2 font-display text-ink">{r.name}</td>
              <td className="px-3 py-2 font-mono text-ink-muted">{r.team_abbr ?? "—"}</td>
              <td className="px-3 py-2 text-right font-mono tabular text-ink-muted">{r.n_challenges}</td>
              <td className="px-3 py-2 text-right font-mono tabular text-ink-muted">{r.n_overturns}</td>
              <td className="px-3 py-2 text-right font-mono tabular text-ink-muted">{(r.overturn_rate * 100).toFixed(0)}%</td>
              <td
                className="px-3 py-2 text-right font-mono tabular"
                style={{ color: r.challenge_value_runs >= 0 ? "var(--color-strike)" : "var(--color-overturn)" }}
              >
                {r.challenge_value_runs >= 0 ? "+" : ""}
                {r.challenge_value_runs.toFixed(2)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
