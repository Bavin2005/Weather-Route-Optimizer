import { useRef, useState } from "react";
import { ApiError, planTrip } from "./api";
import { Legend } from "./components/Legend";
import { MapView } from "./components/MapView";
import { RouteCards } from "./components/RouteCards";
import { TimeSlider } from "./components/TimeSlider";
import { TripForm } from "./components/TripForm";
import type { PlanRequest, PlanResponse } from "./types";

export default function App() {
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [hour, setHour] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);

  async function submit(req: PlanRequest) {
    abort.current?.abort();
    const ctrl = new AbortController();
    abort.current = ctrl;
    setLoading(true);
    setError(null);
    try {
      const result = await planTrip(req, ctrl.signal);
      setPlan(result);
      setSelectedId(result.recommended_route_id);
      setHour(0);
    } catch (e) {
      if ((e as Error).name === "AbortError") return;
      setError(e instanceof ApiError ? e.message : "Could not reach the server. Please try again.");
    } finally {
      if (abort.current === ctrl) setLoading(false);
    }
  }

  return (
    <div className="app">
      <aside className="panel">
        <h1>Weather-Aware Truck Routing</h1>
        <p className="sub">Pick the route with the least weather risk for your load.</p>
        <TripForm loading={loading} onSubmit={submit} />
        {error && <div className="error-banner" role="alert">{error}</div>}
        {loading && <div className="skeleton" aria-busy="true">Checking routes and forecasts… this can take a few seconds.</div>}
        {plan && !loading && selectedId && <RouteCards plan={plan} selectedId={selectedId} onSelect={setSelectedId} />}
        {!plan && !loading && !error && <p className="empty">Enter a trip to compare three truck routes against the forecast.</p>}
      </aside>
      <main className="stage">
        <MapView plan={plan} selectedId={selectedId} hour={hour} onSelect={setSelectedId} />
        {plan && (
          <div className="overlay">
            <TimeSlider start={plan.heatmap.start} hours={plan.heatmap.hours} value={hour} onChange={setHour} />
            <Legend />
          </div>
        )}
        {loading && <div className="busy-bar" />}
      </main>
    </div>
  );
}
