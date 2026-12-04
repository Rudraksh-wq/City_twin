"""Ask Gemini once for new Kannada and mixed Kannada-English flood reports to test against.

The places are drawn by seeded random sampling from the gazetteer, so they are not hand-picked.
The model sees only their English names. The result is Simulated, machine-generated text: read it
before committing it.

    uv run python scripts/make_report_fixtures.py
"""

import json
import random
import sys
from datetime import date

import httpx

from citycare.config import ROOT, get_settings
from citycare.data.paths import in_study_area
from citycare.llm.provider import GeminiProvider
from citycare.reports.gazetteer import Gazetteer, Place, build_gazetteer
from citycare.sim.engine import Engine
from citycare.sim.scenario import replay
from citycare.twin.world import load_world

OUTPUT = ROOT / "data" / "sim" / "citizen_reports_generated.json"
GENERATOR = "gemini-3.6-flash"  # not the model that reads the reports
SEED = 26
PER_KIND = 6
MAJOR = ("primary", "secondary", "tertiary", "trunk")
STYLES = (
    "plain Kannada",
    "Kannada mixed with English words",
    "Kannada with the English place name written in Kannada script",
    "very short, under eight words",
    "long, three sentences with extra detail",
    "casual Kannada with a spelling variant or typo in the place name",
)
SYSTEM = (
    "You write test messages that citizens of Bengaluru might send during a flood. For each "
    "numbered place write exactly one message in the requested style, in Kannada or mixed "
    "Kannada and English. Name that place and no other place. Vary the phrasing and the problem "
    "(standing water, road blocked, vehicle stuck). Also give a faithful English translation."
)
SCHEMA = {
    "type": "object",
    "properties": {
        "reports": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "number": {"type": "integer"},
                    "text": {"type": "string"},
                    "english": {"type": "string"},
                },
                "required": ["number", "text", "english"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["reports"],
    "additionalProperties": False,
}


def pool(gazetteer: Gazetteer, kind: str, network) -> list[Place]:
    found = []
    for place in gazetteer.places:
        if place.kind != kind or not in_study_area(place.lon, place.lat):
            continue
        if not place.name.isascii() or "(" in place.name or len(place.name) < 6:
            continue
        if kind == "road":
            major = any(network.highway[e].removesuffix("_link") in MAJOR for e in place.edges)
            if not major:
                continue
        found.append(place)
    return sorted(found, key=lambda p: p.name)


def main() -> None:
    settings = get_settings()
    if not settings.gemini_api_key:
        sys.exit("GEMINI_API_KEY is not set in .env")
    world = load_world()
    engine = Engine(world, replay("sept_2022"))
    gazetteer = build_gazetteer(world, engine.flood_points, engine.blocked)
    picker = random.Random(SEED)
    targets = [
        place
        for kind in ("road", "junction", "flood_point")
        for place in picker.sample(pool(gazetteer, kind, world.network), PER_KIND)
    ]
    wanted = "\n".join(
        f"{n}. {place.name} (style: {STYLES[n % len(STYLES)]})"
        for n, place in enumerate(targets, start=1)
    )
    provider = GeminiProvider(
        settings.gemini_api_key.get_secret_value(), GENERATOR, httpx.Client(timeout=90)
    )
    provider.thinking_level = "low"
    reply = json.loads(provider.complete(SYSTEM, wanted, json_output=True, schema=SCHEMA))
    reports = []
    for item in sorted(reply["reports"], key=lambda r: r["number"]):
        number = item["number"]
        place = targets[number - 1]
        reports.append(
            {
                "id": f"G{number:02d}",
                "label": "Simulated",
                "style": STYLES[number % len(STYLES)],
                "text": item["text"],
                "english": item["english"],
                "expected_place": place.name,
                "expected_kind": place.kind,
                "expected_lon": round(place.lon, 5),
                "expected_lat": round(place.lat, 5),
            }
        )
    document = {
        "note": "Simulated and machine-generated test reports. Not messages anyone sent.",
        "generated_by": GENERATOR,
        "generated_on": date.today().isoformat(),
        "place_sampling_seed": SEED,
        "reports": reports,
    }
    OUTPUT.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in reports:
        print(f"{r['id']} [{r['expected_place']}] {r['text']}\n    {r['english']}")


if __name__ == "__main__":
    main()
