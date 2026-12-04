"""Initial twin state: confirmed hospitals plus a Simulated fleet and occupancy."""

import json
import random

from citycare.data.hospitals import distance_m
from citycare.data.paths import cache_path, load_config
from citycare.twin.models import Ambulance, Hospital
from citycare.twin.repository import TwinRepository


class UnconfirmedHospitalList(RuntimeError):
    pass


def zone_fleet_size(wards: list[dict], calibration: dict) -> int:
    """City public fleet scaled by the study area's share of the 2011 population."""
    city = sum(w["population_2011"] for w in wards)
    zone = sum(w["population_in_study_area"] for w in wards)
    return max(1, round(calibration["public_fleet_city"] * zone / city))


def load_wards() -> list[dict]:
    data = json.loads(cache_path("wards").read_text(encoding="utf-8"))
    return [f["properties"] for f in data["features"]]


def spread_bases(hospitals: list[Hospital], count: int) -> list[Hospital]:
    """Farthest-point choice so starting bases cover the area; wraps if count is larger."""
    chosen = [max(hospitals, key=lambda h: h.total_beds)]
    while len(chosen) < min(count, len(hospitals)):
        rest = [h for h in hospitals if h not in chosen]
        chosen.append(
            max(rest, key=lambda h: min(distance_m(h.lat, h.lon, c.lat, c.lon) for c in chosen))
        )
    return [chosen[i % len(chosen)] for i in range(count)]


def build_hospital(row: dict, settings: dict, rng: random.Random, now: str) -> Hospital:
    def share(typical: float) -> float:
        return min(1.0, max(0.0, typical + rng.uniform(-settings["spread"], settings["spread"])))

    general = row["total_beds"] - row["icu_beds"]
    return Hospital(
        id=row["hospital_id"],
        name=row["name"],
        lat=row["lat"],
        lon=row["lon"],
        category=row["category"],
        total_beds=row["total_beds"],
        icu_beds=row["icu_beds"],
        occupied_beds=round(general * share(settings["general_start"])),
        occupied_icu=round(row["icu_beds"] * share(settings["icu_start"])),
        capacity_label=row["status"],
        capacity_source=row["bed_source"],
        capacity_updated_at=now,
    )


def seed(
    repository: TwinRepository,
    rows: list[dict],
    wards: list[dict],
    now: str,
    allow_unconfirmed: bool = False,
) -> None:
    """Replace the repository contents. `rows` come from hospitals.load_beds()."""
    settings = load_config("simulation")
    if not (settings["hospital_list_confirmed"] or allow_unconfirmed):
        raise UnconfirmedHospitalList(
            "Confirm data/raw/hospitals_beds.csv, then set hospital_list_confirmed "
            "in config/simulation.yaml"
        )
    rng = random.Random(settings["seed"])
    hospitals = [build_hospital(r, settings["occupancy"], rng, now) for r in rows if r["include"]]
    repository.clear()
    for hospital in hospitals:
        repository.save_hospital(hospital)
    size = zone_fleet_size(wards, load_config("ambulance_calibration"))
    for index, base in enumerate(spread_bases(hospitals, size), start=1):
        repository.save_ambulance(
            Ambulance(id=f"A{index:02d}", lat=base.lat, lon=base.lon, base_hospital_id=base.id)
        )
