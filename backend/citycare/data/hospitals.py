"""Merge OpenStreetMap and OpenCity hospital records and draft the editable bed list."""

import csv
import json
import math
import re
from difflib import SequenceMatcher
from pathlib import Path

from shapely.geometry import shape

# Checked in order: the first matching word decides the category.
CATEGORY_WORDS = [
    ("dental", ("dental", "dentist", "proteeth")),
    ("eye", ("eye", "vision", "optical", "netralaya")),
    ("alternative", ("ayur", "homeo", "siddha", "arya", "vaidya", "naadi", "wellness")),
    ("diagnostic", ("diagnostic", "pharmacy", "surgicals", "lab")),
    ("maternity", ("maternity", "cradle", "cloudnine", "cloud nine", "motherhood", "ovum")),
    ("children", ("rainbow", "child")),
    ("clinic", ("clinic", "physiotherapy", "opd", "screening")),
    ("hospital", ("hospital", "hopital", "institute", "nursing home", "trauma", "nimhans")),
]

BED_COLUMNS = [
    "hospital_id", "name", "lat", "lon", "include", "category", "total_beds", "icu_beds",
    "has_emergency", "bed_source", "status", "icu_source", "icu_status", "notes", "osm_id",
]  # fmt: skip


def categorise(name: str) -> str:
    lowered = name.lower()
    for category, words in CATEGORY_WORDS:
        if any(re.search(rf"\b{word}", lowered) for word in words):
            return category
    return "other"


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    scale = math.cos(math.radians((lat1 + lat2) / 2))
    return 111_320 * math.hypot(lat2 - lat1, (lon2 - lon1) * scale)


def _key(name: str) -> str:
    generic = r"\b(hospitals?|pvt|ltd|limited|private|bengaluru|bangalore)\b"
    stripped = re.sub(generic, " ", name.lower())
    return " ".join(re.sub(r"[^a-z0-9]", " ", stripped).split())


def similar(a: str, b: str) -> float:
    return SequenceMatcher(None, _key(a), _key(b)).ratio()


def load_osm(path: Path) -> list[dict]:
    records = []
    for feature in json.loads(path.read_text(encoding="utf-8"))["features"]:
        properties = feature["properties"]
        name = (properties.get("name") or "").strip()
        if not name:
            continue
        point = shape(feature["geometry"]).representative_point()
        beds = str(properties.get("beds") or "")
        records.append(
            {
                "osm_id": str(properties.get("id")),
                "name": name,
                "lat": round(point.y, 6),
                "lon": round(point.x, 6),
                "emergency": properties.get("emergency") or "unknown",
                "osm_beds": int(beds) if beds.isdigit() else None,
                "category": categorise(name),
            }
        )
    return records


def deduplicate(records: list[dict], max_m: float = 250, min_likeness: float = 0.8) -> list[dict]:
    """Collapse the same hospital mapped twice (for example as a node and a building)."""
    kept: list[dict] = []
    for record in sorted(records, key=lambda r: (r["emergency"] != "yes", r["osm_id"])):
        twin = None
        for other in kept:
            near = distance_m(other["lat"], other["lon"], record["lat"], record["lon"]) <= max_m
            if near and similar(other["name"], record["name"]) >= min_likeness:
                twin = other
                break
        if twin is None:
            kept.append({**record, "merged_osm_ids": [record["osm_id"]]})
            continue
        twin["merged_osm_ids"].append(record["osm_id"])
        twin["osm_beds"] = twin["osm_beds"] or record["osm_beds"]
    return sorted(kept, key=lambda r: r["name"].lower())


def match_opencity(records: list[dict], path: Path, min_likeness: float = 0.85) -> list[dict]:
    """The OpenCity file has no coordinates, so it can only be matched by name."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for record in records:
        best = max(rows, key=lambda r: similar(r["Name"], record["name"]), default=None)
        matched = best is not None and similar(best["Name"], record["name"]) >= min_likeness
        record["opencity_name"] = best["Name"] if matched else ""
    return records


def draft_beds(records: list[dict], picks: dict) -> list[dict]:
    """Rows for data/raw/hospitals_beds.csv from the curated picks in config/hospital_beds.yaml."""
    by_id = {osm_id: r for r in records for osm_id in r["merged_osm_ids"]}
    defaults = picks["estimates"]
    rows = []
    for index, pick in enumerate(picks["hospitals"], start=1):
        record = by_id.get(str(pick["osm_id"]))
        if record is None:
            raise ValueError(f"Curated hospital {pick['name']} has no OSM record {pick['osm_id']}")
        total = pick.get("total_beds", defaults[pick["size"]]["total_beds"])
        share = defaults["icu_share"]
        rows.append(
            {
                "hospital_id": f"H{index:02d}",
                "name": pick["name"],
                "lat": record["lat"],
                "lon": record["lon"],
                "include": pick.get("include", "yes"),
                "category": pick.get("category", record["category"]),
                "total_beds": total,
                "icu_beds": pick.get("icu_beds", max(1, round(total * share))),
                "has_emergency": record["emergency"],
                "bed_source": pick.get("bed_source", f"assumed for a {pick['size']} hospital"),
                "status": pick.get("status", "Estimated"),
                "icu_source": pick.get("icu_source", f"assumed {share:.0%} of total beds"),
                "icu_status": pick.get("icu_status", "Estimated"),
                "notes": pick.get("notes", ""),
                "osm_id": str(pick["osm_id"]),
            }
        )
    return rows


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows({c: row.get(c, "") for c in columns} for row in rows)


def load_beds(path: Path) -> list[dict]:
    """The confirmed (or draft) bed list, validated and typed."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    seen: set[str] = set()
    for row in rows:
        if row["hospital_id"] in seen:
            raise ValueError(f"Duplicate hospital_id {row['hospital_id']}")
        seen.add(row["hospital_id"])
        row["lat"], row["lon"] = float(row["lat"]), float(row["lon"])
        row["total_beds"], row["icu_beds"] = int(row["total_beds"]), int(row["icu_beds"])
        row["include"] = row["include"].strip().lower() == "yes"
        if not 0 <= row["icu_beds"] <= row["total_beds"]:
            raise ValueError(f"{row['name']}: ICU beds must be between 0 and total beds")
        if row["status"] not in ("Real", "Estimated"):
            raise ValueError(f"{row['name']}: status must be Real or Estimated")
    return rows
