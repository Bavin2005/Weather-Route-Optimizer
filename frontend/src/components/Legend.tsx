import { RISK_COLORS, RISK_LABELS } from "../lib";
import type { CheckpointRisk } from "../types";

const ITEMS: CheckpointRisk[] = ["low", "moderate", "high", "severe", "no_travel", "no_data"];

export function Legend() {
  return (
    <div className="legend" aria-label="Legend">
      {ITEMS.map((k) => (
        <span key={k}><i style={{ background: RISK_COLORS[k] }} />{RISK_LABELS[k]}</span>
      ))}
    </div>
  );
}
