"""Plan building, separated from the engine so it can run off the tick loop."""

from dataclasses import dataclass

import numpy as np

from citycare.sim import optimizer
from citycare.sim.state import Plan
from citycare.sim.travel import Router


@dataclass(frozen=True)
class PlanInputs:
    """A copy of everything the optimiser needs, taken between two ticks."""

    plan_id: str
    router: Router
    fleet: tuple[str, ...]
    positions: tuple[int, ...]
    candidates: tuple[int, ...]
    nodes: np.ndarray
    weights: np.ndarray
    limit_seconds: float
    relieve: tuple[str, ...]


def build_plan(inputs: PlanInputs) -> Plan:
    recommended = optimizer.recommend(
        inputs.router,
        list(inputs.positions),
        list(inputs.candidates),
        inputs.nodes,
        inputs.weights,
        inputs.limit_seconds,
    )
    return Plan(
        id=inputs.plan_id,
        sites=dict(zip(inputs.fleet, recommended.sites, strict=True)),
        divert=inputs.relieve,
        covered_before=recommended.before.covered_share,
        covered_after=recommended.after.covered_share,
        mean_minutes_before=recommended.before.mean_minutes,
        mean_minutes_after=recommended.after.mean_minutes,
    )
