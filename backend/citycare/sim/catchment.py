"""How many residents each hospital serves, given current travel times."""

import numpy as np

from citycare.sim.travel import Router
from citycare.twin.knowledge import GraphStore, road_nodes_of_ward


def demand_points(graph: GraphStore) -> tuple[np.ndarray, np.ndarray]:
    """Road nodes inside the study-area wards and the residents (2011) each stands for."""
    residents: dict[int, float] = {}
    for ward in graph.nodes("ward"):
        for node, weight in road_nodes_of_ward(graph, ward):
            residents[node] = residents.get(node, 0.0) + weight
    return np.array(list(residents)), np.array(list(residents.values()))


def catchments(
    router: Router,
    hospital_nodes: list[int],
    beds: np.ndarray,
    points: tuple[np.ndarray, np.ndarray],
    gravity_minutes: float,
) -> np.ndarray:
    """Residents per hospital. Pull grows with beds and falls with travel time; cut-off
    residents count for no hospital."""
    nodes, residents = points
    seconds = np.array([router.tree(h, towards=True)[0][nodes] for h in hospital_nodes])
    seconds *= -1.0 / (gravity_minutes * 60)
    pull = np.exp(seconds, out=seconds)  # in place: this runs on the tick loop
    pull *= np.asarray(beds, dtype=float)[:, None]
    total = pull.sum(axis=0)
    per_pull = np.divide(residents, total, out=np.zeros_like(total), where=total > 0)
    return pull @ per_pull
