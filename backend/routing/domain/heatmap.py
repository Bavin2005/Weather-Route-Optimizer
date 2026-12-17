"""Corridor grid for the weather heatmap. Pure functions."""

from __future__ import annotations

import math

from .geometry import EARTH_RADIUS_MI, Track

STEP_MIN_MILES = 15.0
TARGET_SAMPLES_PER_ROUTE = 30
OFFSET_MILES = 20.0
SNAP_DEGREES = 0.25
MAX_POINTS = 250


def corridor_points(tracks: list[Track]) -> list[tuple[float, float]]:
    """Points along every route plus one to each side, snapped to a coarse grid and de-duplicated.

    Spacing grows with route length so the point count stays bounded.
    """
    longest = max(t.total_miles for t in tracks)
    step = max(STEP_MIN_MILES, longest / TARGET_SAMPLES_PER_ROUTE)

    seen: dict[tuple[float, float], None] = {}
    for track in tracks:
        mile = 0.0
        while True:
            m = min(mile, track.total_miles)
            pos = track.at_mile(m)
            lat, lon = pos.lat, pos.lon
            bearing = _bearing_at(track, m)
            for offset_bearing, dist in ((0, 0.0), (bearing + 90, OFFSET_MILES), (bearing - 90, OFFSET_MILES)):
                p = (lat, lon) if dist == 0 else _destination(lat, lon, offset_bearing, dist)
                seen[_snap(*p)] = None
            if m >= track.total_miles:
                break
            mile += step
    points = list(seen)
    if len(points) > MAX_POINTS:
        stride = len(points) / MAX_POINTS
        points = [points[int(i * stride)] for i in range(MAX_POINTS)]
    return points


def _snap(lat: float, lon: float) -> tuple[float, float]:
    return round(round(lat / SNAP_DEGREES) * SNAP_DEGREES, 2), round(round(lon / SNAP_DEGREES) * SNAP_DEGREES, 2)


def _bearing_at(track: Track, mile: float) -> float:
    a = track.at_mile(max(0.0, mile - 2.0))
    b = track.at_mile(min(track.total_miles, mile + 2.0))
    p1, p2 = math.radians(a.lat), math.radians(b.lat)
    dl = math.radians(b.lon - a.lon)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return math.degrees(math.atan2(y, x)) % 360


def _destination(lat: float, lon: float, bearing_deg: float, miles: float) -> tuple[float, float]:
    d = miles / EARTH_RADIUS_MI
    br = math.radians(bearing_deg)
    p1, l1 = math.radians(lat), math.radians(lon)
    p2 = math.asin(math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(br))
    l2 = l1 + math.atan2(math.sin(br) * math.sin(d) * math.cos(p1), math.cos(d) - math.sin(p1) * math.sin(p2))
    return math.degrees(p2), (math.degrees(l2) + 540) % 360 - 180
