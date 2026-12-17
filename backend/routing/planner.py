"""Orchestrates one trip plan: routes -> checkpoints -> weather -> risk -> ranking -> heatmap."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .domain import heatmap, ranking
from .domain.checkpoints import Checkpoint, make_checkpoints
from .domain.geometry import Track, build_track
from .domain.risk import assess, risk_level
from .domain.weather_pick import floor_to_hour, sample
from .services import tomtom, weather

HEATMAP_HOURS = 48
MAX_GEOMETRY_POINTS = 1500


@dataclass(frozen=True)
class PlanRequest:
    origin: tuple[float, float]  # lat, lon
    destination: tuple[float, float]
    departure: datetime  # timezone-aware
    load_lbs: float
    interval_miles: int


def plan_trip(req: PlanRequest, route_provider=None, weather_provider=None) -> dict:
    route_provider = route_provider or tomtom.calculate_routes
    weather_provider = weather_provider or weather.fetch_series

    raw_routes = route_provider(req.origin, req.destination, req.departure, req.load_lbs)
    tracks = [build_track(r.points, r.distance_m, r.duration_s, r.progress) for r in raw_routes]
    checkpoints = [make_checkpoints(t, req.departure, req.interval_miles) for t in tracks]
    grid = heatmap.corridor_points(tracks)

    # One batched weather request set for checkpoints and heatmap together.
    all_points = [(c.lat, c.lon) for cps in checkpoints for c in cps] + grid
    last_eta = max(c.eta for cps in checkpoints for c in cps)
    window_end = max(last_eta, req.departure + timedelta(hours=HEATMAP_HOURS)) + timedelta(hours=1)
    series = weather_provider(all_points, floor_to_hour(req.departure), window_end)

    route_dicts, scores = [], {}
    for i, (raw, track, cps) in enumerate(zip(raw_routes, tracks, checkpoints), start=1):
        rid = f"r{i}"
        cp_dicts, segments = _score_checkpoints(cps, series, req.load_lbs)
        score = ranking.score_route(segments, track.total_seconds)
        scores[rid] = score
        route_dicts.append({
            "id": rid,
            "geometry": _geometry(track),
            "summary": _summary(score, track, req.departure),
            "checkpoints": cp_dicts,
        })

    order = ranking.rank_routes(scores)
    by_id = {r["id"]: r for r in route_dicts}
    ranked = []
    for rank, rid in enumerate(order, start=1):
        by_id[rid]["rank"] = rank
        ranked.append(by_id[rid])

    return {
        "departure_at": req.departure.astimezone(timezone.utc).isoformat(),
        "recommended_route_id": order[0],
        "recommendation_reason": ranking.explain(scores),
        "routes": ranked,
        "heatmap": _heatmap(grid, series, req),
    }


def _score_checkpoints(cps: list[Checkpoint], series: dict, load_lbs: float):
    out, segments = [], []
    for cp in cps:
        s = weather.lookup(series, cp.lat, cp.lon)
        w = sample(s, cp.eta) if s else None
        item = {
            "mile": cp.mile,
            "lat": round(cp.lat, 5),
            "lon": round(cp.lon, 5),
            "eta": cp.eta.astimezone(timezone.utc).isoformat(),
            "segment_miles": round(cp.segment_miles, 2),
            "is_destination": cp.is_destination,
        }
        if w is None:
            item.update(weather=None, levels=None, risk="no_data", reason="No forecast data for this time")
            segments.append(ranking.ScoredSegment(None, cp.segment_miles))
        else:
            a = assess(w.wind_mph, w.rain_in_hr, w.snow_in_hr, load_lbs)
            item.update(
                weather={"wind_mph": round(w.wind_mph, 1), "rain_in_hr": round(w.rain_in_hr, 3),
                         "snow_in_hr": round(w.snow_in_hr, 3)},
                levels={"wind": a.wind.label, "rain": a.rain.label, "snow": a.snow.label,
                        "wind_after_load_rules": a.load_adjusted_wind.label},
                risk=a.overall.label,
                reason=a.reason,
            )
            segments.append(ranking.ScoredSegment(a.overall, cp.segment_miles))
        out.append(item)
    return out, segments


def _summary(score: ranking.RouteScore, track: Track, departure: datetime) -> dict:
    return {
        "distance_mi": round(track.total_miles, 1),
        "duration_s": round(track.total_seconds),
        "arrival_at": (departure + timedelta(seconds=track.total_seconds)).astimezone(timezone.utc).isoformat(),
        "miles_by_level": {k: round(v, 1) for k, v in score.miles_by_level.items()},
        "no_data_miles": round(score.no_data_miles, 1),
        "avg_risk": round(score.avg_risk, 2),
        "max_risk": score.max_risk.label,
        "drivable": score.drivable,
    }


def _geometry(track: Track) -> list[list[float]]:
    """[lon, lat] pairs, thinned so long routes stay a reasonable payload."""
    pts = track.points
    stride = max(1, len(pts) // MAX_GEOMETRY_POINTS)
    thinned = pts[::stride]
    if thinned[-1] != pts[-1]:
        thinned.append(pts[-1])
    return [[round(lon, 5), round(lat, 5)] for lat, lon in thinned]


def _heatmap(grid: list[tuple[float, float]], series: dict, req: PlanRequest) -> dict:
    """Combined risk (0-4, -1 = no data) for every grid point at departure + 0..48 hours."""
    times = [req.departure + timedelta(hours=h) for h in range(HEATMAP_HOURS + 1)]
    points = []
    for lat, lon in grid:
        s = weather.lookup(series, lat, lon)
        risks = []
        for t in times:
            w = sample(s, t) if s else None
            risks.append(-1 if w is None else int(risk_level(w.wind_mph, w.rain_in_hr, w.snow_in_hr, req.load_lbs)))
        points.append({"lat": lat, "lon": lon, "r": risks})
    return {"start": req.departure.astimezone(timezone.utc).isoformat(), "hours": HEATMAP_HOURS, "points": points}
