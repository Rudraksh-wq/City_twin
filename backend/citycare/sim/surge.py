"""Hidden surges: dry hospitals that rerouted demand is predicted to push past capacity."""

from dataclasses import dataclass

import numpy as np

from citycare.data.hospitals import distance_m
from citycare.ml.load_forecaster import forecast
from citycare.sim.demand import arrivals_per_hour


@dataclass(frozen=True)
class HospitalLoad:
    id: str
    name: str
    lat: float
    lon: float
    total_beds: int
    occupancy: float
    access_routes: int


@dataclass(frozen=True)
class Outlook:
    hospital_id: str
    name: str
    catchment_ratio: float
    predicted: float
    predicted_without_rerouting: float
    dry: bool
    hidden_surge: bool


def assess(
    hospitals: list[HospitalLoad],
    ratios: np.ndarray,
    rain_3h_mm: float,
    closed_point_share: float,
    wet_points: list[tuple[float, float]],
    settings: dict,
) -> list[Outlook]:
    """`ratios` is current catchment over dry catchment; `wet_points` are (lon, lat)."""
    surge, demand = settings["surge"], settings["demand"]

    def row(h: HospitalLoad, ratio: float) -> dict:
        return {
            "occupancy": h.occupancy,
            "recent_arrivals_per_bed": arrivals_per_hour(1.0, ratio, rain_3h_mm, demand),
            "catchment_ratio": ratio,
            "rain_3h_mm": rain_3h_mm,
            "closed_point_share": closed_point_share,
            "access_routes": h.access_routes,
            "total_beds": h.total_beds,
        }

    ratios = np.clip(ratios, 0.0, surge["maximum_ratio"])
    with_reroute = forecast([row(h, float(r)) for h, r in zip(hospitals, ratios, strict=True)])
    without = forecast([row(h, 1.0) for h in hospitals])
    outlooks = []
    for h, ratio, predicted, base in zip(hospitals, ratios, with_reroute, without, strict=True):
        dry = all(
            distance_m(h.lat, h.lon, lat, lon) > surge["wet_distance_m"] for lon, lat in wet_points
        )
        flagged = (
            dry
            and ratio >= surge["minimum_ratio"]
            and predicted >= surge["capacity_flag"]
            and predicted > base
        )
        outlooks.append(
            Outlook(
                h.id,
                h.name,
                round(float(ratio), 3),
                round(predicted, 4),
                round(base, 4),
                dry,
                bool(flagged),
            )  # fmt: skip
        )
    return outlooks


def catchment_ratios(current: np.ndarray, dry: np.ndarray) -> np.ndarray:
    return np.divide(current, dry, out=np.ones_like(current), where=dry > 0)
