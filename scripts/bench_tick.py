"""Tick timing with the real servers and a headed browser rendering on the same machine.

Starts the API and the web server, keeps the scripted demo playing in a visible browser window,
and reports tick compute time and the gap between ticks separately. Plug a laptop in first.

    uv run python scripts/bench_tick.py --minutes 5 --json out.json
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
from run_demo import API, START_TIMEOUT_S, WEB, reachable, stop

from citycare.config import ROOT

BASE = "http://127.0.0.1:8000"
BUDGET_MS = 15.0
PERIOD_MS = 100.0


def get(path: str) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=10) as response:
        return json.load(response)


def start_demo() -> None:
    request = urllib.request.Request(
        BASE + "/api/sim/run",
        data=b'{"scenario":"sept_2022","scripted":true}',
        headers={"Content-Type": "application/json"},
    )
    urllib.request.urlopen(request, timeout=60).close()


def spread(values: list[float]) -> dict:
    return {
        "p50": round(float(np.percentile(values, 50)), 2),
        "p95": round(float(np.percentile(values, 95)), 2),
        "p99": round(float(np.percentile(values, 99)), 2),
        "max": round(float(max(values)), 2),
    }


def summarise(rows: list[dict]) -> dict:
    compute = [r["compute_ms"] for r in rows]
    gaps = [r["gap_ms"] for r in rows if r["gap_ms"] is not None]
    slow = [r for r in rows if r["compute_ms"] > BUDGET_MS]
    return {
        "ticks": len(rows),
        "compute_ms": spread(compute),
        "step_ms": spread([r["step_ms"] for r in rows]),
        "cpu_ms": spread([r["cpu_ms"] for r in rows]),
        "gap_ms": spread(gaps),
        "mean_gap_ms": round(float(np.mean(gaps)), 2),
        "late_ticks_over_150ms": sum(g > PERIOD_MS * 1.5 for g in gaps),
        "planning_ticks": sum(r["planning"] for r in rows),
        "over_15ms": len(slow),
        "over_15ms_while_planning": sum(r["planning"] for r in slow),
        "over_15ms_with_gc_over_5ms": sum(r["gc_ms"] > 5 for r in slow),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=float, default=5)
    parser.add_argument("--driver", help="also open the Driver view of this ambulance")
    parser.add_argument("--no-browser", action="store_true", help="servers only, for comparison")
    parser.add_argument("--json", type=Path, help="write the summary and raw rows here")
    options = parser.parse_args()
    seconds = options.minutes * 60

    if reachable(API) or reachable(WEB):
        raise SystemExit("Port 8000 or 5173 is already in use. Stop the running app first.")
    npm, node = shutil.which("npm"), shutil.which("node")
    api = [sys.executable, "-m", "uvicorn", "citycare.api.app:app", "--port", "8000",
           "--log-level", "warning"]  # fmt: skip
    servers = [
        subprocess.Popen(
            command,
            cwd=ROOT,
            env={**os.environ, "LLM_PROVIDER": "mock"},
            stdout=subprocess.DEVNULL,
            start_new_session=os.name != "nt",
        )
        for command in (api, [npm, "run", "dev:web"])
    ]
    browser = page = None
    try:
        deadline = time.monotonic() + START_TIMEOUT_S
        while not (reachable(API) and reachable(WEB)):
            if time.monotonic() > deadline:
                raise SystemExit("The servers did not start.")
            time.sleep(0.5)
        if options.no_browser:
            start_demo()
        else:
            browser = subprocess.Popen(
                [
                    node,
                    "bench/browser.mjs",
                    str(seconds),
                    *([options.driver] if options.driver else []),
                ],
                cwd=ROOT / "frontend",
                stdout=subprocess.PIPE,
                text=True,
            )
        rows: list[dict] = []
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            time.sleep(20)
            rows += get(f"/api/perf/ticks?after={rows[-1]['n'] if rows else 0}")["ticks"]
            if options.no_browser and get("/api/state")["status"]["finished"]:
                start_demo()
        rows += get(f"/api/perf/ticks?after={rows[-1]['n'] if rows else 0}")["ticks"]
        if browser:
            output, _ = browser.communicate(timeout=90)
            page = json.loads(output.strip().splitlines()[-1])
    finally:
        if browser and browser.poll() is None:
            browser.kill()
        for server in servers:
            if server.poll() is None:
                stop(server)

    summary = {"minutes": options.minutes, "server": summarise(rows), "browser": page}
    print(json.dumps(summary, indent=2))
    p99 = summary["server"]["compute_ms"]["p99"]
    print(f"p99 tick compute {p99} ms: {'within' if p99 < BUDGET_MS else 'OVER'} the 15 ms budget")
    if options.json:
        options.json.write_text(json.dumps({**summary, "rows": rows}), encoding="utf-8")


if __name__ == "__main__":
    main()
