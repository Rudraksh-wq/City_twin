"""Scores the report desk against the machine-generated reports in data/sim."""

import json

from citycare.config import ROOT
from citycare.llm.provider import Provider
from citycare.reports.desk import ReportDesk, metres
from citycare.reports.gazetteer import build_gazetteer, key
from citycare.sim.engine import Engine
from citycare.sim.scenario import replay
from citycare.twin.world import load_world

FIXTURES = ROOT / "data" / "sim" / "citizen_reports_generated.json"
RECORDED = ROOT / "data" / "sim" / "citizen_reports_gemini_recorded.json"
NEAR_M = 250


def fixtures() -> list[dict]:
    return json.loads(FIXTURES.read_text(encoding="utf-8"))["reports"]


def make_desk(provider: Provider) -> tuple[Engine, ReportDesk]:
    world = load_world()
    engine = Engine(world, replay("sept_2022"))
    gazetteer = build_gazetteer(world, engine.flood_points, engine.blocked)
    return engine, ReportDesk(gazetteer, provider)


def evaluate(engine: Engine, desk: ReportDesk) -> list[dict]:
    """`named` means a candidate carries the expected name. `hit` also accepts, for a junction
    or flood point, a candidate within 250 m of it. A long road has no single point, so only its
    name counts."""
    rows = []
    for report in fixtures():
        view = desk.file(engine, desk.read(report["text"]))
        wanted = key(report["expected_place"])
        named = any(wanted in (key(c.place), key(c.road)) for c in view.candidates)
        near = report["expected_kind"] != "road" and any(
            metres(c.lon, c.lat, report["expected_lon"], report["expected_lat"]) <= NEAR_M
            for c in view.candidates
        )
        rows.append(
            {
                "id": report["id"],
                "expected": report["expected_place"],
                "named": named,
                "hit": named or near,
                "language": view.language,
                "translation": view.translation,
                "english": view.english,
                "candidates": [c.place for c in view.candidates],
            }
        )
    return rows
