"""Runs the agent graph in a worker thread so the simulation never waits for it."""

import logging
from concurrent.futures import Future, ThreadPoolExecutor

from citycare.agents.graph import PRIORITY, build_graph, watch
from citycare.agents.models import Recommendation, Situation, SurgeFact, Trigger
from citycare.llm.provider import MockProvider, Provider, get_provider
from citycare.sim.engine import Engine
from citycare.sim.flood import Status
from citycare.sim.state import Plan

log = logging.getLogger(__name__)

QUIET_SECONDS = 240  # simulated time between recommendations of equal or lower urgency
DELIVERY_TICKS = 25  # a replayed demo receives a result exactly this many ticks after asking


def situation_of(engine: Engine, trigger: Trigger) -> Situation:
    closed = [
        p["name"] for k, p in engine.flood_points.items() if engine.status[k] is Status.CLOSED
    ]
    lost = sorted(engine.ward_lost, key=lambda w: -engine.ward_lost[w])
    surges = sorted((o for o in engine.outlooks if o.hidden_surge), key=lambda o: -o.predicted)
    return Situation(
        clock=engine.clock,
        trigger=trigger,
        rain_mm=round(engine.mean_rain()),
        closed_points=closed,
        wards_losing_access=[engine.world.graph.node(w)["ward_name"] for w in lost],
        residents_losing_access=sum(engine.ward_lost.values()),
        surges=[
            SurgeFact(
                hospital_id=o.hospital_id,
                name=o.name,
                predicted_percent=round(o.predicted * 100),
                catchment_ratio=o.catchment_ratio,
            )
            for o in surges
        ],
        hospital_names={h.id: h.name for h in engine.hospitals.values()},
        horizon_hours=engine.settings["forecaster"]["horizon_hours"],
        access_minutes=engine.config["access_minutes"],
        coverage_minutes=engine.settings["optimizer"]["coverage_minutes"],
        reported_roads=[e["data"]["name"] for e in engine.events if e["kind"] == "road_closed"],
    )


class AgentRunner:
    def __init__(self, provider: Provider | None = None, background: bool = True) -> None:
        self.graph = build_graph(provider or get_provider())
        # The scripted demo waits for each plan at a fixed tick, so it must not wait on a network.
        self.scripted_graph = build_graph(MockProvider())
        self._pool = ThreadPoolExecutor(max_workers=1) if background else None
        self.reset()

    def reset(self) -> None:
        self._future: Future | None = None
        self._asked_tick = 0
        self._waiting: dict[Trigger, dict] = {}
        self._last: tuple[float, int] | None = None
        self.plans: dict[str, Plan] = {}
        self.scripted = False

    @property
    def busy(self) -> bool:
        return bool(self._future and not self._future.done())

    def observe(self, engine: Engine, events: list[dict]) -> None:
        """Remember meaningful events and start a run when one is due."""
        trigger = watch(events)
        if trigger:
            self._waiting[trigger] = next(e for e in events if e["kind"] == trigger)
        if self._future or not self._waiting:
            return
        trigger = watch(list(self._waiting.values()))
        urgency = PRIORITY.index(trigger)
        recent = self._last and engine.time_s - self._last[0] < QUIET_SECONDS
        if recent and urgency >= self._last[1]:
            return
        # Wait until catchments reflect the latest closures.
        if engine.analysing:
            return
        state = {
            "events": list(self._waiting.values()),
            "situation": situation_of(engine, trigger),
            "inputs": engine.plan_inputs(),
        }
        self._waiting.clear()
        self._last = (engine.time_s, urgency)
        self._asked_tick = engine.ticks
        graph = self.scripted_graph if self.scripted else self.graph
        if self._pool:
            self._future = self._pool.submit(graph.invoke, state)
        else:
            self._future = Future()
            self._future.set_result(graph.invoke(state))

    def poll(self, tick: int | None = None) -> Recommendation | None:
        """The finished recommendation, once.

        With a tick (the scripted demo), delivery happens at a fixed tick, waiting for the worker
        if it must, so the run does not depend on thread timing. Without it, nothing waits: a
        result is handed over as soon as it is ready.
        """
        if not self._future:
            return None
        if tick is None and not self._future.done():
            return None
        if tick is not None and tick - self._asked_tick < DELIVERY_TICKS:
            return None
        future, self._future = self._future, None
        try:
            result = future.result()
        except Exception:
            log.exception("agent run failed")
            return None
        recommendation = result.get("recommendation")
        if recommendation:
            self.plans[recommendation.plan.id] = result["plan"]
        return recommendation

    def close(self) -> None:
        if self._pool:
            self._pool.shutdown(wait=False, cancel_futures=True)
