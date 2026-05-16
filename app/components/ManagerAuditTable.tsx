"use client";

import type { ManagerAuditRow } from "@/lib/types";

export function ManagerAuditTable({ rows }: { rows: ManagerAuditRow[] }) {
  const sorted = [...rows].sort((a, b) => b.ev_delta_vs_policy - a.ev_delta_vs_policy);
  return (
    <div className="rounded-lg border border-rule bg-surface overflow-hidden">
      <table className="w-full text-[13px]">
        <thead>
          <tr className="border-b border-rule">
            <th className="px-4 py-3 text-left font-mono text-[10px] uppercase tracking-widest text-ink-faint">Team</th>
            <th className="px-3 py-3 text-right font-mono text-[10px] uppercase tracking-widest text-ink-faint">N</th>
            <th className="px-3 py-3 text-right font-mono text-[10px] uppercase tracking-widest text-ink-faint">Won</th>
            <th className="px-3 py-3 text-right font-mono text-[10px] uppercase tracking-widest text-ink-faint">Avg P</th>
            <th className="px-3 py-3 text-right font-mono text-[10px] uppercase tracking-widest text-ink-faint">Above thresh %</th>
            <th className="px-3 py-3 text-right font-mono text-[10px] uppercase tracking-widest text-ink-faint">Realized RV</th>
            <th className="px-3 py-3 text-right font-mono text-[10px] uppercase tracking-widest text-ink-faint">vs policy</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r, i) => (
            <tr key={r.team_id} className={i % 2 === 0 ? "bg-bg/30" : ""}>
              <td className="px-4 py-2 font-display text-ink">{r.team_name}</td>
              <td className="px-3 py-2 text-right font-mono tabular text-ink-muted">{r.n_challenges}</td>
              <td className="px-3 py-2 text-right font-mono tabular text-ink-muted">{r.n_overturned}</td>
              <td className="px-3 py-2 text-right font-mono tabular text-ink-muted">{(r.avg_p_overturn * 100).toFixed(0)}%</td>
              <td className="px-3 py-2 text-right font-mono tabular text-ink-muted">{(r.pct_above_threshold * 100).toFixed(0)}%</td>
              <td className="px-3 py-2 text-right font-mono tabular text-ink-muted">{r.realized_runs.toFixed(2)}</td>
              <td
                className="px-3 py-2 text-right font-mono tabular"
                style={{ color: r.ev_delta_vs_policy >= 0 ? "var(--color-strike)" : "var(--color-overturn)" }}
              >
                {r.ev_delta_vs_policy >= 0 ? "+" : ""}
                {r.ev_delta_vs_policy.toFixed(2)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
