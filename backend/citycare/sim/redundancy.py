"""Independent road routes into each hospital, and the roads whose loss would cut them."""

from dataclasses import dataclass

import networkx as nx
import numpy as np

from citycare.twin.network import RoadNetwork

SOURCE, SINK = "outside", "hospital"


@dataclass(frozen=True)
class AccessScore:
    routes: int
    critical_edges: tuple[int, ...]
    fragile: bool


def access_score(
    network: RoadNetwork, node: int, config: dict, closed: frozenset[int] = frozenset()
) -> AccessScore:
    """Edge-disjoint inbound routes from outside the approach radius to the hospital gate."""
    reach = config["approach_radius_m"]
    distance = np.hypot(*(network.xy - network.xy[node]).T)
    outside = distance > reach
    gate = (distance <= config["gate_radius_m"]) | (np.arange(network.node_count) == node)

    flow = nx.DiGraph()
    flow.add_nodes_from((SOURCE, SINK))
    members: dict[tuple, list[int]] = {}
    touching = np.flatnonzero((distance[network.edge_u] <= reach) |
                              (distance[network.edge_v] <= reach))  # fmt: skip
    for edge in touching:
        edge = int(edge)
        if edge in closed:
            continue
        u, v = int(network.edge_u[edge]), int(network.edge_v[edge])
        a = SOURCE if outside[u] else SINK if gate[u] else u
        b = SOURCE if outside[v] else SINK if gate[v] else v
        if a in (b, SINK) or b == SOURCE:
            continue
        if flow.has_edge(a, b):
            flow[a][b]["capacity"] += 1
        else:
            flow.add_edge(a, b, capacity=1)
        members.setdefault((a, b), []).append(edge)

    routes, (reachable, rest) = nx.minimum_cut(flow, SOURCE, SINK)
    critical = sorted(
        edge
        for pair, edges in members.items()
        if pair[0] in reachable and pair[1] in rest
        for edge in edges
    )
    return AccessScore(int(routes), tuple(critical), routes <= config["fragile_at_or_below"])
