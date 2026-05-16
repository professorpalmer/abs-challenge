"use client";

import type { AppData } from "@/lib/types";

export function StatsBar({ data }: { data: AppData }) {
  const stats = [
    { label: "Challenges in dataset", value: data.meta.n_challenges.toLocaleString() },
    { label: "Total pitches", value: data.meta.n_pitches.toLocaleString() },
    {
      label: "League overturn rate",
      value: `${(data.meta.overall_overturn_rate * 100).toFixed(0)}%`,
      hint: "the L0 prior",
    },
    {
      label: "Holdout starts",
      value: data.meta.holdout_start,
      hint: "chronological split",
    },
  ];
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
      {stats.map((s) => (
        <div key={s.label} className="rounded-md border border-rule bg-surface p-4">
          <div className="font-mono text-[10px] uppercase tracking-widest text-ink-faint">
            {s.label}
          </div>
          <div className="mt-1 font-display text-2xl text-ink tabular">{s.value}</div>
          {s.hint && (
            <div className="text-[11px] font-mono text-ink-faint mt-1">{s.hint}</div>
          )}
        </div>
      ))}
    </div>
  );
}
