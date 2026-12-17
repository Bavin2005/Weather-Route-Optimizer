"""Pick the forecast values that apply at a given time. Pure functions.

Open-Meteo conventions (UTC, hourly):
  * wind_speed_10m is an instant value at HH:00, so the nearest hour is used.
  * rain, showers and snowfall are sums over the PRECEDING hour. The value stamped HH:00
    covers (HH-1, HH]. A truck arriving at 14:20 is driving through the hour that ends at
    15:00, so the 15:00 value is used.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class HourlySeries:
    """Hourly forecast for one location. Index i is `start + i hours` (UTC)."""

    start: datetime
    wind: list[float | None]
    rain: list[float | None]
    snow: list[float | None]

    def __len__(self) -> int:
        return len(self.wind)


def _hours_since_start(series: HourlySeries, t: datetime) -> float:
    return (t.astimezone(timezone.utc) - series.start).total_seconds() / 3600.0


def sample(series: HourlySeries, t: datetime) -> Weather | None:
    """Weather the truck meets at time `t`, or None if the forecast does not cover it."""
    h = _hours_since_start(series, t)
    wind_i = int(math.floor(h + 0.5))  # nearest hour
    precip_i = int(math.ceil(h - 1e-9))  # hour slot that ends at or after t
    n = len(series)
    if not (0 <= wind_i < n and 0 <= precip_i < n):
        return None
    wind = series.wind[wind_i]
    rain = series.rain[precip_i]
    snow = series.snow[precip_i]
    if wind is None or rain is None or snow is None:
        return None
    return Weather(float(wind), float(rain), float(snow))


def floor_to_hour(t: datetime) -> datetime:
    t = t.astimezone(timezone.utc)
    return t.replace(minute=0, second=0, microsecond=0)


def hour_times(start: datetime, hours: int) -> list[datetime]:
    return [floor_to_hour(start) + timedelta(hours=h) for h in range(hours + 1)]
