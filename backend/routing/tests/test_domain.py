from datetime import datetime, timedelta, timezone

import pytest

from routing.domain.checkpoints import make_checkpoints
from routing.domain.geometry import METERS_PER_MILE, build_track, haversine_miles
from routing.domain.ranking import ScoredSegment, explain, rank_routes, score_route
from routing.domain.risk import Risk
from routing.domain.weather_pick import HourlySeries, sample

UTC = timezone.utc
T0 = datetime(2025, 1, 20, 12, 0, tzinfo=UTC)

# A straight line due north, ~1 degree latitude = ~69 miles, 11 points
LINE = [(40.0 + i * 0.1, -100.0) for i in range(11)]


def line_track(duration_s=3600.0, progress=None):
    miles = haversine_miles(*LINE[0], *LINE[-1])
    return build_track(LINE, miles * METERS_PER_MILE, duration_s, progress)


# ---- geometry / checkpoints
def test_track_total_matches_official_distance():
    t = build_track(LINE, 100 * METERS_PER_MILE, 7200)
    assert t.total_miles == pytest.approx(100)
    assert t.total_seconds == 7200


def test_checkpoints_every_interval_and_destination():
    track = build_track(LINE, 69 * METERS_PER_MILE, 6900)
    cps = make_checkpoints(track, T0, 25)
    assert [c.mile for c in cps] == [0, 25, 50, 69]
    assert [round(c.segment_miles) for c in cps] == [25, 25, 19, 0]
    assert cps[-1].is_destination and not cps[0].is_destination
    assert cps[0].eta == T0
    assert cps[-1].eta == T0 + timedelta(seconds=6900)


def test_no_duplicate_checkpoint_near_destination():
    track = build_track(LINE, 50.2 * METERS_PER_MILE, 3000)
    cps = make_checkpoints(track, T0, 25)
    assert [c.mile for c in cps] == [0, 25, 50.2]


def test_eta_uses_progress_anchors_not_constant_speed():
    # First half of the miles takes 10% of the time, so the 25 mi mark is early.
    progress = [{"pointIndex": 0, "travelTimeInSeconds": 0},
                {"pointIndex": 5, "travelTimeInSeconds": 360},
                {"pointIndex": 10, "travelTimeInSeconds": 3600}]
    track = line_track(3600, progress)
    assert track.at_mile(track.total_miles / 2).seconds == pytest.approx(360, abs=1)
    cps = make_checkpoints(track, T0, 10)
    assert (cps[3].eta - T0).total_seconds() < 1800  # mile 30 is before the midpoint, well under half the time


def test_checkpoint_positions_lie_on_route():
    track = build_track(LINE, 69 * METERS_PER_MILE, 6900)
    for c in make_checkpoints(track, T0, 10):
        assert c.lon == pytest.approx(-100.0)
        assert 40.0 <= c.lat <= 41.0


# ---- weather picking
def series(n=10):
    return HourlySeries(
        start=T0,
        wind=[float(10 * i) for i in range(n)],  # wind at hour i = 10*i
        rain=[0.01 * i for i in range(n)],  # rain slot i = 0.01*i
        snow=[0.0] * n,
    )


def test_wind_uses_nearest_hour():
    s = series()
    assert sample(s, T0 + timedelta(hours=2, minutes=20)).wind_mph == 20
    assert sample(s, T0 + timedelta(hours=2, minutes=40)).wind_mph == 30


def test_precip_uses_hour_ending_after_eta():
    s = series()
    # 14:20 -> the slot stamped 15:00 (index 3)
    assert sample(s, T0 + timedelta(hours=2, minutes=20)).rain_in_hr == pytest.approx(0.03)
    # exactly 14:00 -> slot stamped 14:00 (index 2)
    assert sample(s, T0 + timedelta(hours=2)).rain_in_hr == pytest.approx(0.02)


def test_outside_forecast_is_none():
    s = series(5)
    assert sample(s, T0 - timedelta(hours=2)) is None
    assert sample(s, T0 + timedelta(hours=30)) is None


def test_missing_values_are_none():
    s = HourlySeries(T0, [None, 5.0], [0.0, 0.0], [0.0, 0.0])
    assert sample(s, T0) is None


# ---- ranking
def seg(risk, miles):
    return ScoredSegment(risk, miles)


def test_score_miles_and_weighted_average():
    sc = score_route([seg(Risk.LOW, 50), seg(Risk.HIGH, 25), seg(Risk.SEVERE, 25), seg(None, 10)], 3600)
    assert sc.miles_by_level["low"] == 50 and sc.miles_by_level["high"] == 25
    assert sc.no_data_miles == 10
    assert sc.avg_risk == pytest.approx((0 * 50 + 2 * 25 + 3 * 25) / 100)
    assert sc.max_risk == Risk.SEVERE and sc.drivable


def test_no_travel_makes_route_not_drivable():
    assert not score_route([seg(Risk.NO_TRAVEL, 10)], 1).drivable


def test_rank_severe_before_high_before_avg_before_time():
    a = score_route([seg(Risk.SEVERE, 10)], 100)
    b = score_route([seg(Risk.HIGH, 100)], 900)
    assert rank_routes({"a": a, "b": b}) == ["b", "a"]  # fewer Severe wins over fewer High

    c = score_route([seg(Risk.HIGH, 10), seg(Risk.LOW, 90)], 900)
    d = score_route([seg(Risk.HIGH, 20), seg(Risk.LOW, 80)], 100)
    assert rank_routes({"c": c, "d": d}) == ["c", "d"]  # fewer High wins over faster

    e = score_route([seg(Risk.MODERATE, 50), seg(Risk.LOW, 50)], 900)
    f = score_route([seg(Risk.MODERATE, 80), seg(Risk.LOW, 20)], 100)
    assert rank_routes({"e": e, "f": f}) == ["e", "f"]  # lower avg risk wins over faster

    g = score_route([seg(Risk.LOW, 100)], 500)
    h = score_route([seg(Risk.LOW, 100)], 400)
    assert rank_routes({"g": g, "h": h}) == ["h", "g"]  # tie on risk -> faster


def test_no_travel_route_ranks_last():
    ok = score_route([seg(Risk.SEVERE, 100)], 9000)
    bad = score_route([seg(Risk.NO_TRAVEL, 5), seg(Risk.LOW, 95)], 100)
    assert rank_routes({"bad": bad, "ok": ok}) == ["ok", "bad"]


def test_explain_names_deciding_criterion():
    a = score_route([seg(Risk.SEVERE, 10)], 100)
    b = score_route([seg(Risk.HIGH, 100)], 900)
    assert "Severe" in explain({"a": a, "b": b})
    g = score_route([seg(Risk.LOW, 100)], 500)
    h = score_route([seg(Risk.LOW, 100)], 400)
    assert "travel time" in explain({"g": g, "h": h})
