from datetime import datetime, timedelta, timezone

import pytest
from rest_framework.test import APIClient

from routing.domain.weather_pick import HourlySeries
from routing.planner import PlanRequest, plan_trip
from routing.services import tomtom
from routing.services.tomtom import RawRoute

DEP = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(hours=2)


def straight_route(lon, lat0=40.0, lat1=41.0, minutes=90):
    n = 20
    pts = [(lat0 + (lat1 - lat0) * i / n, lon) for i in range(n + 1)]
    return RawRoute(pts, distance_m=69 * 1609.344, duration_s=minutes * 60, progress=[])


def fake_routes(*lons_minutes):
    def provider(origin, destination, departure, load_lbs):
        return [straight_route(lon, minutes=m) for lon, m in lons_minutes]
    return provider


def fake_weather(storm_lon_above=None, wind=5.0, storm_wind=50.0):
    """Hourly series for any point; wind is `storm_wind` east of `storm_lon_above`."""
    def provider(points, start, end):
        out = {}
        hours = int((end - start).total_seconds() // 3600) + 2
        for lat, lon in points:
            w = storm_wind if storm_lon_above is not None and lon > storm_lon_above else wind
            out[(round(lat, 2), round(lon, 2))] = HourlySeries(
                start=start.replace(minute=0, second=0, microsecond=0),
                wind=[w] * hours, rain=[0.0] * hours, snow=[0.0] * hours)
        return out
    return provider


def request(load=20_000, interval=25):
    return PlanRequest((40.0, -100.0), (41.0, -100.0), DEP, load, interval)


def test_clear_weather_all_low_and_fastest_wins():
    res = plan_trip(request(), fake_routes((-100.0, 120), (-100.5, 90), (-101.0, 100)), fake_weather())
    assert [r["id"] for r in res["routes"]] == ["r2", "r3", "r1"]
    assert res["recommended_route_id"] == "r2"
    assert "travel time" in res["recommendation_reason"]
    best = res["routes"][0]
    assert best["summary"]["miles_by_level"]["low"] == pytest.approx(69, abs=0.2)
    assert best["summary"]["drivable"] and best["summary"]["avg_risk"] == 0


def test_storm_route_loses_even_if_faster():
    # Route at lon -99.5 is faster but runs through 50 mph wind (Severe for a light load).
    res = plan_trip(request(load=10_000), fake_routes((-99.5, 60), (-100.0, 120)), fake_weather(-99.8))
    assert res["recommended_route_id"] == "r2"
    assert "Severe" in res["recommendation_reason"]
    storm = next(r for r in res["routes"] if r["id"] == "r1")
    assert storm["summary"]["miles_by_level"]["severe"] > 0
    assert storm["summary"]["max_risk"] == "severe"


def test_heavy_load_turns_same_wind_into_no_travel():
    res = plan_trip(request(load=35_000), fake_routes((-99.5, 60), (-100.0, 120)), fake_weather(-99.8))
    storm = next(r for r in res["routes"] if r["id"] == "r1")
    assert storm["summary"]["drivable"] is False
    assert storm["rank"] == 2
    cp = storm["checkpoints"][0]
    assert cp["risk"] == "no_travel" and "30,000" in cp["reason"]


def test_checkpoint_shape_and_interval():
    res = plan_trip(request(interval=10), fake_routes((-100.0, 90)), fake_weather())
    cps = res["routes"][0]["checkpoints"]
    assert [c["mile"] for c in cps] == [0, 10, 20, 30, 40, 50, 60, 69]
    assert cps[0]["eta"] < cps[-1]["eta"]
    assert cps[-1]["is_destination"] and cps[-1]["segment_miles"] == 0
    assert set(cps[0]["weather"]) == {"wind_mph", "rain_in_hr", "snow_in_hr"}


def test_missing_forecast_marks_no_data_and_is_excluded_from_risk():
    def empty_weather(points, start, end):
        return {}
    res = plan_trip(request(), fake_routes((-100.0, 90)), empty_weather)
    r = res["routes"][0]
    assert all(c["risk"] == "no_data" for c in r["checkpoints"])
    assert r["summary"]["no_data_miles"] == pytest.approx(69, abs=0.2)
    assert r["summary"]["avg_risk"] == 0


def test_heatmap_has_49_hours_per_point_and_reflects_storm():
    res = plan_trip(request(), fake_routes((-99.5, 60), (-100.0, 120)), fake_weather(-99.8))
    hm = res["heatmap"]
    assert hm["hours"] == 48 and 0 < len(hm["points"]) <= 400
    assert all(len(p["r"]) == 49 for p in hm["points"])
    assert any(max(p["r"]) >= 3 for p in hm["points"])
    assert any(max(p["r"]) == 0 for p in hm["points"])


# ---- API layer
@pytest.fixture
def client():
    return APIClient()


def payload(**over):
    body = {
        "origin": {"lat": 41.88, "lon": -87.63, "label": "Chicago, IL"},
        "destination": {"lat": 39.74, "lon": -104.99, "label": "Denver, CO"},
        "departure_at": (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat(),
        "load_lbs": 35000,
        "interval_miles": 25,
    }
    body.update(over)
    return body


@pytest.mark.parametrize("over,field", [
    ({"load_lbs": 90_000}, "load_lbs"),
    ({"load_lbs": 0}, "load_lbs"),
    ({"interval_miles": 30}, "interval_miles"),
    ({"departure_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()}, "departure_at"),
    ({"departure_at": (datetime.now(timezone.utc) + timedelta(days=9)).isoformat()}, "departure_at"),
    ({"origin": {"lat": 48.85, "lon": 2.35}}, "origin"),
    ({"destination": {"lat": 41.88, "lon": -87.63}}, "destination"),
])
@pytest.mark.django_db
def test_plan_validation_errors(client, over, field):
    resp = client.post("/api/plan", payload(**over), format="json")
    assert resp.status_code == 400 and field in resp.json()


def test_plan_endpoint_happy_path(client, monkeypatch):
    monkeypatch.setattr(tomtom, "calculate_routes", fake_routes((-100.0, 90), (-101.0, 100)))
    from routing.services import weather
    monkeypatch.setattr(weather, "fetch_series", fake_weather())
    resp = client.post("/api/plan", payload(), format="json")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert len(body["routes"]) == 2 and body["recommended_route_id"] in {"r1", "r2"}


def test_upstream_failure_returns_readable_error(client, monkeypatch):
    def boom(*a, **k):
        raise tomtom.TomTomError("The routing service is unavailable.", 502)
    monkeypatch.setattr(tomtom, "calculate_routes", boom)
    resp = client.post("/api/plan", payload(), format="json")
    assert resp.status_code == 502 and "routing" in resp.json()["detail"]


def test_missing_api_key_gives_503(client, settings):
    settings.TOMTOM_API_KEY = ""
    resp = client.get("/api/geocode?q=chicago")
    assert resp.status_code == 503


def test_parse_tomtom_response_with_progress():
    data = {"routes": [{
        "summary": {"lengthInMeters": 1000, "travelTimeInSeconds": 100},
        "legs": [{"points": [{"latitude": 1, "longitude": 2}, {"latitude": 1.1, "longitude": 2.1}]}],
        "progress": [{"pointIndex": 0, "travelTimeInSeconds": 0}, {"pointIndex": 1, "travelTimeInSeconds": 100}],
    }]}
    (route,) = tomtom.parse_routes(data)
    assert route.points == [(1, 2), (1.1, 2.1)] and route.progress[1]["travelTimeInSeconds"] == 100
    with pytest.raises(tomtom.TomTomError):
        tomtom.parse_routes({"routes": []})
