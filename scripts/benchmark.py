"""Run a whole replay headless and report tick time and message size against the targets."""

import json
import sys
import time

import numpy as np

from citycare.sim.engine import Engine
from citycare.sim.scenario import replay
from citycare.twin.world import load_world


def main(key: str = "sept_2022", speed: int = 30) -> None:
    started = time.perf_counter()
    engine = Engine(load_world(), replay(key))
    print(f"startup {time.perf_counter() - started:.1f} s")
    step = speed / engine.config["ticks_per_second"]
    durations, sizes = [], []
    approved, surge_tick = False, None
    while not engine.finished:
        begun = time.perf_counter()
        message = engine.step(step)
        durations.append((time.perf_counter() - begun) * 1000)
        sizes.append(len(json.dumps(message, separators=(",", ":"))) / 1024)
        if surge_tick is None and any(e["kind"] == "hidden_surge" for e in engine.events):
            surge_tick = engine.ticks
        if not approved and surge_tick and engine.ticks >= surge_tick + 150:
            engine.apply_plan(engine.propose_plan())
            approved = True
        if engine.ticks % 90 == 0:
            closed = sum(s.name == "CLOSED" for s in engine.status.values())
            full = max(h.occupancy for h in engine.hospitals.values())
            print(f"{engine.clock} closed {closed:2d} max occupancy {full:.0%} {engine.impact()}")
    for name, values in (("tick ms", durations), ("message KB", sizes)):
        print(f"{name}: mean {np.mean(values):.2f} p95 {np.percentile(values, 95):.2f} "
              f"max {max(values):.2f}")  # fmt: skip
    print("hidden surges:", [e["message"] for e in engine.events if e["kind"] == "hidden_surge"])
    kinds = [e["kind"] for e in engine.events]
    print({k: kinds.count(k) for k in sorted(set(kinds))})


if __name__ == "__main__":
    main(*sys.argv[1:2])
