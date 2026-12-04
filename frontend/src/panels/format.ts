import type { Hospital } from "../contract/types";

export const occupancy = (h: Hospital) => (h.occupied_beds + h.occupied_icu) / h.total_beds;

export function occupancyLevel(h: Hospital): "normal" | "warning" | "critical" {
  const share = occupancy(h);
  if (share > 0.9) return "critical";
  return share >= 0.8 ? "warning" : "normal";
}

export const percent = (share: number) => `${Math.round(share * 100)}%`;

export const count = (value: number) => value.toLocaleString("en-IN");

/** "2022-09-04T18:25" as "4 Sep 18:25". */
export function stamp(clock: string): string {
  const date = new Date(clock);
  if (Number.isNaN(date.getTime())) return clock;
  const day = date.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  return `${day} ${clock.slice(11, 16)}`;
}
