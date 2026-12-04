import json

import pytest

from citycare.llm.provider import MockProvider
from citycare.reports.desk import SOURCE, ReportDesk, ReportError
from citycare.reports.extract import extract, samples
from citycare.reports.gazetteer import build_gazetteer
from citycare.sim.engine import Engine
from citycare.sim.scenario import replay
from citycare.twin.world import load_world

ISSUES = {"S1": "vehicle_stuck", "S2": "vehicle_stuck", "S3": "road_blocked",
          "S4": "road_blocked", "S5": "waterlogging", "S6": "waterlogging"}  # fmt: skip


@pytest.fixture(scope="module")
def world():
    return load_world()


@pytest.fixture(scope="module")
def gazetteer(world):
    engine = Engine(world, replay("sept_2022"))
    return build_gazetteer(world, engine.flood_points, engine.blocked)


@pytest.fixture
def setup(world, gazetteer):
    return Engine(world, replay("sept_2022")), ReportDesk(gazetteer, MockProvider())


def _file(setup, text):
    engine, desk = setup
    return desk.file(engine, desk.read(text))


@pytest.mark.parametrize("sample", samples(), ids=lambda s: s["id"])
def test_every_sample_parses_and_is_placed(setup, sample):
    view = _file(setup, sample["text"])

    assert view.language == sample["language"]
    assert view.issue == ISSUES[sample["id"]]
    assert view.english == sample["english"]
    assert view.label == "Simulated sample"
    assert view.candidates[0].place == sample["expected_place"]
    assert view.candidates[0].edges and len(view.candidates) <= 3


def test_mock_extraction_is_deterministic(gazetteer):
    text = samples()[1]["text"]

    assert extract(text, gazetteer, MockProvider()) == extract(text, gazetteer, MockProvider())


def test_spelling_variants_still_match(setup):
    view = _file(setup, "flooding at silkboard junction")

    assert view.candidates[0].place == "Silk Board junction"


def test_unknown_place_gets_no_candidate_until_a_road_is_clicked(setup, world):
    engine, desk = setup
    view = _file(setup, "water everywhere near my house")
    lon, lat = world.network.coords[100][0]

    assert view.candidates == []
    located = desk.locate(engine, view.id, float(lon), float(lat))
    assert located.candidates[0].kind == "manual" and located.candidates[0].confidence is None


def test_unverified_report_changes_nothing(world, gazetteer):
    plain, reported = (Engine(world, replay("sept_2022")) for _ in range(2))
    desk = ReportDesk(gazetteer, MockProvider())
    desk.file(reported, desk.read(samples()[0]["text"]))

    for _ in range(150):
        plain.step(3.0)
        reported.step(3.0)

    assert reported.factors == plain.factors
    assert reported.diff()["ambulances"] == plain.diff()["ambulances"]


def test_rejected_report_cannot_be_verified(setup):
    engine, desk = setup
    view = _file(setup, samples()[0]["text"])
    desk.reject(engine, view.id)

    with pytest.raises(ReportError):
        desk.verify(engine, view.id, "C1", "close")
    assert engine.reported == {}


def test_verifying_closes_the_road_and_reroutes_an_ambulance(setup, world):
    engine, desk = setup
    ambulance = None
    while ambulance is None:
        engine.step(3.0)
        ambulance = next(
            (a for a in engine.ambulances.values()
             if a.status == "to_incident" and len(a.path) - a.leg > 10), None,
        )  # fmt: skip
    ahead = ambulance.path[ambulance.leg + 5]
    lon, lat = world.network.coords[ahead][len(world.network.coords[ahead]) // 2]
    view = _file(setup, "road blocked by water")
    desk.locate(engine, view.id, float(lon), float(lat))
    before = list(ambulance.path)
    engine.diff()

    verified = desk.verify(engine, view.id, "manual", "close")
    changed = engine.diff()

    closed = verified.candidates[0].edges
    assert all(engine.factors[e] == 0 for e in closed)
    assert all(engine.reported[e] == SOURCE for e in closed)
    assert ambulance.path != before and ambulance.id in changed["routes"]
    assert any(SOURCE in e["message"] for e in changed["events"])
    json.dumps(changed)
