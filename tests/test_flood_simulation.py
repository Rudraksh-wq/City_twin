import math

import numpy as np
import pytest

from citycare.data.paths import load_config
from citycare.sim import access, flood, travel
from citycare.sim.flood import Status
from citycare.twin import knowledge as kg

CONFIG = load_config("flood")


def test_accumulation_handles_partial_hours_and_window():
    rain = [10.0, 20.0, 30.0, 40.0]

    assert flood.accumulation(rain, 0, 3) == 0
    assert flood.accumulation(rain, 1.5, 3) == 20
    assert flood.accumulation(rain, 4, 3) == 90
    assert flood.accumulation(rain, 6, 3) == 40


def test_low_lying_ground_lowers_threshold():
    point = {"layer": "vulnerable", "lat": 12.9, "lon": 77.6}

    assert flood.threshold_mm(point, [], CONFIG) == 35
    assert flood.threshold_mm(point, [(77.6001, 12.9)], CONFIG) == pytest.approx(29.75)


@pytest.mark.parametrize(
    ("rain", "status"),
    [(0, Status.NORMAL), (61, Status.WATCH), (86, Status.CLOSING), (100, Status.CLOSED)],
)
def test_status_rises_with_rain(rain, status):
    assert flood.next_status(Status.NORMAL, rain, 100, CONFIG) is status


def test_closed_point_reopens_only_after_draining():
    assert flood.next_status(Status.CLOSED, 60, 100, CONFIG) is Status.CLOSED
    assert flood.next_status(Status.CLOSED, 40, 100, CONFIG) is Status.NORMAL


def test_worst_point_decides_edge_factor():
    statuses = {"a": Status.WATCH, "b": Status.CLOSED, "c": Status.NORMAL}

    factors = flood.edge_factors(statuses, {"a": [1, 2], "b": [2], "c": [3]}, CONFIG)

    assert factors == {1: 0.7, 2: 0.0}


def test_peak_speeds_average_the_city_figure(square):
    calibration = load_config("traffic_calibration")

    speeds = travel.base_speeds_kmh(square, calibration)

    assert np.average(speeds, weights=square.length_m) == pytest.approx(18.2)


def _node(network, osm_id):
    return int(np.flatnonzero(network.node_ids == osm_id)[0])


def test_closing_a_road_reroutes_and_slows(square):
    speeds = np.full(square.edge_count, 36.0)
    start, end = _node(square, 1), _node(square, 3)
    dry = travel.Router(square, travel.edge_seconds(square, speeds))
    closed = {e: 0.0 for e in range(square.edge_count) if square.name[e] == "Road 1-2"}
    wet = travel.Router(square, travel.edge_seconds(square, speeds, closed))

    assert dry.time(start, end) == 200
    assert wet.time(start, end) == 300
    assert {square.name[e] for e in wet.path(start, end)} == {"Road 1-4", "Road 4-3"}
    assert dry.path_coords(dry.path(start, end))[0] == (77.60, 12.90)


def test_unreachable_target_has_no_path(square):
    closed = {e: 0.0 for e in range(square.edge_count)}
    router = travel.Router(square, travel.edge_seconds(square, np.full(8, 36.0), closed))

    assert math.isinf(router.time(0, 2))
    assert router.path(0, 2) is None


def test_ward_residents_lose_access_when_roads_close(square):
    ring = [[77.599, 12.899], [77.612, 12.899], [77.612, 12.912], [77.599, 12.912]]
    ward = {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {"ward_no": 1, "population_in_study_area": 400}}  # fmt: skip
    hospital = {"id": "H01", "name": "West", "lon": 77.60, "lat": 12.90}
    graph = kg.build_knowledge_graph(square, [hospital], [], [ward], 40)
    nodes = [kg.hospital_road_node(graph, "H01")]
    speeds = np.full(square.edge_count, 36.0)
    cut = {e: 0.0 for e in range(square.edge_count) if square.name[e] in ("Road 1-2", "Road 1-4")}

    before = access.reachable_share(
        travel.Router(square, travel.edge_seconds(square, speeds)),
        access.ward_arrays(graph),
        nodes,
        600,
    )
    after = access.reachable_share(
        travel.Router(square, travel.edge_seconds(square, speeds, cut)),
        access.ward_arrays(graph),
        nodes,
        600,
    )

    assert access.residents_losing_access(graph, before, after) == {"ward:1": 300}
