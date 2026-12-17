import pytest

from routing.domain.risk import Risk, assess, rain_level, risk_level, snow_level, wind_level

L, M, H, S, N = Risk.LOW, Risk.MODERATE, Risk.HIGH, Risk.SEVERE, Risk.NO_TRAVEL


@pytest.mark.parametrize("mph,expected", [
    (0, L), (24.9, L), (25, M), (34.9, M), (35, H), (44.9, H), (45, S), (54.9, S), (55, N), (80, N),
])
def test_wind_boundaries(mph, expected):
    assert wind_level(mph) == expected


@pytest.mark.parametrize("rate,expected", [
    (0, L), (0.099, L), (0.10, M), (0.249, M), (0.25, H), (0.499, H),
    (0.50, S), (1.00, S), (1.01, N),
])
def test_rain_boundaries(rate, expected):
    assert rain_level(rate) == expected


@pytest.mark.parametrize("rate,expected", [
    (0, L), (0.49, L), (0.5, M), (0.99, M), (1.0, H), (1.99, H), (2.0, S), (3.0, S), (3.01, N),
])
def test_snow_boundaries(rate, expected):
    assert snow_level(rate) == expected


# Load rules
def test_any_load_no_travel_at_55_mph():
    assert risk_level(55, 0, 0, 1) == N


def test_heavy_load_in_45_to_54_is_no_travel():
    assert risk_level(45, 0, 0, 30_001) == N
    assert risk_level(54.9, 0, 0, 80_000) == N


def test_load_at_exactly_30000_is_not_heavy():
    assert risk_level(50, 0, 0, 30_000) == S


def test_heavy_load_in_35_to_44_is_severe():
    assert risk_level(35, 0, 0, 40_001) == S
    assert risk_level(44.9, 0, 0, 60_000) == S


def test_load_at_exactly_40000_is_not_heavy():
    assert risk_level(40, 0, 0, 40_000) == H


def test_load_never_lowers_risk():
    # Rain is already Severe; the wind load rule gives Severe too, result stays Severe.
    assert risk_level(36, 0.6, 0, 45_000) == S
    # Light load, high wind, no rain: stays High.
    assert risk_level(36, 0, 0, 10_000) == H


def test_load_rules_do_not_apply_below_35_mph():
    assert risk_level(30, 0, 0, 80_000) == M


def test_overall_is_worst_of_the_three():
    assert risk_level(10, 0.30, 0.1, 10_000) == H
    assert risk_level(10, 0.01, 2.5, 10_000) == S
    assert risk_level(10, 1.5, 0, 10_000) == N


def test_reason_names_deciding_condition():
    a = assess(47, 0.0, 0.0, 35_000)
    assert a.overall == N
    assert "30,000" in a.reason and "no travel" in a.reason
    b = assess(10, 0.3, 0.0, 10_000)
    assert b.overall == H and "Rain 0.30" in b.reason and "Wind" not in b.reason
    assert assess(5, 0, 0, 1000).reason == "All conditions low"
