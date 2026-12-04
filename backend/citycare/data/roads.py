"""The cached OSMnx road network, loaded with typed attributes."""

import ast
from pathlib import Path

import networkx as nx
from shapely import wkt


def first(value: str | None) -> str | None:
    """OSMnx stores merged ways as a list literal; take the first entry."""
    if value and value.startswith("["):
        return str(ast.literal_eval(value)[0])
    return value


def parse_speed_kmh(value: str | None) -> float | None:
    text = first(value)
    if not text:
        return None
    parts = text.split()
    try:
        speed = float(parts[0])
    except ValueError:
        return None
    return speed * 1.609344 if parts[-1] == "mph" else speed


def load_road_graph(path: Path) -> nx.MultiDiGraph:
    graph = nx.read_graphml(path, node_type=int, force_multigraph=True)
    for _, data in graph.nodes(data=True):
        data["x"], data["y"] = float(data["x"]), float(data["y"])
    for u, v, data in graph.edges(data=True):
        data["length"] = float(data["length"])
        data["highway"] = first(data.get("highway")) or "unclassified"
        data["maxspeed_kmh"] = parse_speed_kmh(data.get("maxspeed"))
        data["name"] = first(data.get("name"))
        data["roundabout"] = first(data.get("junction")) == "roundabout"
        if "geometry" in data:
            data["coords"] = list(wkt.loads(data.pop("geometry")).coords)
        else:
            data["coords"] = [
                (graph.nodes[u]["x"], graph.nodes[u]["y"]),
                (graph.nodes[v]["x"], graph.nodes[v]["y"]),
            ]
    return graph
