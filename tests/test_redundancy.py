from conftest import make_graph

from citycare.data.paths import load_config
from citycare.sim.redundancy import access_score
from citycare.twin import knowledge as kg
from citycare.twin.network import RoadNetwork
from citycare.twin.world import load_world

CONFIG = {"approach_radius_m": 1500, "gate_radius_m": 150, "fragile_at_or_below": 2}


def _star(arms):
    """A hospital junction (0) with `arms` separate roads leading out about 2.2 km."""
    ends = [(77.62, 12.90), (77.58, 12.90), (77.60, 12.92), (77.60, 12.88)][:arms]
    nodes = {0: (77.60, 12.90), **{i + 1: p for i, p in enumerate(ends)}}
    return RoadNetwork(make_graph(nodes, [(i + 1, 0, 2200) for i in range(arms)]))


def _hospital(network):
    return network.nearest_node(77.60, 12.90)


def test_counts_independent_routes_and_flags_fragile():
    for arms, fragile in ((2, True), (3, False)):
        network = _star(arms)
        score = access_score(network, _hospital(network), CONFIG)

        assert (score.routes, score.fragile) == (arms, fragile)
        assert len(score.critical_edges) == arms


def test_closing_a_road_removes_a_route():
    network = _star(3)
    node = _hospital(network)
    first = access_score(network, node, CONFIG).critical_edges[0]

    assert access_score(network, node, CONFIG, frozenset({first})).routes == 2


def test_shared_bottleneck_counts_once():
    nodes = {0: (77.60, 12.90), 1: (77.605, 12.90), 2: (77.62, 12.90), 3: (77.62, 12.905)}
    network = RoadNetwork(make_graph(nodes, [(0, 1, 500), (1, 2, 1700), (1, 3, 1800)]))

    score = access_score(network, _hospital(network), CONFIG)

    assert score.routes == 1
    assert {network.name[e] for e in score.critical_edges} == {"Road 0-1"}


def test_every_real_hospital_gets_a_score():
    world = load_world()
    config = load_config("redundancy")

    scores = [
        access_score(world.network, kg.hospital_road_node(world.graph, h["id"]), config)
        for h in world.hospitals
    ]

    assert all(s.routes > 0 for s in scores)
