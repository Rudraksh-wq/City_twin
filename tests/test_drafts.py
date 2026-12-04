import socket

import pytest

from citycare.drafts.build import build_drafts, signature
from citycare.drafts.models import BANNER
from citycare.sim.engine import Engine
from citycare.sim.scenario import replay
from citycare.twin.world import load_world


@pytest.fixture(scope="module")
def world():
    return load_world()


@pytest.fixture
def engine(world):
    engine = Engine(world, replay("sept_2022"))
    engine.config = {**engine.config, "calls_per_100k_per_hour": 0}
    engine.add_call(kind="cardiac")
    engine.step(3.0)
    return engine


def _busy(engine):
    return next(a for a in engine.ambulances.values() if a.call)


def test_no_drafts_before_approval(engine):
    assert build_drafts(engine).prealerts == [] and signature(engine) == ()


def test_fields_match_the_twin(engine):
    engine.apply_plan(engine.propose_plan())
    ambulance = _busy(engine)

    drafts = build_drafts(engine)
    (alert,), (request,) = drafts.prealerts, drafts.police

    assert alert.ambulance_id == request.ambulance_id == ambulance.id
    assert alert.hospital == engine.hospitals[alert.hospital_id].name
    assert alert.provisional and alert.capability.startswith("Cardiac")
    assert alert.eta_minutes >= engine.config["on_scene_seconds"] / 60
    assert request.route and request.route[0] in set(map(str, engine.world.network.name))
    assert drafts.banner == BANNER and BANNER in alert.text and BANNER in request.text
    assert "simulated" in alert.text


def test_final_destination_and_arrival_follow_the_ambulance(engine):
    engine.apply_plan(engine.propose_plan())
    ambulance = _busy(engine)
    while ambulance.status != "to_hospital":
        engine.step(3.0)

    (alert,) = build_drafts(engine).prealerts

    assert not alert.provisional and alert.hospital_id == ambulance.destination_id


def test_old_capacity_figure_raises_a_warning(engine):
    engine.apply_plan(engine.propose_plan())
    (alert,) = build_drafts(engine).prealerts
    hospital = engine.hospitals[alert.hospital_id]
    hospital.capacity_updated_s = engine.time_s - engine.config["capacity_stale_seconds"] - 60

    (stale,) = build_drafts(engine).prealerts

    assert stale.stale and "WARNING" in stale.text
    hospital.capacity_updated_s = engine.time_s
    assert not build_drafts(engine).prealerts[0].stale


def test_building_drafts_uses_no_network(engine, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("drafts must not open a connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    engine.apply_plan(engine.propose_plan())

    assert build_drafts(engine).police
