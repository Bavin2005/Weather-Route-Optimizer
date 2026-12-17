"""TomTom Search (geocoding) and Routing (truck routes) client."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

BASE = "https://api.tomtom.com"
LB_TO_KG = 0.45359237
GEOCODE_CACHE_SECONDS = 24 * 3600


class TomTomError(Exception):
    """Routing/geocoding provider problem. `status` is the HTTP status to return to our client."""

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class RawRoute:
    points: list[tuple[float, float]]  # (lat, lon)
    distance_m: float
    duration_s: float
    progress: list[dict]  # [{pointIndex, travelTimeInSeconds, distanceInMeters}]


def _key() -> str:
    if not settings.TOMTOM_API_KEY:
        raise TomTomError("Routing is not configured on the server (missing TOMTOM_API_KEY).", 503)
    return settings.TOMTOM_API_KEY


def geocode(query: str, limit: int = 6) -> list[dict]:
    query = query.strip()
    if len(query) < 2:
        return []
    cache_key = f"geo:{query.lower()}:{limit}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    try:
        resp = httpx.get(
            f"{BASE}/search/2/search/{quote(query, safe='')}.json",
            params={"key": _key(), "countrySet": "US", "limit": limit, "typeahead": "true"},
            timeout=10.0,
        )
        resp.raise_for_status()
        data = resp.json()
    except TomTomError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("TomTom geocode failed: %s", exc)
        raise TomTomError("Address search is unavailable. Please try again shortly.") from exc

    results = []
    for item in data.get("results", []):
        pos = item.get("position") or {}
        label = (item.get("address") or {}).get("freeformAddress")
        if label and "lat" in pos and "lon" in pos:
            results.append({"label": label, "lat": pos["lat"], "lon": pos["lon"]})
    cache.set(cache_key, results, GEOCODE_CACHE_SECONDS)
    return results


def calculate_routes(
    origin: tuple[float, float],
    destination: tuple[float, float],
    departure: datetime,
    load_lbs: float,
    alternatives: int = 2,
) -> list[RawRoute]:
    """Up to `alternatives + 1` truck routes. The first is TomTom's best route."""
    # TomTom rejects departure times in the past.
    depart_at = max(departure, datetime.now(timezone.utc) + timedelta(minutes=1))
    path = f"{origin[0]:.6f},{origin[1]:.6f}:{destination[0]:.6f},{destination[1]:.6f}"
    params = [
        ("key", _key()),
        ("travelMode", "truck"),
        ("vehicleCommercial", "true"),
        ("vehicleWeight", str(round(load_lbs * LB_TO_KG))),
        ("maxAlternatives", str(alternatives)),
        ("traffic", "true"),
        ("departAt", depart_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("routeRepresentation", "polyline"),
        ("extendedRouteRepresentation", "distance"),
        ("extendedRouteRepresentation", "travelTime"),
    ]
    try:
        resp = httpx.get(f"{BASE}/routing/1/calculateRoute/{path}/json", params=params, timeout=30.0)
    except httpx.HTTPError as exc:
        log.warning("TomTom routing failed: %s", exc)
        raise TomTomError("The routing service is unavailable. Please try again shortly.") from exc

    if resp.status_code == 400:
        raise TomTomError("No truck route could be found between these locations.", 422)
    if resp.status_code in (401, 403):
        raise TomTomError("Routing service rejected the API key.", 503)
    if resp.status_code == 429:
        raise TomTomError("Routing rate limit reached. Please wait a moment and retry.", 429)
    if resp.status_code != 200:
        log.warning("TomTom routing HTTP %s: %s", resp.status_code, resp.text[:300])
        raise TomTomError("The routing service returned an error. Please try again shortly.")

    return parse_routes(resp.json())


def parse_routes(data: dict) -> list[RawRoute]:
    routes = []
    for r in data.get("routes", []):
        points = [(p["latitude"], p["longitude"]) for leg in r.get("legs", []) for p in leg.get("points", [])]
        # Points are kept as-is so TomTom's progress pointIndex values still line up.
        summary = r.get("summary", {})
        progress = r.get("progress") or [p for leg in r.get("legs", []) for p in leg.get("progress", [])]
        if len(points) >= 2 and summary.get("lengthInMeters"):
            routes.append(RawRoute(points, summary["lengthInMeters"], summary["travelTimeInSeconds"], progress))
    if not routes:
        raise TomTomError("No truck route could be found between these locations.", 422)
    return routes
