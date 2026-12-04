"""BBMP flood layers: KML to GeoJSON."""

import xml.etree.ElementTree as ET
from pathlib import Path

from citycare.data.paths import in_study_area

KML = "{http://www.opengis.net/kml/2.2}"


def parse_kml_points(path: Path, layer: str) -> list[dict]:
    """One GeoJSON feature per point placemark."""
    features = []
    for placemark in ET.parse(path).getroot().iter(f"{KML}Placemark"):
        coordinates = placemark.findtext(f".//{KML}Point/{KML}coordinates")
        if not coordinates:
            continue
        lon, lat = (float(v) for v in coordinates.strip().split(",")[:2])
        fields = {d.get("name"): (d.text or "").strip() for d in placemark.iter(f"{KML}SimpleData")}
        name = fields.get("LocationName") or (placemark.findtext(f"{KML}name") or "").strip()
        object_id = fields.get("OBJECTID", str(len(features) + 1))
        ward = fields.get("WARDNO", "")
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {
                    "id": f"{layer}-{object_id}",
                    "name": " ".join(name.split()),
                    "layer": layer,
                    "ward_no": int(ward) if ward.isdigit() else None,
                    "in_study_area": in_study_area(lon, lat),
                    "data_label": "Real",
                },
            }
        )
    return features


def collection(features: list[dict]) -> dict:
    return {"type": "FeatureCollection", "features": features}
