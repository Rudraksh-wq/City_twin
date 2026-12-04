"""Hourly rainfall for the replay events, with calibration to reported totals."""

import json
from pathlib import Path

from citycare.config import ROOT
from citycare.data.paths import load_config


def parse_open_meteo(path: Path) -> dict:
    hourly = json.loads(path.read_text(encoding="utf-8"))["hourly"]
    values = [float(v or 0.0) for v in hourly["precipitation"]]
    if len(values) != len(hourly["time"]):
        raise ValueError(f"{path.name}: time and precipitation lengths differ")
    return {"time": hourly["time"], "precipitation_mm": values}


def peak_window_total(values: list[float], hours: int = 24) -> float:
    return max(sum(values[i : i + hours]) for i in range(max(1, len(values) - hours + 1)))


def calibration_factor(values: list[float], reported_total_mm: float) -> float:
    peak = peak_window_total(values)
    if peak <= 0:
        raise ValueError("Cannot calibrate a dry series to a non-zero total")
    return reported_total_mm / peak


def point_file(event: str, point: str) -> Path:
    if point == "bellandur":
        return ROOT / load_config("datasets")["rain_events"][event]["bellandur_file"]
    return ROOT / "data" / "raw" / f"rain_{event}_{point}.json"


def build_event(event: str) -> dict:
    """Raw and calibrated series for every point that has a file."""
    calibration = load_config("rain_calibration")["events"][event]
    points = {}
    for name in load_config("datasets")["rain_points"]:
        path = point_file(event, name)
        if not path.exists():
            continue
        series = parse_open_meteo(path)
        station = calibration["station_totals_mm"].get(name)
        reported = station or calibration["city_total_mm"]
        factor = calibration_factor(series["precipitation_mm"], reported)
        points[name] = {
            **series,
            "calibrated_mm": [round(v * factor, 3) for v in series["precipitation_mm"]],
            "factor": round(factor, 3),
            "reported_total_mm": reported,
            "reported_by": calibration["station_agency" if station else "city_agency"],
            "reanalysis_peak_24h_mm": round(peak_window_total(series["precipitation_mm"]), 1),
        }
    return {
        "label": calibration["label"],
        "data_label": "Real reanalysis (precipitation_mm); Estimated after scaling (calibrated_mm)",
        "points": points,
    }
