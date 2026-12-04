import json
import time

import numpy as np
import pytest

from citycare.sim.engine import Engine
from citycare.sim.flood import Status
from citycare.sim.scenario import replay
from citycare.twin.world import load_world

STEP = 3.0  # simulated seconds per tick at 30x


@pytest.fixture(scope="module")
def world():
    return load_world()


def _engine(world, **kwargs):
    return Engine(world, replay("sept_2022"), **kwargs)


def _run(engine, ticks):
    return [engine.step(STEP) for _ in range(ticks)]


@pytest.fixture(scope="module")
def full_run(world):
    """The whole replay, approving a plan shortly after the first road closes."""
    engine = _engine(world)
    durations, sizes, closed_at = [], [], None
    while not engine.finished:
        started = time.perf_counter()
        message = engine.step(STEP)
        durations.append(time.perf_counter() - started)
        sizes.append(len(json.dumps(message, separators=(",", ":"))))
        if closed_at is None and any(s is Status.CLOSED for s in engine.status.values()):
            closed_at = engine.ticks
        if closed_at and engine.ticks == closed_at + 60:
            engine.apply_plan(engine.propose_plan())
    return engine, durations, sizes


def test_replay_meets_tick_and_message_targets(full_run):
    _, durations, sizes = full_run

    assert np.mean(durations) < 0.015
    assert max(sizes) < 20 * 1024


def test_replay_closes_roads_and_cuts_access(full_run):
    engine, _, _ = full_run
    kinds = {e["kind"] for e in engine.events}

    assert {"flood_closed", "access", "call", "dispatch", "admission", "hidden_surge"} <= kinds
    assert engine.impact()["residents_losing_access"] > 0


def test_plan_comparison_sees_the_same_calls(full_run):
    engine, _, _ = full_run

    assert [(c.id, c.node, c.kind) for c in engine.calls] == [
        (c.id, c.node, c.kind) for c in engine.baseline.calls
    ]


def test_same_seed_gives_same_run(world):
    first, second = _engine(world), _engine(world)

    assert json.dumps(_run(first, 250)) == json.dumps(_run(second, 250))


def test_nothing_is_saved_without_a_plan(world):
    engine = _engine(world)
    _run(engine, 50)

    impact = engine.impact()
    assert impact["ambulance_minutes_saved"] == 0
    assert impact["hospitals_kept_below_capacity"] == 0


def test_dispatched_ambulance_moves_along_roads_and_admits(world):
    engine = _engine(world)
    engine.config = {**engine.config, "calls_per_100k_per_hour": 0}
    call = engine.add_call(kind="general")
    engine.step(STEP)
    ambulance = engine.ambulances[call.ambulance_id]
    seen = {engine.position(ambulance)[:2]}

    while engine.completed == 0 and engine.time_s < 3600:
        engine.step(STEP)
        seen.add(engine.position(ambulance)[:2])

    assert engine.completed == 1
    assert len(seen) > 10
    assert any(e["kind"] == "admission" for e in engine.events)


def _driving(engine):
    while True:
        engine.step(STEP)
        for ambulance in engine.ambulances.values():
            if ambulance.status == "to_incident" and len(ambulance.path) - ambulance.leg > 8:
                return ambulance


def test_closing_a_road_ahead_reroutes_the_ambulance(world):
    engine = _engine(world)
    ambulance = _driving(engine)
    network = world.network
    ahead = ambulance.path[ambulance.leg + 3]
    pair = {int(network.edge_u[ahead]), int(network.edge_v[ahead])}
    both = [
        e for e in range(network.edge_count)
        if {int(network.edge_u[e]), int(network.edge_v[e])} == pair
    ]  # fmt: skip

    engine.close_road(both, "citizen report, verified by coordinator", "Test road")

    assert not set(ambulance.path[ambulance.leg + 1 :]) & set(both)
    assert ambulance.id in engine.diff()["routes"]


def test_what_if_rain_closes_points_and_clears(world):
    engine = _engine(world)
    engine.set_what_if(40.0)
    wet = sum(s is Status.CLOSED for s in engine.status.values())
    engine.set_what_if(0.0)

    assert wet > 40
    assert sum(s is Status.CLOSED for s in engine.status.values()) == 0
    assert any("Simulated what-if" in e["message"] for e in engine.events)


def test_snapshot_is_serialisable(world):
    engine = _engine(world)
    _run(engine, 5)

    snapshot = json.loads(json.dumps(engine.snapshot()))

    assert len(snapshot["ambulances"]) == 6
    assert len(snapshot["flood"]) == 53
