"""Where idle ambulances should wait: maximum weighted coverage within a travel-time limit."""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment

from citycare.sim.travel import Router
from citycare.twin.knowledge import GraphStore, road_nodes_of_ward
from citycare.twin.network import RoadNetwork


@dataclass(frozen=True)
class Coverage:
    covered_share: float
    mean_minutes: float  # over residents that can be reached at all
    unreachable_share: float


@dataclass(frozen=True)
class Plan:
    sites: tuple[int, ...]  # road node per ambulance, in the order of the current positions
    before: Coverage
    after: Coverage


def candidate_sites(
    network: RoadNetwork, graph: GraphStore, hospital_nodes: list[int]
) -> list[int]:
    """Hospitals plus the road node nearest the middle of each ward."""
    sites = list(hospital_nodes)
    for ward in graph.nodes("ward"):
        nodes = [n for n, _ in road_nodes_of_ward(graph, ward)]
        if nodes:
            centre = network.lonlat[nodes].mean(axis=0)
            sites.append(network.nearest_node(*centre))
    return list(dict.fromkeys(sites))


def _times(router: Router, sites: list[int], demand: np.ndarray) -> np.ndarray:
    return np.array([router.tree(site)[0][demand] for site in sites])


def coverage(router: Router, sites: list[int], demand: np.ndarray, weights: np.ndarray,
             limit_seconds: float) -> Coverage:  # fmt: skip
    best = _times(router, sites, demand).min(axis=0)
    reach = np.isfinite(best)
    total = weights.sum()
    mean = np.average(best[reach], weights=weights[reach]) / 60 if weights[reach].sum() else 0.0
    return Coverage(
        covered_share=float(weights[best <= limit_seconds].sum() / total),
        mean_minutes=float(mean),
        unreachable_share=float(weights[~reach].sum() / total),
    )


def _scores(best: np.ndarray, weights: np.ndarray, limit: float) -> tuple[np.ndarray, np.ndarray]:
    """One score per row, higher is better: residents covered, then shorter capped travel time."""
    return (best <= limit) @ weights, -(np.minimum(best, 4 * limit) @ weights)


def _first_best(covered: np.ndarray, closeness: np.ndarray, allowed: np.ndarray) -> int:
    """The earliest allowed row with the highest (covered, closeness)."""
    rows = np.flatnonzero(allowed)
    rows = rows[covered[rows] == covered[rows].max()]
    return int(rows[np.argmax(closeness[rows])])


def choose_sites(times: np.ndarray, weights: np.ndarray, count: int, limit: float) -> list[int]:
    """Greedy picks followed by single swaps until nothing improves. Returns row indices."""
    weights = np.asarray(weights, dtype=float)
    free = np.ones(len(times), dtype=bool)
    chosen: list[int] = []
    best = np.full(times.shape[1], np.inf)
    for _ in range(count):
        allowed = free if free.any() else ~free
        pick = _first_best(*_scores(np.minimum(best, times), weights, limit), allowed)
        chosen.append(pick)
        free[pick] = False
        best = np.minimum(best, times[pick])

    covered, closeness = _scores(best[None, :], weights, limit)
    current = (covered[0], closeness[0])
    improved = True
    while improved and free.any():
        improved = False
        for slot in range(len(chosen)):
            if not free.any():
                break
            others = [times[c] for i, c in enumerate(chosen) if i != slot]
            rest = np.min(others, axis=0) if others else np.full(times.shape[1], np.inf)
            covered, closeness = _scores(np.minimum(rest, times), weights, limit)
            option = _first_best(covered, closeness, free)
            if (covered[option], closeness[option]) > current:
                free[chosen[slot]], free[option] = True, False
                chosen[slot], current, improved = option, (covered[option], closeness[option]), True
    return chosen


def recommend(
    router: Router,
    positions: list[int],
    candidates: list[int],
    demand: np.ndarray,
    weights: np.ndarray,
    limit_seconds: float,
) -> Plan:
    """New waiting sites, matched to ambulances so that total repositioning time is smallest."""
    # Scores cap travel time at four limits, so the search can stop there.
    nearby = router.times_from(candidates, 4 * limit_seconds)[:, demand]
    picked = choose_sites(nearby, weights, len(positions), limit_seconds)
    sites = [candidates[i] for i in picked]
    cost = np.array([[router.time(start, site) for site in sites] for start in positions])
    rows, columns = linear_sum_assignment(np.where(np.isfinite(cost), cost, 1e9))
    ordered = [0] * len(positions)
    for row, column in zip(rows, columns, strict=True):
        ordered[row] = sites[column]
    before = coverage(router, positions, demand, weights, limit_seconds)
    after = coverage(router, ordered, demand, weights, limit_seconds)
    if (after.covered_share, -after.mean_minutes) <= (before.covered_share, -before.mean_minutes):
        return Plan(tuple(positions), before, before)
    return Plan(tuple(ordered), before, after)
