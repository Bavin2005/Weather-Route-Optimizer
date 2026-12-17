import type { CheckpointRisk, RiskLevel } from "./types";

export const RISK_COLORS: Record<CheckpointRisk, string> = {
  low: "#2e9e5b",
  moderate: "#e6c229",
  high: "#f08a24",
  severe: "#d7263d",
  no_travel: "#5b1a8b",
  no_data: "#8a8f98",
};

export const RISK_LABELS: Record<CheckpointRisk, string> = {
  low: "Low",
  moderate: "Moderate",
  high: "High",
  severe: "Severe",
  no_travel: "No Travel",
  no_data: "No data",
};

export const RISK_ORDER: RiskLevel[] = ["low", "moderate", "high", "severe", "no_travel"];

export function formatDuration(seconds: number): string {
  const m = Math.round(seconds / 60);
  const h = Math.floor(m / 60);
  return h ? `${h} h ${m % 60} min` : `${m} min`;
}

const dateTime = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});
export const formatDateTime = (iso: string | Date) => dateTime.format(new Date(iso));

/** Value for an <input type="datetime-local"> in the user's local time. */
export function toLocalInputValue(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
