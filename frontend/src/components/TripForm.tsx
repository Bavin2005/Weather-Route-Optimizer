import { useState } from "react";
import { toLocalInputValue } from "../lib";
import type { Place, PlanRequest } from "../types";
import { PlaceInput } from "./PlaceInput";

interface Props {
  loading: boolean;
  onSubmit: (req: PlanRequest) => void;
}

const MAX_LOAD = 80_000;

function defaultDeparture(): string {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  d.setMinutes(0, 0, 0);
  return toLocalInputValue(d);
}

export function TripForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Place | null>(null);
  const [destination, setDestination] = useState<Place | null>(null);
  const [departure, setDeparture] = useState(defaultDeparture);
  const [load, setLoad] = useState("40000");
  const [interval, setInterval] = useState(25);
  const [errors, setErrors] = useState<string[]>([]);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const problems: string[] = [];
    const loadLbs = Number(load);
    const when = new Date(departure);
    if (!origin) problems.push("Choose an origin from the suggestions.");
    if (!destination) problems.push("Choose a destination from the suggestions.");
    if (!Number.isFinite(loadLbs) || loadLbs < 1 || loadLbs > MAX_LOAD)
      problems.push(`Load must be between 1 and ${MAX_LOAD.toLocaleString()} lb.`);
    if (Number.isNaN(when.getTime())) problems.push("Enter a departure date and time.");
    setErrors(problems);
    if (problems.length || !origin || !destination) return;
    onSubmit({
      origin,
      destination,
      departure_at: when.toISOString(),
      load_lbs: loadLbs,
      interval_miles: interval,
    });
  }

  return (
    <form className="trip-form" onSubmit={submit} noValidate>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} />
      <div className="row">
        <label className="field">
          <span>Departure</span>
          <input type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} />
        </label>
        <label className="field narrow">
          <span>Load (lb)</span>
          <input type="number" min={1} max={MAX_LOAD} step={100} value={load} onChange={(e) => setLoad(e.target.value)} />
        </label>
      </div>
      <label className="field">
        <span>Weather checkpoint every</span>
        <select value={interval} onChange={(e) => setInterval(Number(e.target.value))}>
          <option value={10}>10 miles</option>
          <option value={25}>25 miles</option>
          <option value={50}>50 miles</option>
        </select>
      </label>
      {errors.length > 0 && (
        <ul className="error-list" role="alert">
          {errors.map((m) => <li key={m}>{m}</li>)}
        </ul>
      )}
      <button type="submit" className="primary" disabled={loading}>
        {loading ? "Planning routes…" : "Find safest route"}
      </button>
    </form>
  );
}
