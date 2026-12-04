"""Loads the real study area once: roads, hospitals, flood points, wards and the graph."""

import json
from dataclasses import dataclass
from functools import lru_cache

from citycare.data.hospitals import load_beds
from citycare.data.paths import cache_path, load_config, raw_path
from citycare.data.roads import load_road_graph
from citycare.twin.knowledge import GraphStore, build_knowledge_graph
from citycare.twin.network import RoadNetwork


@dataclass(frozen=True)
class World:
    network: RoadNetwork
    hospitals: list[dict]
    flood_points: list[dict]
    low_lying: list[dict]
    wards: list[dict]
    graph: GraphStore


def _features(key: str) -> list[dict]:
    return json.loads(cache_path(key).read_text(encoding="utf-8"))["features"]


@lru_cache(maxsize=1)
def load_world() -> World:
    network = RoadNetwork(load_road_graph(cache_path("roads")))
    hospitals = [
        {"id": r["hospital_id"], "name": r["name"], "lat": r["lat"], "lon": r["lon"]}
        for r in load_beds(raw_path("hospitals_beds"))
        if r["include"]
    ]
    flood_points = [f for f in _features("flood_points") if f["properties"]["in_study_area"]]
    low_lying = [f for f in _features("low_lying") if f["properties"]["in_study_area"]]
    wards = [f for f in _features("wards") if f["properties"]["share_in_study_area"] > 0.01]
    radius = load_config("flood")["radius_m"]
    graph = build_knowledge_graph(network, hospitals, flood_points, wards, radius)
    return World(network, hospitals, flood_points, low_lying, wards, graph)
