"""Travel times and routing over the road network."""

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from citycare.twin.network import RoadNetwork


def base_speeds_kmh(network: RoadNetwork, calibration: dict) -> np.ndarray:
    """Free-flow speeds scaled so the length-weighted mean matches the city peak average."""
    table = calibration["free_flow_kmh"]
    free = np.array(
        [
            limit or table.get(kind.removesuffix("_link"), table["default"])
            for limit, kind in zip(network.maxspeed_kmh, network.highway, strict=True)
        ],
        dtype=float,
    )
    mean = float(np.average(free, weights=network.length_m))
    return free * calibration["peak_mean_target_kmh"] / mean


def edge_seconds(
    network: RoadNetwork, speeds_kmh: np.ndarray, factors: dict[int, float] | None = None
) -> np.ndarray:
    """Seconds per edge; closed edges are infinite."""
    seconds = network.length_m / (speeds_kmh / 3.6)
    for edge, factor in (factors or {}).items():
        seconds[edge] = seconds[edge] / factor if factor > 0 else np.inf
    return seconds


class Router:
    """Shortest paths for one set of edge times. Build a new one when roads change."""

    def __init__(self, network: RoadNetwork, seconds: np.ndarray) -> None:
        self.network = network
        self.seconds = seconds
        open_edges = np.flatnonzero(np.isfinite(seconds))
        order = np.lexsort(
            (seconds[open_edges], network.edge_v[open_edges], network.edge_u[open_edges])
        )
        edges = open_edges[order]
        u, v = network.edge_u[edges], network.edge_v[edges]
        # Keep only the fastest of any parallel edges; csr_matrix would otherwise add them up.
        first = np.ones(len(edges), dtype=bool)
        first[1:] = (u[1:] != u[:-1]) | (v[1:] != v[:-1])
        edges, u, v = edges[first], u[first], v[first]
        shape = (network.node_count, network.node_count)
        self._forward = csr_matrix((seconds[edges], (u, v)), shape=shape)
        self._backward = self._forward.T.tocsr()
        self._edge = {(int(a), int(b)): int(e) for a, b, e in zip(u, v, edges, strict=True)}
        self._cache: dict[tuple[int, bool], tuple[np.ndarray, np.ndarray]] = {}

    def tree(self, node: int, towards: bool = False) -> tuple[np.ndarray, np.ndarray]:
        """Times and predecessors from `node`, or to `node` when `towards` is set. Cached."""
        key = (node, towards)
        if key not in self._cache:
            matrix = self._backward if towards else self._forward
            self._cache[key] = dijkstra(matrix, indices=node, return_predecessors=True)
        return self._cache[key]

    def time(self, source: int, target: int) -> float:
        return float(self.tree(target, towards=True)[0][source])

    def path(self, source: int, target: int) -> list[int] | None:
        """Edge indices from source to target, or None if the target cannot be reached."""
        times, following = self.tree(target, towards=True)
        if not np.isfinite(times[source]):
            return None
        edges, node = [], source
        while node != target:
            step = int(following[node])
            edges.append(self._edge[(node, step)])
            node = step
        return edges

    def path_coords(self, edges: list[int]) -> list[tuple[float, float]]:
        points: list[tuple[float, float]] = []
        for edge in edges:
            segment = [(float(x), float(y)) for x, y in self.network.coords[edge]]
            points.extend(segment[1:] if points else segment)
        return points
