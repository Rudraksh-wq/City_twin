"""D17: Kannada and English names from OpenStreetMap, used to place citizen reports."""

import json

from _common import force_flag, should_skip
from citycare.data.paths import cache_path, study_area


def main() -> None:
    force = force_flag(__doc__)
    target = cache_path("place_names")
    if should_skip(target, force):
        return
    import osmnx as ox

    found = ox.features_from_bbox(study_area(), tags={"name:kn": True})
    rows = []
    for (_, _), row in found.iterrows():
        point = row.geometry.representative_point()
        kind = next(
            (k for k in ("highway", "junction", "place", "amenity", "railway", "natural")
             if isinstance(row.get(k), str)),
            "other",
        )  # fmt: skip
        english = row.get("name:en") if isinstance(row.get("name:en"), str) else row.get("name")
        if isinstance(english, str) and isinstance(row.get("name:kn"), str):
            rows.append(
                {
                    "name": english,
                    "name_kn": row["name:kn"],
                    "kind": kind,
                    "lon": round(point.x, 6),
                    "lat": round(point.y, 6),
                }  # fmt: skip
            )
    rows.sort(key=lambda r: (r["name"], r["lon"], r["lat"]))
    target.write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"wrote {len(rows)} names")


if __name__ == "__main__":
    main()
