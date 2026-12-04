from datetime import datetime, timedelta

import httpx
import pytest

from citycare.sim.engine import Engine
from citycare.sim.flood import Status
from citycare.twin.world import load_world
from citycare.weather.provider import (
    MockWeatherProvider,
    OpenMeteoProvider,
    WeatherError,
)
from citycare.weather.service import WeatherService

NOW = datetime(2026, 12, 4, 10, 30)


def clock():
    return NOW


@pytest.fixture(scope="module")
def world():
    return load_world()


def service(tmp_path, mm=0.0, now=clock):
    weather = WeatherService(MockWeatherProvider(mm, now), tmp_path / "weather.json", now)
    assert weather.refresh()
    return weather


def closed(engine):
    return {k for k, s in engine.status.items() if s is Status.CLOSED}


def live(world, weather):
    engine = Engine(world, weather.scenario())
    engine.step(0.1)
    return engine


def _reply(point_count):
    times = [(NOW + timedelta(hours=i - 24)).isoformat(timespec="minutes") for i in range(72)]
    current = {"temperature_2m": 24.8, "precipitation": 1.5, "relative_humidity_2m": 60,
               "wind_speed_10m": 12.0, "weather_code": 61}  # fmt: skip
    hourly = {"time": times, "precipitation": [None] + [0.5] * 71}
    return [{"current": current, "hourly": hourly}] * point_count


def test_open_meteo_reply_is_parsed(tmp_path):
    seen = {}

    def handler(request):
        seen.update(dict(request.url.params))
        return httpx.Response(200, json=_reply(5))

    data = OpenMeteoProvider(httpx.Client(transport=httpx.MockTransport(handler))).fetch()

    assert seen["timezone"] == "Asia/Kolkata" and seen["past_hours"] == "24"
    assert [p.key for p in data.points][0] == "silk_board"
    assert data.points[0].precipitation_mm[:2] == [0.0, 0.5]


def test_failed_fetch_keeps_the_cache_and_marks_it_stale(tmp_path):
    first = service(tmp_path, mm=1.0)
    broken = OpenMeteoProvider(httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(500))))  # fmt: skip
    with pytest.raises(WeatherError):
        broken.fetch()

    second = WeatherService(broken, first.cache, clock)
    assert second.refresh() is False

    view = second.view("live", None)
    assert view.available and view.stale and view.updated == "2026-12-04T10:30"


def test_old_cache_is_stale_even_without_a_failure(tmp_path):
    service(tmp_path)
    later = WeatherService(MockWeatherProvider(), tmp_path / "weather.json",
                           lambda: NOW + timedelta(hours=1))  # fmt: skip

    assert later.stale


def test_dry_weather_closes_nothing(world, tmp_path):
    engine = live(world, service(tmp_path))

    assert closed(engine) == set()
    assert engine.clock == "2026-12-04T10:30"
    assert not engine.finished


def test_heavy_live_rain_closes_flood_points(world, tmp_path):
    weather = service(tmp_path, mm=11.0)
    engine = live(world, weather)
    expected = {k for k, p in engine.flood_points.items()
                if p["threshold_mm"] <= 11.0 * engine.flood_config["window_hours"]}  # fmt: skip

    assert expected and closed(engine) == expected
    view = weather.view("live", None)
    assert view.label == "Real (live weather)"
    assert (view.last_24h_mm, view.next_6h_mm) == (264.0, 66.0)


def test_what_if_is_labelled_and_resets(world, tmp_path):
    weather = service(tmp_path)
    engine = live(world, weather)
    stations = engine.scenario.points
    window = engine.flood_config["window_hours"]

    engine.set_what_if(0.0, weather.storm_extra(stations, window), "storm")

    assert len(closed(engine)) > 30  # most points, as in the replay
    assert any(e["message"] == "Simulated what-if: storm" for e in engine.events)
    assert weather.view("live", "storm").label == "Simulated (what-if)"
    engine.set_what_if(0.0)
    assert closed(engine) == set()


def test_new_observations_reach_a_running_twin(world, tmp_path):
    weather = service(tmp_path)
    engine = live(world, weather)
    weather.provider = MockWeatherProvider(20.0, clock)
    weather.refresh()

    engine.update_rain(weather.scenario(engine.time_s))

    assert closed(engine)
