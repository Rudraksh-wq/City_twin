"""Knowledge graph linking roads, hospitals, wards and flood points.

`GraphStore` is the only interface the queries use, so a Neo4j store can replace NetworkX.
"""

from typing import Any, Protocol

import networkx as nx
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from shapely import contains_xy
from shapely.geometry import shape

from citycare.twin.network import RoadNetwork

AT = "AT"
BLOCKS = "BLOCKS"
CONTAINS = "CONTAINS"
DEPENDS_ON = "DEPENDS_ON"


class GraphStore(Protocol):
    def add_node(self, key: str, kind: str, **attrs: Any) -> None: ...
    def add_edge(self, source: str, target: str, relation: str, **attrs: Any) -> None: ...
    def node(self, key: str) -> dict: ...
    def nodes(self, kind: str) -> list[str]: ...
    def targets(self, key: str, relation: str) -> list[tuple[str, dict]]: ...
    def sources(self, key: str, relation: str) -> list[tuple[str, dict]]: ...


class NetworkXStore:
    def __init__(self) -> None:
        self._graph = nx.MultiDiGraph()

    def add_node(self, key: str, kind: str, **attrs: Any) -> None:
        self._graph.add_node(key, kind=kind, **attrs)

    def add_edge(self, source: str, target: str, relation: str, **attrs: Any) -> None:
        self._graph.add_edge(source, target, key=relation, **attrs)

    def node(self, key: str) -> dict:
        return self._graph.nodes[key]

    def nodes(self, kind: str) -> list[str]:
        return [n for n, d in self._graph.nodes(data=True) if d.get("kind") == kind]

    def targets(self, key: str, relation: str) -> list[tuple[str, dict]]:
        return [(v, d) for _, v, k, d in self._graph.out_edges(key, keys=True, data=True)
                if k == relation]  # fmt: skip

    def sources(self, key: str, relation: str) -> list[tuple[str, dict]]:
        return [(u, d) for u, _, k, d in self._graph.in_edges(key, keys=True, data=True)
                if k == relation]  # fmt: skip


def nearest_target(network: RoadNetwork, targets: list[int]) -> np.ndarray:
    """For every road node, the index (into targets) of the closest target by road distance."""
    order = np.lexsort((network.length_m, network.edge_v, network.edge_u))
    u, v, length = network.edge_u[order], network.edge_v[order], network.length_m[order]
    first = np.ones(len(u), dtype=bool)
    first[1:] = (u[1:] != u[:-1]) | (v[1:] != v[:-1])
    size = network.node_count
    # Reversed edges: distance from the target outwards equals distance towards the target.
    reverse = csr_matrix((length[first], (v[first], u[first])), shape=(size, size))
    distance = dijkstra(reverse, indices=targets)
    best = np.argmin(distance, axis=0)
    best[~np.isfinite(distance.min(axis=0))] = -1
    return best


def build_knowledge_graph(
    network: RoadNetwork,
    hospitals: list[dict],
    flood_points: list[dict],
    wards: list[dict],
    flood_radius_m: float,
    store: GraphStore | None = None,
) -> GraphStore:
    """`hospitals` need id, name, lat, lon. `flood_points` and `wards` are GeoJSON features."""
    graph = store or NetworkXStore()

    def road(node: int) -> str:
        key = f"road:{node}"
        graph.add_node(key, "road", index=node)
        return key

    snapped = []
    for hospital in hospitals:
        key = f"hospital:{hospital['id']}"
        graph.add_node(key, "hospital", **hospital)
        node = network.nearest_node(hospital["lon"], hospital["lat"])
        snapped.append(node)
        graph.add_edge(key, road(node), AT)

    for feature in flood_points:
        properties = feature["properties"]
        lon, lat = feature["geometry"]["coordinates"]
        key = f"flood:{properties['id']}"
        graph.add_node(key, "flood", lon=lon, lat=lat, **properties)
        graph.add_edge(key, road(network.nearest_node(lon, lat)), AT)
        for edge in network.edges_within(lon, lat, flood_radius_m):
            segment = f"segment:{edge}"
            graph.add_node(segment, "segment", index=edge, name=network.name[edge])
            graph.add_edge(key, segment, BLOCKS)

    closest = nearest_target(network, snapped) if snapped else None
    for feature in wards:
        properties = feature["properties"]
        lon, lat = network.lonlat[network.core_nodes].T
        mask = contains_xy(shape(feature["geometry"]), lon, lat)
        inside = [int(i) for i in network.core_nodes[mask]]
        if not inside:
            continue
        key = f"ward:{properties['ward_no']}"
        weight = properties["population_in_study_area"] / len(inside)
        graph.add_node(key, "ward", **properties)
        for node in inside:
            graph.add_edge(key, road(node), CONTAINS, residents=weight)
        if closest is None:
            continue
        for position, hospital in enumerate(hospitals):
            count = int(np.sum(closest[inside] == position))
            if count:
                graph.add_edge(
                    key, f"hospital:{hospital['id']}", DEPENDS_ON, share=count / len(inside)
                )
    return graph


def wards_depending_on(graph: GraphStore, hospital_id: str) -> list[tuple[str, float]]:
    """Wards whose nearest hospital (by road) is this one, with the share of the ward."""
    found = graph.sources(f"hospital:{hospital_id}", DEPENDS_ON)
    return sorted(((k, d["share"]) for k, d in found), key=lambda item: -item[1])


def residents_depending_on(graph: GraphStore, hospital_id: str) -> int:
    return round(
        sum(
            graph.node(ward)["population_in_study_area"] * share
            for ward, share in wards_depending_on(graph, hospital_id)
        )
    )


def blocked_edges(graph: GraphStore) -> dict[str, list[int]]:
    """Flood point id to the road edge indices it affects."""
    return {
        key.removeprefix("flood:"): [graph.node(s)["index"] for s, _ in graph.targets(key, BLOCKS)]
        for key in graph.nodes("flood")
    }


def road_nodes_of_ward(graph: GraphStore, ward_key: str) -> list[tuple[int, float]]:
    return [(graph.node(k)["index"], d["residents"]) for k, d in graph.targets(ward_key, CONTAINS)]


def hospital_road_node(graph: GraphStore, hospital_id: str) -> int:
    ((key, _),) = graph.targets(f"hospital:{hospital_id}", AT)
    return graph.node(key)["index"]
