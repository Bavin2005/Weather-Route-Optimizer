"""Weather risk classification. Pure functions, no I/O.

Thresholds and load rules come from the assessment brief. Where two ranges share
an endpoint, the lower bound belongs to the higher level (rain 0.25 -> High), except
the top bands, where the brief's ">" applies (rain 1.00 -> Severe, 1.01 -> No Travel).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.lower()


# Wind (mph): level starts at these values.
WIND_MODERATE, WIND_HIGH, WIND_SEVERE, WIND_NO_TRAVEL = 25.0, 35.0, 45.0, 55.0
# Rain (in/hr): Low < 0.10, then bands. Severe includes 1.00, No Travel is > 1.00.
RAIN_MODERATE, RAIN_HIGH, RAIN_SEVERE, RAIN_NO_TRAVEL_ABOVE = 0.10, 0.25, 0.50, 1.00
# Snow (in/hr): Severe includes 3.0, No Travel is > 3.0.
SNOW_MODERATE, SNOW_HIGH, SNOW_SEVERE, SNOW_NO_TRAVEL_ABOVE = 0.5, 1.0, 2.0, 3.0

# Load rules (lb). Both are strict "greater than".
HEAVY_LOAD_NO_TRAVEL_LB = 30_000
HEAVY_LOAD_SEVERE_LB = 40_000


def wind_level(mph: float) -> Risk:
    if mph >= WIND_NO_TRAVEL:
        return Risk.NO_TRAVEL
    if mph >= WIND_SEVERE:
        return Risk.SEVERE
    if mph >= WIND_HIGH:
        return Risk.HIGH
    if mph >= WIND_MODERATE:
        return Risk.MODERATE
    return Risk.LOW


def rain_level(in_per_hr: float) -> Risk:
    if in_per_hr > RAIN_NO_TRAVEL_ABOVE:
        return Risk.NO_TRAVEL
    if in_per_hr >= RAIN_SEVERE:
        return Risk.SEVERE
    if in_per_hr >= RAIN_HIGH:
        return Risk.HIGH
    if in_per_hr >= RAIN_MODERATE:
        return Risk.MODERATE
    return Risk.LOW


def snow_level(in_per_hr: float) -> Risk:
    if in_per_hr > SNOW_NO_TRAVEL_ABOVE:
        return Risk.NO_TRAVEL
    if in_per_hr >= SNOW_SEVERE:
        return Risk.SEVERE
    if in_per_hr >= SNOW_HIGH:
        return Risk.HIGH
    if in_per_hr >= SNOW_MODERATE:
        return Risk.MODERATE
    return Risk.LOW


def apply_load_rules(wind_mph: float, base: Risk, load_lbs: float) -> tuple[Risk, str | None]:
    """Raise the wind level for heavy loads. Never lowers it.

    Returns the (possibly raised) level and a note when a load rule changed it.
    """
    if wind_mph >= WIND_NO_TRAVEL:
        # The "any load" rule is already covered by wind_level; nothing to add.
        return base, None
    if WIND_SEVERE <= wind_mph < WIND_NO_TRAVEL and load_lbs > HEAVY_LOAD_NO_TRAVEL_LB:
        if base < Risk.NO_TRAVEL:
            return Risk.NO_TRAVEL, f"Wind {wind_mph:.0f} mph with load over {HEAVY_LOAD_NO_TRAVEL_LB:,} lb"
    if WIND_HIGH <= wind_mph < WIND_SEVERE and load_lbs > HEAVY_LOAD_SEVERE_LB:
        if base < Risk.SEVERE:
            return Risk.SEVERE, f"Wind {wind_mph:.0f} mph with load over {HEAVY_LOAD_SEVERE_LB:,} lb"
    return base, None


@dataclass(frozen=True)
class Assessment:
    wind: Risk
    rain: Risk
    snow: Risk
    load_adjusted_wind: Risk
    overall: Risk
    load_note: str | None
    reason: str


def assess(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lbs: float) -> Assessment:
    """Classify one checkpoint. Overall risk is the worst of wind (after load rules), rain and snow."""
    wind = wind_level(wind_mph)
    rain = rain_level(rain_in_hr)
    snow = snow_level(snow_in_hr)
    adjusted_wind, load_note = apply_load_rules(wind_mph, wind, load_lbs)
    overall = max(adjusted_wind, rain, snow)
    return Assessment(wind, rain, snow, adjusted_wind, overall, load_note,
                      _reason(overall, adjusted_wind, rain, snow, wind_mph, rain_in_hr, snow_in_hr, load_note))


def risk_level(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lbs: float) -> Risk:
    """Overall risk only. Used for the many heatmap points."""
    wind = wind_level(wind_mph)
    adjusted, _ = apply_load_rules(wind_mph, wind, load_lbs)
    return max(adjusted, rain_level(rain_in_hr), snow_level(snow_in_hr))


def _reason(overall, wind, rain, snow, wind_mph, rain_in_hr, snow_in_hr, load_note) -> str:
    if overall == Risk.LOW:
        return "All conditions low"
    parts = []
    if wind == overall:
        parts.append(load_note or f"Wind {wind_mph:.0f} mph")
    if rain == overall:
        parts.append(f"Rain {rain_in_hr:.2f} in/hr")
    if snow == overall:
        parts.append(f"Snow {snow_in_hr:.2f} in/hr")
    return f"{', '.join(parts)} -> {overall.label.replace('_', ' ')}"
