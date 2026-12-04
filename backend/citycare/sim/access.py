"""Which wards keep ambulance access: residents reachable from a hospital within a time limit."""

import numpy as np

from citycare.sim.travel import Router
from citycare.twin.knowledge import GraphStore, road_nodes_of_ward


def ward_arrays(graph: GraphStore) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Road nodes and residents of each ward, fetched once because the graph does not change."""
    arrays = {}
    for ward in graph.nodes("ward"):
        nodes = road_nodes_of_ward(graph, ward)
        if sum(w for _, w in nodes) > 0:
            arrays[ward] = (np.array([n for n, _ in nodes]), np.array([w for _, w in nodes]))
    return arrays


def reachable_share(
    router: Router,
    wards: dict[str, tuple[np.ndarray, np.ndarray]],
    hospital_nodes: list[int],
    limit_seconds: float,
) -> dict[str, float]:
    """Per ward, the share of residents an ambulance from any hospital reaches in time."""
    times = np.min([router.tree(node)[0] for node in hospital_nodes], axis=0)
    return {
        ward: float(weights[times[nodes] <= limit_seconds].sum() / weights.sum())
        for ward, (nodes, weights) in wards.items()
    }


def residents_losing_access(
    graph: GraphStore, before: dict[str, float], after: dict[str, float]
) -> dict[str, int]:
    """Estimated residents (2011 census) per ward who had access and no longer do."""
    lost = {}
    for ward, share in before.items():
        drop = share - after.get(ward, 0.0)
        residents = round(drop * graph.node(ward)["population_in_study_area"])
        if residents > 0:
            lost[ward] = residents
    return lost
