"""Place weather checkpoints along a route. Pure functions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .geometry import Track

ALLOWED_INTERVALS = (10, 25, 50)
MIN_LAST_GAP_MILES = 0.5  # don't add a checkpoint right next to the destination one


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    lat: float
    lon: float
    eta: datetime
    segment_miles: float  # miles from this checkpoint to the next one (0 at the destination)
    is_destination: bool = False


def make_checkpoints(track: Track, departure: datetime, interval_miles: float) -> list[Checkpoint]:
    """Checkpoints at mile 0, N, 2N, ... and the destination, each with its ETA."""
    if interval_miles <= 0:
        raise ValueError("interval_miles must be positive")
    total = track.total_miles
    miles: list[float] = []
    m = 0.0
    while m < total - MIN_LAST_GAP_MILES:
        miles.append(m)
        m += interval_miles
    miles.append(total)

    result = []
    for i, mile in enumerate(miles):
        pos = track.at_mile(mile)
        is_last = i == len(miles) - 1
        result.append(Checkpoint(
            mile=round(mile, 2),
            lat=pos.lat,
            lon=pos.lon,
            eta=departure + timedelta(seconds=pos.seconds),
            segment_miles=0.0 if is_last else miles[i + 1] - mile,
            is_destination=is_last,
        ))
    return result
