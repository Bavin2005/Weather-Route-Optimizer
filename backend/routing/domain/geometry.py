"""Route geometry: distance along a polyline and travel time at any point on it. Pure functions."""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass

METERS_PER_MILE = 1609.344
EARTH_RADIUS_MI = 3958.7613


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(a)))


@dataclass(frozen=True)
class Position:
    lat: float
    lon: float
    seconds: float  # travel time from the start of the route


class Track:
    """A route polyline with cumulative miles and cumulative seconds at every point."""

    def __init__(self, points: list[tuple[float, float]], cum_miles: list[float], cum_seconds: list[float]):
        self.points = points
        self.cum_miles = cum_miles
        self.cum_seconds = cum_seconds

    @property
    def total_miles(self) -> float:
        return self.cum_miles[-1]

    @property
    def total_seconds(self) -> float:
        return self.cum_seconds[-1]

    def at_mile(self, mile: float) -> Position:
        mile = max(0.0, min(mile, self.total_miles))
        i = bisect.bisect_right(self.cum_miles, mile) - 1
        i = min(max(i, 0), len(self.points) - 2)
        span = self.cum_miles[i + 1] - self.cum_miles[i]
        f = 0.0 if span <= 0 else (mile - self.cum_miles[i]) / span
        (la1, lo1), (la2, lo2) = self.points[i], self.points[i + 1]
        return Position(
            la1 + (la2 - la1) * f,
            lo1 + (lo2 - lo1) * f,
            self.cum_seconds[i] + (self.cum_seconds[i + 1] - self.cum_seconds[i]) * f,
        )


def build_track(
    points: list[tuple[float, float]],
    distance_m: float,
    duration_s: float,
    progress: list[dict] | None = None,
) -> Track:
    """Build a Track.

    `progress` is TomTom's list of {pointIndex, travelTimeInSeconds} anchors. Times between
    anchors are spread by distance. Without anchors, time is proportional to distance.
    """
    if len(points) < 2:
        raise ValueError("A route needs at least two points")

    raw = [0.0]
    for (la1, lo1), (la2, lo2) in zip(points, points[1:]):
        raw.append(raw[-1] + haversine_miles(la1, lo1, la2, lo2))

    official = distance_m / METERS_PER_MILE if distance_m else raw[-1]
    scale = official / raw[-1] if raw[-1] > 0 else 1.0
    cum_miles = [m * scale for m in raw]

    anchors = _time_anchors(progress, len(points), duration_s)
    cum_seconds = [0.0] * len(points)
    for (i0, t0), (i1, t1) in zip(anchors, anchors[1:]):
        d0, d1 = cum_miles[i0], cum_miles[i1]
        for i in range(i0, i1 + 1):
            f = 0.0 if d1 <= d0 else (cum_miles[i] - d0) / (d1 - d0)
            cum_seconds[i] = t0 + (t1 - t0) * f
    return Track(points, cum_miles, cum_seconds)


def _time_anchors(progress: list[dict] | None, n_points: int, duration_s: float) -> list[tuple[int, float]]:
    anchors: dict[int, float] = {}
    for p in progress or []:
        if "pointIndex" in p and "travelTimeInSeconds" in p and 0 <= p["pointIndex"] < n_points:
            anchors[int(p["pointIndex"])] = float(p["travelTimeInSeconds"])
    anchors.setdefault(0, 0.0)
    anchors.setdefault(n_points - 1, float(duration_s))
    ordered = sorted(anchors.items())
    # Keep times non-decreasing so interpolation never goes backwards.
    result, last = [], 0.0
    for idx, t in ordered:
        last = max(last, t)
        result.append((idx, last))
    return result
