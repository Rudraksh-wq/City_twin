import os

import networkx as nx
import pytest

from citycare.twin.network import RoadNetwork

# Tests never call a real model, even when .env holds a key. Live tests build their own provider.
os.environ["LLM_PROVIDER"] = "mock"


def make_graph(nodes: dict, edges: list, two_way: bool = True) -> nx.MultiDiGraph:
    """nodes: id -> (lon, lat). edges: (u, v, length_m)."""
    graph = nx.MultiDiGraph()
    for node, (lon, lat) in nodes.items():
        graph.add_node(node, x=lon, y=lat)
    for u, v, length in edges:
        pairs = [(u, v), (v, u)] if two_way else [(u, v)]
        for a, b in pairs:
            graph.add_edge(
                a, b, length=float(length), highway="primary", name=f"Road {u}-{v}",
                maxspeed_kmh=None, coords=[nodes[a], nodes[b]],
            )  # fmt: skip
    return graph


@pytest.fixture
def square() -> RoadNetwork:
    """Four junctions in a square; 1-2-3 is shorter than 1-4-3."""
    nodes = {1: (77.60, 12.90), 2: (77.61, 12.90), 3: (77.61, 12.91), 4: (77.60, 12.91)}
    return RoadNetwork(make_graph(nodes, [(1, 2, 1000), (2, 3, 1000), (1, 4, 1500), (4, 3, 1500)]))
