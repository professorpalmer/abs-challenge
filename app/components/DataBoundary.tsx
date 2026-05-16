"use client";

import { useEffect, useState, type ReactNode } from "react";
import type { AppData } from "@/lib/types";
import { loadAppData } from "@/lib/data";

/**
 * Client-side data boundary. Loads the app_data.json once and passes it to
 * children. Renders a skeleton until ready.
 */
export function DataBoundary({ children }: { children: (data: AppData) => ReactNode }) {
  const [data, setData] = useState<AppData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadAppData()
      .then(setData)
      .catch((e) => setError(String(e)));
  }, []);

  if (error) {
    return (
      <div className="rounded-lg border border-overturn-soft bg-surface p-6 text-overturn">
        Failed to load data: {error}
      </div>
    );
  }
  if (!data) {
    return (
      <div className="rounded-lg border border-rule bg-surface p-6 text-ink-muted text-sm font-mono">
        Loading challenge data...
      </div>
    );
  }
  return <>{children(data)}</>;
}
