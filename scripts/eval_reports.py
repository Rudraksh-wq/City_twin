"""How often is the named road or landmark among the top 3 candidates?

Runs the machine-generated reports through the report desk twice: with no model, and with real
Gemini. `--record` saves Gemini's replies so tests can replay them without a key.

    uv run python scripts/eval_reports.py [--record]
"""

import argparse
import json
import time
from datetime import date

from citycare.config import ROOT, get_settings
from citycare.llm.provider import GeminiProvider, MockProvider
from citycare.reports.evaluation import FIXTURES, RECORDED, evaluate, make_desk


class Recorder:
    """Gemini, keeping every reply and how long it took."""

    def __init__(self, provider: GeminiProvider) -> None:
        self.provider, self.name = provider, provider.name
        self.replies: dict[str, list[str]] = {}
        self.seconds: list[float] = []

    def complete(self, system, user, json_output=False, schema=None) -> str:
        started = time.perf_counter()
        reply = self.provider.complete(system, user, json_output=json_output, schema=schema)
        self.seconds.append(time.perf_counter() - started)
        self.replies.setdefault(user, []).append(reply)
        time.sleep(4)  # stay under a free tier's requests per minute
        return reply


def show(title: str, rows: list[dict]) -> None:
    print(f"\n{title}")
    for r in rows:
        mark = "hit " if r["hit"] else "MISS"
        print(f" {r['id']} {mark} [{r['expected']}] {r['translation']:11} got {r['candidates']}")
    for key in ("hit", "named"):
        print(f" top 3 ({key}): {sum(r[key] for r in rows)} of {len(rows)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    options = parser.parse_args()
    engine, desk = make_desk(MockProvider())
    show("No model (what happens without a key)", evaluate(engine, desk))

    settings = get_settings()
    if not settings.gemini_api_key:
        print("\nGEMINI_API_KEY is not set: the Gemini run was skipped.")
        return
    gemini = GeminiProvider(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
    recorder = Recorder(gemini)
    engine, desk = make_desk(recorder)
    rows = evaluate(engine, desk)
    show(f"Real Gemini ({settings.gemini_model})", rows)
    slowest = max(recorder.seconds, default=0)
    mean = sum(recorder.seconds) / max(len(recorder.seconds), 1)
    print(f" {len(recorder.seconds)} replies, mean {mean:.2f} s, slowest {slowest:.2f} s")
    if options.record:
        document = {
            "note": f"Recorded replies of {settings.gemini_model} to {FIXTURES.name}.",
            "recorded_on": date.today().isoformat(),
            "replies": recorder.replies,
        }
        text = json.dumps(document, ensure_ascii=False, indent=1) + "\n"
        RECORDED.write_text(text, encoding="utf-8")
        print(f" saved {RECORDED.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
