"""The scripted demo, run headless exactly as the server runs it."""

import asyncio

import pytest

from citycare.agents.runner import AgentRunner
from citycare.api.service import SimulationService
from citycare.llm.provider import MockProvider
from citycare.weather.provider import MockWeatherProvider
from citycare.weather.service import WeatherService


def play(tmp_path, background=False):
    service = SimulationService(
        AgentRunner(MockProvider(), background=background),
        weather=WeatherService(MockWeatherProvider(), tmp_path / "weather.json"),
    )
    service.build()
    asyncio.run(service.reset("sept_2022", run=True, scripted=True))
    stages = {}
    while service.running:
        service.advance()
        stages.setdefault(service.director.stage, service.engine.time_s)
    return service, stages


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    return play(tmp_path_factory.mktemp("demo"))


def test_every_step_happens_in_order(demo):
    service, stages = demo
    kinds = [e["kind"] for e in service.engine.events]
    order = ["flood_closed", "plan_approved", "report", "road_closed", "hidden_surge"]

    assert service.director.stage == "done"
    assert [kinds.index(k) for k in order] == sorted(kinds.index(k) for k in order)
    assert kinds.count("plan_approved") == 2
    assert list(stages) == ["first_plan", "report", "verify", "second_plan", "done"]
    assert stages["done"] < 0.8 * service.engine.scenario.duration_seconds


def test_report_is_the_kannada_sample_and_drafts_exist(demo):
    service, _ = demo
    (report,) = service.desk.reports.values()

    assert report.language == "kn" and report.status == "verified"
    assert service.engine.reported
    assert any(e["kind"] == "plan_approved" for e in service.engine.events)


def test_caption_names_the_source_of_the_rain_total(demo):
    service, _ = demo

    assert service.snapshot()["scenario"]["caption"] == "5 Sept 2022, 131.6 mm (IMD)"


def test_demo_is_repeatable_with_threads(demo, tmp_path):
    first, _ = demo
    second, _ = play(tmp_path, background=True)  # agents on a worker thread, as in the app

    assert first.engine.impact() == second.engine.impact()
