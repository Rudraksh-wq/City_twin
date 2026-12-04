"""198-ward boundaries joined to the 2011 census table."""

import csv
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

from shapely.geometry import box, mapping, shape

from citycare.data.paths import study_area


def _number(text: str) -> float:
    return float(text.replace(",", "").strip())


def _key(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower().replace("ward", ""))


def load_ward_table(path: Path) -> dict[int, dict]:
    """Rows of the OpenCity ward-wise public goods file, keyed by ward number."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [r for r in csv.DictReader(handle) if r["Ward_No"].strip().isdigit()]
    return {
        int(r["Ward_No"]): {
            "ward_no": int(r["Ward_No"]),
            "ward_name": r["Ward Name"].strip(),
            "population_2011": int(_number(r["Population (2011)"])),
            "area_sq_km": _number(r["Area (sq km)"]),
            "households_2011": int(_number(r["Households # (Census 2011)"])),
        }
        for r in rows
    }


def join_wards(boundaries_path: Path, table: dict[int, dict]) -> list[dict]:
    """GeoJSON features with census fields. Fails loudly if numbering and names disagree."""
    boundaries = json.loads(boundaries_path.read_text(encoding="utf-8"))
    zone = box(*study_area())
    features = []
    for feature in boundaries["features"]:
        number = int(feature["properties"]["WARD_NO"])
        name = feature["properties"]["WARD_NAME"]
        if number not in table:
            raise ValueError(f"Ward {number} has a boundary but no census row")
        row = table[number]
        if SequenceMatcher(None, _key(name), _key(row["ward_name"])).ratio() < 0.75:
            raise ValueError(f"Ward {number} name differs: {name!r} vs {row['ward_name']!r}")
        polygon = shape(feature["geometry"])
        if not polygon.is_valid:
            polygon = polygon.buffer(0)
        share = polygon.intersection(zone).area / polygon.area
        features.append(
            {
                "type": "Feature",
                "geometry": mapping(polygon),
                "properties": {
                    **row,
                    "share_in_study_area": round(share, 4),
                    "population_in_study_area": round(row["population_2011"] * share),
                    "data_label": "Real (2011 census); study-area share is Estimated by area",
                },
            }
        )
    return sorted(features, key=lambda f: f["properties"]["ward_no"])
