export type RiskLevel = "low" | "moderate" | "high" | "severe" | "no_travel";
export type CheckpointRisk = RiskLevel | "no_data";

export interface Place {
  label: string;
  lat: number;
  lon: number;
}

export interface PlanRequest {
  origin: Place;
  destination: Place;
  departure_at: string;
  load_lbs: number;
  interval_miles: number;
}

export interface Checkpoint {
  mile: number;
  lat: number;
  lon: number;
  eta: string;
  segment_miles: number;
  is_destination: boolean;
  weather: { wind_mph: number; rain_in_hr: number; snow_in_hr: number } | null;
  levels: { wind: RiskLevel; rain: RiskLevel; snow: RiskLevel; wind_after_load_rules: RiskLevel } | null;
  risk: CheckpointRisk;
  reason: string;
}

export interface RouteSummary {
  distance_mi: number;
  duration_s: number;
  arrival_at: string;
  miles_by_level: Record<RiskLevel, number>;
  no_data_miles: number;
  avg_risk: number;
  max_risk: RiskLevel;
  drivable: boolean;
}

export interface Route {
  id: string;
  rank: number;
  geometry: [number, number][];
  summary: RouteSummary;
  checkpoints: Checkpoint[];
}

export interface HeatPoint {
  lat: number;
  lon: number;
  /** Combined risk 0-4 for departure + 0..48 hours; -1 = no data. */
  r: number[];
}

export interface PlanResponse {
  departure_at: string;
  recommended_route_id: string;
  recommendation_reason: string;
  routes: Route[];
  heatmap: { start: string; hours: number; points: HeatPoint[] };
}
