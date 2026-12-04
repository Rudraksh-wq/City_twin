"""Travel times and routing over the road network."""

from weakref import WeakKeyDictionary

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


class _Layout:
    """The sparse-matrix shape of a network. Roads closing only changes the values."""

    def __init__(self, network: RoadNetwork) -> None:
        size = network.node_count
        keys = network.edge_u.astype(np.int64) * size + network.edge_v
        self.order = np.argsort(keys, kind="stable")
        self.keys, self.start, count = np.unique(
            keys[self.order], return_index=True, return_counts=True
        )
        self.parallel = [(i, self.order[self.start[i] : self.start[i] + count[i]])
                         for i in np.flatnonzero(count > 1)]  # fmt: skip
        u, v = np.divmod(self.keys, size)
        position = np.arange(1, len(self.keys) + 1)
        forward = csr_matrix((position, (u, v)), shape=(size, size))
        backward = csr_matrix((position, (v, u)), shape=(size, size))
        self.forward = (forward.indices, forward.indptr, forward.data - 1)
        self.backward = (backward.indices, backward.indptr, backward.data - 1)
        self.shape = (size, size)


_layouts: "WeakKeyDictionary[RoadNetwork, _Layout]" = WeakKeyDictionary()


class Router:
    """Shortest paths for one set of edge times. Build a new one when roads change."""

    def __init__(self, network: RoadNetwork, seconds: np.ndarray) -> None:
        self.network = network
        self.seconds = seconds
        layout = _layouts.get(network)
        if layout is None:
            layout = _layouts[network] = _Layout(network)
        # Between any two junctions only the fastest of the parallel edges is used.
        chosen = layout.order[layout.start]
        for index, edges in layout.parallel:
            chosen[index] = edges[np.argmin(seconds[edges])]
        values = seconds[chosen]
        self._forward, self._backward = (
            csr_matrix((values[take], indices, pointers), shape=layout.shape)
            for indices, pointers, take in (layout.forward, layout.backward)
        )
        self._keys, self._edges = layout.keys, chosen
        self._cache: dict[tuple[int, bool], tuple[np.ndarray, np.ndarray]] = {}

    def tree(self, node: int, towards: bool = False) -> tuple[np.ndarray, np.ndarray]:
        """Times and predecessors from `node`, or to `node` when `towards` is set. Cached."""
        key = (node, towards)
        if key not in self._cache:
            matrix = self._backward if towards else self._forward
            self._cache[key] = dijkstra(matrix, indices=node, return_predecessors=True)
        return self._cache[key]

    def times_from(self, nodes: list[int], limit: float) -> np.ndarray:
        """Times from each node to everywhere, searching no further than `limit` seconds."""
        # Searched a few at a time: a long call into scipy would stall the tick loop when this
        # runs on a worker thread.
        parts = [
            np.atleast_2d(dijkstra(self._forward, indices=nodes[i : i + 4], limit=limit))
            for i in range(0, len(nodes), 4)
        ]
        return np.vstack(parts)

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
            key = node * self.network.node_count + step
            edges.append(int(self._edges[np.searchsorted(self._keys, key)]))
            node = step
        return edges

    def path_coords(self, edges: list[int]) -> list[tuple[float, float]]:
        points: list[tuple[float, float]] = []
        for edge in edges:
            segment = [(float(x), float(y)) for x, y in self.network.coords[edge]]
            points.extend(segment[1:] if points else segment)
        return points
