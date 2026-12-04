import json

import pytest

from citycare.data import flood, hospitals, rainfall, wards
from citycare.data.roads import load_road_graph, parse_speed_kmh

FIXTURES = __import__("pathlib").Path(__file__).parent / "fixtures"


def test_kml_points_keep_name_ward_and_zone_flag():
    near, far = flood.parse_kml_points(FIXTURES / "flood.kml", "vulnerable")

    assert near["properties"]["name"] == "Silk Board junction"
    assert near["properties"]["ward_no"] == 175
    assert near["properties"]["in_study_area"] is True
    assert far["properties"]["name"] == "Far away"
    assert far["properties"]["in_study_area"] is False


def _boundary(tmp_path, name):
    ring = [[77.58, 12.90], [77.60, 12.90], [77.60, 12.92], [77.58, 12.92], [77.58, 12.90]]
    feature = {
        "type": "Feature",
        "properties": {"WARD_NO": 150.0, "WARD_NAME": name},
        "geometry": {"type": "Polygon", "coordinates": [ring]},
    }
    path = tmp_path / "wards.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [feature]}))
    return path


TABLE = {150: {"ward_no": 150, "ward_name": "Bellanduru", "population_2011": 1000}}


def test_ward_join_estimates_population_inside_study_area(tmp_path):
    (ward,) = wards.join_wards(_boundary(tmp_path, "Bellanduru"), TABLE)

    assert ward["properties"]["share_in_study_area"] == pytest.approx(0.5, abs=0.001)
    assert ward["properties"]["population_in_study_area"] == 500


def test_ward_join_rejects_mismatched_numbering(tmp_path):
    with pytest.raises(ValueError, match="name differs"):
        wards.join_wards(_boundary(tmp_path, "Hosakerehalli"), TABLE)


def test_calibration_scales_peak_day_to_reported_total():
    series = [0.0] * 10 + [5.0, 15.0] + [0.0] * 36

    factor = rainfall.calibration_factor(series, 60.0)

    assert factor == pytest.approx(3.0)


def test_calibration_refuses_dry_series():
    with pytest.raises(ValueError):
        rainfall.calibration_factor([0.0] * 48, 60.0)


def _record(osm_id, name, lat, emergency="unknown"):
    return {"osm_id": osm_id, "name": name, "lat": lat, "lon": 77.6, "emergency": emergency,
            "osm_beds": None, "category": hospitals.categorise(name)}  # fmt: skip


def test_deduplicate_merges_same_hospital_nearby_only():
    records = [
        _record("1", "Sakra World Hospital", 12.9000),
        _record("2", "Sakra World", 12.9001, "yes"),
        _record("3", "Sakra World Hospital", 12.9500),
    ]

    merged = hospitals.deduplicate(records)

    assert len(merged) == 2
    assert next(r for r in merged if r["osm_id"] == "2")["merged_osm_ids"] == ["2", "1"]


@pytest.mark.parametrize(
    ("name", "category"),
    [("The Local Dentist", "dental"), ("Devi Eye Hospital", "eye"),
     ("Sakhi Hospital", "hospital"), ("Magnus Diagnostic Lab", "diagnostic")],
)  # fmt: skip
def test_categories(name, category):
    assert hospitals.categorise(name) == category


def test_draft_beds_labels_assumed_sizes_estimated(tmp_path):
    record = {**_record("9", "Small Hospital", 12.9), "merged_osm_ids": ["9"]}
    picks = {
        "estimates": {"icu_share": 0.1, "small": {"total_beds": 40}},
        "hospitals": [{"name": "Small Hospital", "osm_id": 9, "size": "small"}],
    }
    path = tmp_path / "beds.csv"

    hospitals.write_csv(path, hospitals.draft_beds([record], picks), hospitals.BED_COLUMNS)
    (row,) = hospitals.load_beds(path)

    assert (row["total_beds"], row["icu_beds"], row["status"]) == (40, 4, "Estimated")


def test_load_beds_rejects_more_icu_than_total(tmp_path):
    path = tmp_path / "beds.csv"
    row = {"hospital_id": "H01", "name": "X", "lat": 1, "lon": 2, "include": "yes",
           "total_beds": 5, "icu_beds": 9, "status": "Real"}  # fmt: skip
    hospitals.write_csv(path, [row], hospitals.BED_COLUMNS)

    with pytest.raises(ValueError, match="ICU"):
        hospitals.load_beds(path)


@pytest.mark.parametrize(
    ("text", "speed"), [("40", 40), ("['30', '50']", 30), ("20 mph", 32.19), ("walk", None)]
)
def test_parse_speed(text, speed):
    assert parse_speed_kmh(text) == (pytest.approx(speed, abs=0.01) if speed else None)


def test_road_loader_fills_missing_geometry(tmp_path):
    import networkx as nx

    graph = nx.MultiDiGraph()
    graph.add_node(1, x="77.1", y="12.1")
    graph.add_node(2, x="77.2", y="12.2")
    graph.add_edge(1, 2, length="10.5", highway="['primary', 'secondary']")
    nx.write_graphml(graph, tmp_path / "g.graphml")

    loaded = load_road_graph(tmp_path / "g.graphml")
    ((_, _, edge),) = loaded.edges(data=True)

    assert edge["coords"] == [(77.1, 12.1), (77.2, 12.2)]
    assert (edge["length"], edge["highway"]) == (10.5, "primary")
