import pytest

from citycare.agents.graph import build_graph, numbers_in, watch, write_note
from citycare.agents.runner import AgentRunner
from citycare.llm.provider import MockProvider
from citycare.sim.engine import Engine
from citycare.sim.scenario import replay
from citycare.twin.world import load_world


class Scripted:
    name = "openai"

    def __init__(self, reply):
        self.reply = reply

    def complete(self, system, user, json_output=False):
        return self.reply


def _first_recommendation(world):
    engine = Engine(world, replay("sept_2022"))
    runner = AgentRunner(MockProvider(), background=False)
    while not engine.finished:
        diff = engine.step(3.0)
        runner.observe(engine, diff["events"])
        if recommendation := runner.poll():
            return engine, runner, recommendation
    raise AssertionError("no recommendation during the replay")


@pytest.fixture(scope="module")
def run():
    return _first_recommendation(load_world())


def test_watcher_picks_the_most_urgent_event():
    assert watch([{"kind": "access"}, {"kind": "hidden_surge"}]) == "hidden_surge"
    assert watch([{"kind": "call"}, {"kind": "admission"}]) is None


def test_lost_access_produces_a_ranked_recommendation(run):
    _, runner, recommendation = run

    assert recommendation.trigger == "access"
    assert [i.rank for i in recommendation.interventions] == list(
        range(1, len(recommendation.interventions) + 1)
    )
    assert recommendation.note_source == "template"
    assert recommendation.advisories and recommendation.plan.id in runner.plans


def test_mock_runs_are_identical(run):
    _, _, first = run
    _, _, second = _first_recommendation(load_world())

    assert first == second


def test_the_stored_plan_can_be_approved(run):
    engine, runner, recommendation = run

    engine.apply_plan(runner.plans[recommendation.plan.id])

    assert engine.baseline is not None


def test_note_with_invented_figures_is_dropped():
    template = "18:00. 35 flood points closed."

    assert write_note(template, [], Scripted("About 99 points are shut."))[1] == "template"
    note, source = write_note(template, [], Scripted("35 points shut since 18:00."))
    assert (source, numbers_in(note)) == ("openai", {"35", "18", "00"})


def test_nothing_meaningful_skips_the_planner():
    result = build_graph(MockProvider()).invoke({"events": [{"kind": "call"}]})

    assert "recommendation" not in result
