"""The machine-generated reports, scored with no model and with Gemini's recorded replies.

The expected counts are what was measured, so a change in matching shows up here.
"""

import asyncio
import json
import time

import pytest

from citycare.agents.runner import AgentRunner
from citycare.api.service import SimulationService
from citycare.llm.provider import MockProvider
from citycare.reports.evaluation import RECORDED, evaluate, fixtures, make_desk
from citycare.reports.extract import UNTRANSLATED


class Replay:
    name = "gemini"

    def __init__(self) -> None:
        replies = json.loads(RECORDED.read_text(encoding="utf-8"))["replies"]
        self.replies = {text: list(found) for text, found in replies.items()}

    def complete(self, system, user, json_output=False, schema=None) -> str:
        return self.replies[user][0]


class Fixed:
    name = "gemini"

    def __init__(self, delay: float = 0.0, **fields) -> None:
        self.delay = delay
        self.reply = {"language": "kn", "english": "e", "places": [], "issue": "other",
                      "severity_words": [], **fields}  # fmt: skip

    def complete(self, system, user, json_output=False, schema=None) -> str:
        time.sleep(self.delay)
        return json.dumps(self.reply)


def test_the_reports_are_labelled_and_new():
    reports = fixtures()

    assert len(reports) >= 15
    assert all(r["label"] == "Simulated" and r["expected_place"] for r in reports)


@pytest.mark.parametrize(("provider", "hits"), [(MockProvider(), 10), (Replay(), 13)],
                         ids=["no key", "gemini replay"])  # fmt: skip
def test_top_three_matches_what_was_measured(provider, hits):
    rows = evaluate(*make_desk(provider))

    assert sum(r["hit"] for r in rows) == hits


def test_without_a_model_nothing_but_samples_is_translated():
    rows = evaluate(*make_desk(MockProvider()))

    assert {r["translation"] for r in rows} == {"unavailable", "original"}
    assert all(r["english"] == UNTRANSLATED for r in rows if r["translation"] == "unavailable")


def test_romanised_kannada_is_translated_by_the_model():
    rows = {r["id"]: r for r in evaluate(*make_desk(Replay()))}

    assert (rows["G01"]["language"], rows["G01"]["translation"]) == ("kn", "gemini")


def test_a_model_cannot_put_its_place_ahead_of_the_one_in_the_text():
    engine, desk = make_desk(Fixed(places=["Silk Board junction"]))

    view = desk.file(engine, desk.read("ಅಗರ ಕೆರೆ ಹತ್ತಿರ ನೀರು ತುಂಬಿದೆ"))

    assert view.candidates[0].place == "Agara Lake"
    assert "Silk Board junction" in [c.place for c in view.candidates[1:]]
    assert view.status == "pending" and not engine.reported


def test_ticks_carry_on_while_a_slow_model_reads_a_report(tmp_path):
    service = SimulationService(AgentRunner(MockProvider(), background=False))

    async def run() -> int:
        service.build()
        service.desk.provider = Fixed(delay=1.0)
        service.running = True
        reading = asyncio.create_task(service.submit_report("ನೀರು ತುಂಬಿದೆ"))
        ticks = 0
        while not reading.done():
            service.advance()
            ticks += 1
            await asyncio.sleep(0.05)
        assert (await reading).translation == "gemini"
        return ticks

    assert asyncio.run(run()) >= 10
