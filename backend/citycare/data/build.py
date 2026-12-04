"""Process raw downloads into data/cache/. Run with: uv run python -m citycare.data.build"""

import json
from pathlib import Path

from citycare.config import ROOT
from citycare.data import flood, hospitals, rainfall, wards
from citycare.data.paths import cache_path, load_config, raw_path

MERGED_COLUMNS = [
    "osm_id", "name", "lat", "lon", "category", "emergency", "osm_beds", "opencity_name",
]  # fmt: skip

WARD_COLUMNS = [
    "ward_no", "ward_name", "population_2011", "area_sq_km", "households_2011",
    "share_in_study_area", "population_in_study_area",
]  # fmt: skip


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def build_flood() -> None:
    points = flood.parse_kml_points(raw_path("flood_vulnerable"), "vulnerable")
    points += flood.parse_kml_points(raw_path("flood_prone"), "prone")
    _write_json(cache_path("flood_points"), flood.collection(points))
    low = flood.parse_kml_points(raw_path("low_lying"), "low_lying")
    _write_json(cache_path("low_lying"), flood.collection(low))


def build_wards() -> None:
    table = wards.load_ward_table(raw_path("ward_public_goods"))
    features = wards.join_wards(raw_path("wards_boundaries"), table)
    _write_json(cache_path("wards"), {"type": "FeatureCollection", "features": features})
    rows = [f["properties"] for f in features]
    hospitals.write_csv(cache_path("ward_population"), rows, WARD_COLUMNS)


def build_hospitals() -> None:
    records = hospitals.deduplicate(hospitals.load_osm(cache_path("hospitals_osm")))
    records = hospitals.match_opencity(records, raw_path("opencity_hospitals"))
    hospitals.write_csv(cache_path("hospitals_merged"), records, MERGED_COLUMNS)
    target = raw_path("hospitals_beds")
    if target.exists():
        print(f"kept existing {target.relative_to(ROOT)} (never overwritten)")
        return
    rows = hospitals.draft_beds(records, load_config("hospital_beds"))
    hospitals.write_csv(target, rows, hospitals.BED_COLUMNS)


def build_rainfall() -> None:
    events = load_config("datasets")["rain_events"]
    _write_json(cache_path("rainfall"), {name: rainfall.build_event(name) for name in events})


def main() -> None:
    for step in (build_flood, build_wards, build_hospitals, build_rainfall):
        step()
        print(f"done: {step.__name__}")


if __name__ == "__main__":
    main()
