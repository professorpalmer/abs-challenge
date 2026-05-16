import type { AppData } from "./types";

let cache: AppData | null = null;

export async function loadAppData(): Promise<AppData> {
  if (cache) return cache;
  const res = await fetch("/app_data.json");
  if (!res.ok) throw new Error("Failed to load app data");
  cache = (await res.json()) as AppData;
  return cache;
}

export function fmtPct(value: number, digits = 1): string {
  return `${(value * 100).toFixed(digits)}%`;
}

export function fmtSignedPct(value: number, digits = 1): string {
  const sign = value > 0 ? "+" : "";
  return `${sign}${(value * 100).toFixed(digits)}%`;
}

export function fmtRuns(runs: number, digits = 2): string {
  const sign = runs > 0 ? "+" : "";
  return `${sign}${runs.toFixed(digits)} runs`;
}

// Plate constants -- 17 inches wide
export const PLATE_HALF_WIDTH_FT = 8.5 / 12;
