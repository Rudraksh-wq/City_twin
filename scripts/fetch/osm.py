"""D1 and D2: roads and hospitals from OpenStreetMap. Run with: uv run --group fetch"""

from _common import force_flag, should_skip
from citycare.data.paths import cache_path, study_area


def main() -> None:
    force = force_flag(__doc__)
    roads, hospitals = cache_path("roads"), cache_path("hospitals_osm")
    need_roads = not should_skip(roads, force)
    need_hospitals = not should_skip(hospitals, force)
    if not (need_roads or need_hospitals):
        return
    import osmnx as ox

    if need_roads:
        ox.save_graphml(ox.graph_from_bbox(study_area(), network_type="drive"), roads)
    if need_hospitals:
        tags = {"amenity": "hospital", "healthcare": "hospital"}
        found = ox.features_from_bbox(study_area(), tags=tags)
        optional = [c for c in ("emergency", "beds", "operator") if c in found.columns]
        found[["name", "geometry", *optional]].to_file(hospitals, driver="GeoJSON")


if __name__ == "__main__":
    main()
