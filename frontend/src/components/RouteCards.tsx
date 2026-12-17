import { RISK_COLORS, RISK_LABELS, RISK_ORDER, formatDateTime, formatDuration } from "../lib";
import type { PlanResponse, Route } from "../types";

interface Props {
  plan: PlanResponse;
  selectedId: string;
  onSelect: (id: string) => void;
}

export function RouteCards({ plan, selectedId, onSelect }: Props) {
  const fastest = Math.min(...plan.routes.map((r) => r.summary.duration_s));
  return (
    <section className="routes" aria-label="Route options">
      {plan.routes.map((route) => (
        <RouteCard
          key={route.id}
          route={route}
          selected={route.id === selectedId}
          recommended={route.id === plan.recommended_route_id}
          fastest={route.summary.duration_s === fastest}
          reason={route.id === plan.recommended_route_id ? plan.recommendation_reason : undefined}
          onSelect={onSelect}
        />
      ))}
    </section>
  );
}

interface CardProps {
  route: Route;
  selected: boolean;
  recommended: boolean;
  fastest: boolean;
  reason?: string;
  onSelect: (id: string) => void;
}

function RouteCard({ route, selected, recommended, fastest, reason, onSelect }: CardProps) {
  const s = route.summary;
  const total = RISK_ORDER.reduce((sum, k) => sum + s.miles_by_level[k], 0) + s.no_data_miles || 1;
  return (
    <button className={`card ${selected ? "selected" : ""}`} onClick={() => onSelect(route.id)} aria-pressed={selected}>
      <header>
        <strong>Route {route.rank}</strong>
        {recommended && <span className="badge good">Recommended</span>}
        {fastest && <span className="badge">Fastest</span>}
        {!s.drivable && <span className="badge bad">Not drivable at this time</span>}
      </header>
      {reason && <p className="reason">{reason}</p>}
      <dl className="stats">
        <div><dt>Distance</dt><dd>{s.distance_mi.toLocaleString()} mi</dd></div>
        <div><dt>Drive time</dt><dd>{formatDuration(s.duration_s)}</dd></div>
        <div><dt>Arrive</dt><dd>{formatDateTime(s.arrival_at)}</dd></div>
        <div><dt>Avg risk</dt><dd>{s.avg_risk.toFixed(2)} / 4</dd></div>
      </dl>
      <div className="bar" role="img" aria-label="Miles by risk level">
        {RISK_ORDER.map((k) => s.miles_by_level[k] > 0 && (
          <span key={k} style={{ width: `${(s.miles_by_level[k] / total) * 100}%`, background: RISK_COLORS[k] }} />
        ))}
        {s.no_data_miles > 0 && <span style={{ width: `${(s.no_data_miles / total) * 100}%`, background: RISK_COLORS.no_data }} />}
      </div>
      <ul className="miles">
        {RISK_ORDER.filter((k) => s.miles_by_level[k] > 0).map((k) => (
          <li key={k}><i style={{ background: RISK_COLORS[k] }} />{RISK_LABELS[k]} {s.miles_by_level[k].toFixed(0)} mi</li>
        ))}
        {s.no_data_miles > 0 && <li><i style={{ background: RISK_COLORS.no_data }} />No forecast {s.no_data_miles.toFixed(0)} mi</li>}
      </ul>
    </button>
  );
}
