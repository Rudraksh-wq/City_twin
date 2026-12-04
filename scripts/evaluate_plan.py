"""Plan against no plan over many seeds: minutes saved and hospitals kept at or under the flag."""

import statistics

from citycare.sim.engine import Engine
from citycare.sim.scenario import replay
from citycare.twin.world import load_world

STEP, DELAY_TICKS = 3.0, 60


def run(world, seed: int, trigger: str) -> dict:
    engine = Engine(world, replay("sept_2022"), seed=seed)
    started = None
    while not engine.finished:
        engine.step(STEP)
        if started is None and any(e["kind"] == trigger for e in engine.events):
            started = engine.ticks
        if started and engine.ticks == started + DELAY_TICKS:
            engine.apply_plan(engine.propose_plan())
    return engine.impact()


def main() -> None:
    world = load_world()
    for trigger in ("flood_closed", "hidden_surge"):
        results = [run(world, seed, trigger) for seed in range(1, 21)]
        saved = [r["ambulance_minutes_saved"] for r in results]
        kept = [r["hospitals_kept_below_capacity"] for r in results]
        print(
            f"approved after first {trigger}: minutes saved mean {statistics.mean(saved):.1f}, "
            f"range {min(saved)} to {max(saved)}, better in {sum(s > 0 for s in saved)} and worse "
            f"in {sum(s < 0 for s in saved)} of 20; hospitals kept mean {statistics.mean(kept):.2f}"
        )


if __name__ == "__main__":
    main()
