import numpy as np
from conftest import make_graph

from citycare.data.paths import load_config
from citycare.sim import catchment, optimizer, travel
from citycare.twin import knowledge as kg
from citycare.twin.network import RoadNetwork
from citycare.twin.world import load_world


def _line():
    """Five junctions in a row, 1 km apart."""
    nodes = {i: (77.60 + 0.01 * i, 12.90) for i in range(5)}
    network = RoadNetwork(make_graph(nodes, [(i, i + 1, 1000) for i in range(4)]))
    router = travel.Router(network, travel.edge_seconds(network, np.full(8, 36.0)))
    return network, router, [network.nearest_node(*nodes[i]) for i in range(5)]


def test_two_ambulances_spread_out_to_cover_the_line():
    _, router, nodes = _line()

    plan = optimizer.recommend(
        router, [nodes[0], nodes[0]], nodes, np.array(nodes), np.ones(5), 100
    )

    assert plan.before.covered_share == 0.4
    assert plan.after.covered_share == 1.0
    assert plan.after.mean_minutes < plan.before.mean_minutes


def test_good_positions_are_left_alone():
    _, router, nodes = _line()

    plan = optimizer.recommend(
        router, [nodes[1], nodes[3]], nodes, np.array(nodes), np.ones(5), 100
    )

    assert plan.sites == (nodes[1], nodes[3])


def test_real_zone_coverage_improves_from_one_corner():
    world = load_world()
    speeds = travel.base_speeds_kmh(world.network, load_config("traffic_calibration"))
    router = travel.Router(world.network, travel.edge_seconds(world.network, speeds))
    hospitals = [kg.hospital_road_node(world.graph, h["id"]) for h in world.hospitals]
    demand, weights = catchment.demand_points(world.graph)
    sites = optimizer.candidate_sites(world.network, world.graph, hospitals)

    plan = optimizer.recommend(router, [hospitals[0]] * 6, sites, demand, weights, 480)

    assert plan.after.covered_share > plan.before.covered_share + 0.2
