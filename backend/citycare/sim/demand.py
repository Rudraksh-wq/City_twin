"""Hospital admissions and discharges. Shared by the forecaster's data and the live engine."""

import numpy as np


def arrivals_per_hour(
    beds: np.ndarray | float,
    catchment_ratio: np.ndarray | float,
    rain_mm: np.ndarray | float,
    config: dict,
) -> np.ndarray | float:
    """Expected admissions. At ratio 1 and no rain they balance discharges at typical occupancy."""
    normal = beds * config["typical_occupancy"] / config["average_stay_hours"]
    return normal * catchment_ratio * (1.0 + config["rain_uplift_at_50mm"] * rain_mm / 50.0)


def discharge_probability(hours: float, config: dict) -> float:
    return float(1.0 - np.exp(-hours / config["average_stay_hours"]))
