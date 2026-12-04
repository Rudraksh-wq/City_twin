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


def _score(best: np.ndarray, weights: np.ndarray, limit: float) -> tuple[float, float]:
    """Higher is better: residents covered first, then shorter capped travel time."""
    capped = np.minimum(best, 4 * limit)
    return float(weights[best <= limit].sum()), -float(weights @ capped)


def choose_sites(times: np.ndarray, weights: np.ndarray, count: int, limit: float) -> list[int]:
    """Greedy picks followed by single swaps until nothing improves. Returns row indices."""
    chosen: list[int] = []
    best = np.full(times.shape[1], np.inf)
    for _ in range(count):
        options = [i for i in range(len(times)) if i not in chosen] or list(range(len(times)))
        pick = max(options, key=lambda i: _score(np.minimum(best, times[i]), weights, limit))
        chosen.append(pick)
        best = np.minimum(best, times[pick])

    current = _score(best, weights, limit)
    improved = True
    while improved:
        improved = False
        for slot in range(len(chosen)):
            others = [times[c] for i, c in enumerate(chosen) if i != slot]
            rest = np.min(others, axis=0) if others else np.full(times.shape[1], np.inf)
            for option in range(len(times)):
                if option in chosen:
                    continue
                value = _score(np.minimum(rest, times[option]), weights, limit)
                if value > current:
                    chosen[slot], current, improved = option, value, True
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
    picked = choose_sites(
        _times(router, candidates, demand), weights, len(positions), limit_seconds
    )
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
