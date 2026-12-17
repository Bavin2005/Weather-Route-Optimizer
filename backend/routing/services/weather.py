"""Open-Meteo hourly forecast client (no API key needed)."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import httpx
from django.conf import settings
from django.core.cache import cache

from ..domain.weather_pick import HourlySeries

log = logging.getLogger(__name__)

BATCH_SIZE = 50  # locations per request
CACHE_SECONDS = 30 * 60
RETRY_DELAYS = (2.0, 5.0)  # seconds to wait after an HTTP 429 (provider rate limit)
HOURLY_VARS = "wind_speed_10m,rain,showers,snowfall"


class WeatherError(Exception):
    """Weather provider failed or returned something unusable."""


def _key(lat: float, lon: float) -> tuple[float, float]:
    # Forecast model grid is ~11 km, so 2 decimals (~0.7 mi) loses nothing and improves cache hits.
    return round(lat, 2), round(lon, 2)


def _cache_key(k: tuple[float, float], start_d, end_d) -> str:
    return f"wx:{k[0]:.2f}:{k[1]:.2f}:{start_d}:{end_d}"


def fetch_series(
    points: list[tuple[float, float]], start: datetime, end: datetime
) -> dict[tuple[float, float], HourlySeries]:
    """Hourly forecast for every point between `start` and `end` (UTC dates, inclusive).

    Returns a dict keyed by the rounded (lat, lon). Locations with no data are left out.
    """
    start_d, end_d = start.astimezone(timezone.utc).date(), end.astimezone(timezone.utc).date()
    unique = list(dict.fromkeys(_key(lat, lon) for lat, lon in points))

    result: dict[tuple[float, float], HourlySeries] = {}
    missing = []
    for k in unique:
        cached = cache.get(_cache_key(k, start_d, end_d))
        if cached is not None:
            result[k] = cached
        else:
            missing.append(k)

    batches = [missing[i:i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    if batches:
        with httpx.Client(timeout=20.0) as client, ThreadPoolExecutor(max_workers=3) as pool:
            for batch, series_list in zip(batches, pool.map(lambda b: _fetch_batch(client, b, start_d, end_d), batches)):
                for k, series in zip(batch, series_list):
                    if series is not None:
                        result[k] = series
                        cache.set(_cache_key(k, start_d, end_d), series, CACHE_SECONDS)
    return result


def lookup(series_by_key: dict, lat: float, lon: float) -> HourlySeries | None:
    return series_by_key.get(_key(lat, lon))


def _fetch_batch(client: httpx.Client, batch: list[tuple[float, float]], start_d, end_d) -> list[HourlySeries | None]:
    params = {
        "latitude": ",".join(f"{lat:.2f}" for lat, _ in batch),
        "longitude": ",".join(f"{lon:.2f}" for _, lon in batch),
        "hourly": HOURLY_VARS,
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
        "start_date": start_d.isoformat(),
        "end_date": end_d.isoformat(),
    }
    data = None
    for attempt in range(len(RETRY_DELAYS) + 1):
        try:
            resp = client.get(settings.OPEN_METEO_URL, params=params)
            if resp.status_code == 429:
                if attempt < len(RETRY_DELAYS):
                    time.sleep(RETRY_DELAYS[attempt])
                    continue
                raise WeatherError("The weather service is rate limiting requests. Please wait a minute and try again.")
            resp.raise_for_status()
            data = resp.json()
            break
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("Open-Meteo request failed: %s", exc)
            raise WeatherError("The weather service is unavailable. Please try again shortly.") from exc

    items = data if isinstance(data, list) else [data]
    if len(items) != len(batch):
        raise WeatherError("The weather service returned an unexpected response.")
    return [_parse(item) for item in items]


def _parse(item: dict) -> HourlySeries | None:
    hourly = item.get("hourly") or {}
    times = hourly.get("time")
    if not times:
        return None
    start = datetime.fromisoformat(times[0]).replace(tzinfo=timezone.utc)
    rain = hourly.get("rain") or []
    showers = hourly.get("showers") or []
    n = len(times)
    rain_total = [
        None if (rain[i] is None or showers[i] is None) else rain[i] + showers[i]
        for i in range(n)
    ] if len(rain) == n and len(showers) == n else [None] * n
    wind = hourly.get("wind_speed_10m") or [None] * n
    snow = hourly.get("snowfall") or [None] * n
    return HourlySeries(start=start, wind=wind, rain=rain_total, snow=snow)
