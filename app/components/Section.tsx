import type { ReactNode } from "react";
import clsx from "clsx";

type Variant = "default" | "ink";

export function Section({
  id,
  eyebrow,
  title,
  lede,
  children,
  variant = "default",
}: {
  id?: string;
  eyebrow?: ReactNode;
  title?: ReactNode;
  lede?: ReactNode;
  children: ReactNode;
  variant?: Variant;
}) {
  return (
    <section
      id={id}
      className={clsx(
        "border-t border-rule",
        variant === "ink" ? "bg-surface-2" : "bg-bg"
      )}
    >
      <div className="mx-auto max-w-5xl px-6 py-20 md:py-28">
        {eyebrow && (
          <div className="mb-3 font-mono text-[11px] uppercase tracking-[0.18em] text-zone">
            {eyebrow}
          </div>
        )}
        {title && (
          <h2 className="font-display text-3xl md:text-5xl font-medium leading-[1.05] tracking-tight text-ink">
            {title}
          </h2>
        )}
        {lede && (
          <div className="mt-6 max-w-3xl space-y-4 text-[15px] leading-relaxed text-ink-muted">
            {lede}
          </div>
        )}
        <div className="mt-10">{children}</div>
      </div>
    </section>
  );
}
