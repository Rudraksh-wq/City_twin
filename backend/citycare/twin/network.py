"""Array view of the road graph: stable edge indices, snapping and spatial queries."""

import math
from dataclasses import dataclass

import networkx as nx
import numpy as np
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

METRES_PER_DEGREE = 111_320.0


@dataclass(frozen=True)
class Projection:
    """Equirectangular metres, accurate enough over a city-sized box."""

    lat0: float

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        scale = math.cos(math.radians(self.lat0))
        return lon * METRES_PER_DEGREE * scale, lat * METRES_PER_DEGREE


class RoadNetwork:
    def __init__(self, graph: nx.MultiDiGraph) -> None:
        self.node_ids = np.array(list(graph.nodes), dtype=np.int64)
        index = {int(n): i for i, n in enumerate(self.node_ids)}
        self.lonlat = np.array([(graph.nodes[n]["x"], graph.nodes[n]["y"]) for n in graph.nodes])
        self.project = Projection(float(self.lonlat[:, 1].mean()))
        self.xy = np.array([self.project(*p) for p in self.lonlat])

        edges = list(graph.edges(data=True))
        self.edge_u = np.array([index[u] for u, _, _ in edges])
        self.edge_v = np.array([index[v] for _, v, _ in edges])
        self.length_m = np.array([d["length"] for _, _, d in edges], dtype=float)
        self.highway = [d.get("highway", "unclassified") for _, _, d in edges]
        self.name = [d.get("name") for _, _, d in edges]
        self.roundabout = [bool(d.get("roundabout")) for _, _, d in edges]
        self.maxspeed_kmh = [d.get("maxspeed_kmh") for _, _, d in edges]
        self.coords = [d["coords"] for _, _, d in edges]
        self._lines = STRtree([LineString([self.project(*p) for p in c]) for c in self.coords])

        # Snap only to the largest strongly connected part, so every snapped point is routable.
        core = max(nx.strongly_connected_components(graph), key=len)
        self.core_nodes = np.array(sorted(index[n] for n in core))
        self._tree = cKDTree(self.xy[self.core_nodes])

    @property
    def node_count(self) -> int:
        return len(self.node_ids)

    @property
    def edge_count(self) -> int:
        return len(self.edge_u)

    def nearest_node(self, lon: float, lat: float) -> int:
        _, position = self._tree.query(self.project(lon, lat))
        return int(self.core_nodes[position])

    def edges_within(self, lon: float, lat: float, radius_m: float) -> list[int]:
        """Edges whose drawn geometry passes within the radius."""
        point = Point(self.project(lon, lat))
        return sorted(int(i) for i in self._lines.query(point, "dwithin", distance=radius_m))
