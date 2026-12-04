"""Plays the coordinator during the scripted demo, so a run needs no clicks.

Each action waits for something to happen in the twin and then a short pause in simulated time.
Pauses start from twin events, not from when a recommendation arrives from its worker thread, so
the same seed gives the same demonstration. The script only does what a coordinator can do in
the dashboard: approve the open recommendation, file a sample report and verify it.
"""

from typing import Protocol

from citycare.llm.provider import MockProvider
from citycare.reports.extract import extract, samples
from citycare.sim.flood import Status

REPORT_SAMPLE = "S2"  # Kannada, Bellandur
REPORT_POINT = "vulnerable-44"  # the BBMP Bellandur flood point
# Pauses in simulated seconds; 30 of them pass per real second at the demo speed.
READ_PLAN_S = 90
BEFORE_REPORT_S = 120
READ_REPORT_S = 150


class Coordinator(Protocol):
    engine: object
    desk: object
    recommendation: object

    def approve(self, recommendation_id: str) -> dict: ...
    def publish_report(self, view): ...
    def verify_report(self, report_id: str, candidate_id: str, effect: str): ...


class Director:
    def __init__(self) -> None:
        self.stage = "first_plan"
        self.since: float | None = None  # when the current stage's condition first held
        self.report_id: str | None = None

    def _due(self, ready: bool, now: float, pause: float) -> bool:
        if not ready:
            self.since = None
            return False
        if self.since is None:
            self.since = now
        return now - self.since >= pause

    def _next(self, stage: str) -> None:
        self.stage, self.since = stage, None

    def step(self, service: Coordinator) -> None:
        engine = service.engine
        now = engine.time_s
        if self.stage == "first_plan":
            lost = any(e["kind"] == "access" for e in engine.events)
            if self._due(lost, now, READ_PLAN_S) and service.recommendation is not None:
                service.approve(service.recommendation.id)
                self._next("report")
        elif self.stage == "report":
            wet = engine.status[REPORT_POINT] >= Status.WATCH
            if self._due(wet, now, BEFORE_REPORT_S):
                text = next(s["text"] for s in samples() if s["id"] == REPORT_SAMPLE)
                found = extract(text, service.desk.gazetteer, MockProvider())
                view = service.desk.file(engine, found)
                self.report_id = view.id
                service.publish_report(view)
                self._next("verify")
        elif self.stage == "verify":
            report = service.desk.reports[self.report_id]
            if report.status != "pending":
                self._next("second_plan")
            elif self._due(True, now, READ_REPORT_S):
                service.verify_report(report.id, report.candidates[0].id, "close")
                self._next("second_plan")
        elif self.stage == "second_plan":
            surge = any(e["kind"] == "hidden_surge" for e in engine.events)
            if self._due(surge, now, READ_PLAN_S) and service.recommendation is not None:
                service.approve(service.recommendation.id)
                self._next("done")
