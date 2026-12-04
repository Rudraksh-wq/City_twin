import numpy as np

from citycare.data.paths import load_config
from citycare.sim import catchment, surge, travel
from citycare.twin import knowledge as kg

SETTINGS = load_config("simulation")


def _load(id_, occupancy, lon=77.60):
    return surge.HospitalLoad(id_, id_, 12.90, lon, 200, occupancy, 4)


def test_flags_only_dry_hospital_pushed_over_by_rerouting():
    hospitals = [_load("busy", 0.9), _load("wet", 0.9, 77.65), _load("quiet", 0.2, 77.70)]

    outlooks = surge.assess(
        hospitals, np.array([2.5, 2.5, 2.5]), 60.0, 0.5, [(77.65, 12.90)], SETTINGS
    )

    assert [o.hidden_surge for o in outlooks] == [True, False, False]
    assert outlooks[1].dry is False
    assert outlooks[0].predicted > outlooks[0].predicted_without_rerouting


def test_no_surge_without_extra_catchment():
    (outlook,) = surge.assess([_load("a", 0.97)], np.array([1.0]), 60.0, 0.5, [], SETTINGS)

    assert outlook.hidden_surge is False


def test_cutting_a_road_moves_residents_to_the_other_hospital(square):
    ring = [[77.599, 12.899], [77.612, 12.899], [77.612, 12.912], [77.599, 12.912]]
    ward = {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {"ward_no": 1, "population_in_study_area": 400}}  # fmt: skip
    graph = kg.build_knowledge_graph(square, [], [], [ward], 40)
    nodes = [square.nearest_node(77.60, 12.90), square.nearest_node(77.61, 12.91)]
    speeds = np.full(square.edge_count, 36.0)
    # Every road touching the first hospital's junction is closed.
    cut = {e: 0.0 for e in range(square.edge_count)
           if nodes[0] in (square.edge_u[e], square.edge_v[e])}  # fmt: skip
    points = catchment.demand_points(graph)
    beds = np.array([100, 100])

    before = catchment.catchments(
        travel.Router(square, travel.edge_seconds(square, speeds)), nodes, beds, points, 10
    )
    after = catchment.catchments(
        travel.Router(square, travel.edge_seconds(square, speeds, cut)), nodes, beds, points, 10
    )

    assert before.sum() == 400
    assert surge.catchment_ratios(after, before)[1] > 1.2
