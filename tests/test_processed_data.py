"""Checks on the committed processed files."""

import json

from citycare.data.hospitals import load_beds
from citycare.data.paths import cache_path, raw_path


def _features(key):
    return json.loads(cache_path(key).read_text(encoding="utf-8"))["features"]


def test_flood_layers_are_complete():
    assert len(_features("flood_points")) == 270
    assert len(_features("low_lying")) == 129


def test_all_wards_joined_with_city_population():
    features = _features("wards")

    assert len(features) == 198
    assert sum(f["properties"]["population_2011"] for f in features) == 8_443_675


def test_hospital_list_is_valid_and_labelled():
    rows = load_beds(raw_path("hospitals_beds"))

    assert len(rows) >= 15
    assert all(r["bed_source"].startswith("https://") for r in rows if r["status"] == "Real")


def test_calibrated_rain_matches_reported_totals():
    events = json.loads(cache_path("rainfall").read_text(encoding="utf-8"))
    bellandur = events["sept_2022"]["points"]["bellandur"]
    values = bellandur["calibrated_mm"]
    peak = max(sum(values[i : i + 24]) for i in range(25))

    assert abs(peak - 67.5) < 0.1
