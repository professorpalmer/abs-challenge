import clsx from "clsx";

type Props = {
  num: number;
  title: string;
  tagline: string;
  prevBrier?: number;
  newBrier: number;
};

export function LevelBadge({ num, title, tagline, prevBrier, newBrier }: Props) {
  const delta = prevBrier !== undefined ? newBrier - prevBrier : undefined;
  const sign = delta !== undefined ? (delta < 0 ? "-" : "+") : "";
  const better = delta !== undefined && delta < 0;
  return (
    <div className="my-8 rounded-lg border border-rule bg-surface p-6 md:p-7">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-widest text-ink-faint">
            Level {num}
          </div>
          <div className="mt-1 font-display text-2xl text-ink">{title}</div>
          <div className="font-mono text-[12px] uppercase text-ink-muted">{tagline}</div>
        </div>

        <div className="flex items-end gap-8">
          <div>
            <div className="font-mono text-[10px] uppercase tracking-widest text-ink-faint">
              Holdout Brier
            </div>
            <div className="mt-1 font-mono text-3xl tabular text-ink">{newBrier.toFixed(4)}</div>
          </div>
          {delta !== undefined && (
            <div>
              <div className="font-mono text-[10px] uppercase tracking-widest text-ink-faint">
                vs prev
              </div>
              <div
                className={clsx(
                  "mt-1 font-mono text-2xl tabular",
                  better ? "text-strike" : "text-overturn"
                )}
              >
                {sign}
                {Math.abs(delta).toFixed(4)}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
