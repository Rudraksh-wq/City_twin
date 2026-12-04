from citycare.twin import knowledge as kg

HOSPITALS = [{"id": "H01", "name": "West", "lon": 77.60, "lat": 12.90},
             {"id": "H02", "name": "East", "lon": 77.61, "lat": 12.91}]  # fmt: skip
FLOOD = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [77.605, 12.90]},
          "properties": {"id": "f1", "name": "Underpass", "layer": "vulnerable"}}]  # fmt: skip
RING = [[77.599, 12.899], [77.612, 12.899], [77.612, 12.912], [77.599, 12.912], [77.599, 12.899]]
WARD_FIELDS = {"ward_no": 1, "ward_name": "W", "population_in_study_area": 400}
POLYGON = {"type": "Polygon", "coordinates": [RING]}
WARD = [{"type": "Feature", "geometry": POLYGON, "properties": WARD_FIELDS}]


def _graph(network):
    return kg.build_knowledge_graph(network, HOSPITALS, FLOOD, WARD, 40)


def test_flood_point_blocks_both_directions_of_its_road(square):
    (edges,) = kg.blocked_edges(_graph(square)).values()

    assert {square.name[e] for e in edges} == {"Road 1-2"}
    assert len(edges) == 2


def test_ward_depends_on_nearest_hospitals(square):
    graph = _graph(square)

    shares = sum(share for h in ("H01", "H02") for _, share in kg.wards_depending_on(graph, h))
    assert shares == 1.0
    assert kg.residents_depending_on(graph, "H01") + kg.residents_depending_on(graph, "H02") == 400


def test_ward_residents_spread_over_its_road_nodes(square):
    nodes = kg.road_nodes_of_ward(_graph(square), "ward:1")

    assert len(nodes) == 4
    assert sum(w for _, w in nodes) == 400


def test_hospital_snaps_to_road_node(square):
    node = kg.hospital_road_node(_graph(square), "H02")

    assert int(square.node_ids[node]) == 3
