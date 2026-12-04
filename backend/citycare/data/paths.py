"""Dataset locations, read from config/datasets.yaml."""

from functools import lru_cache
from pathlib import Path

import yaml

from citycare.config import ROOT


@lru_cache
def load_config(name: str) -> dict:
    return yaml.safe_load((ROOT / "config" / f"{name}.yaml").read_text(encoding="utf-8"))


def raw_path(key: str) -> Path:
    return ROOT / load_config("datasets")["raw"][key]


def cache_path(key: str) -> Path:
    return ROOT / load_config("datasets")["cache"][key]


def study_area() -> tuple[float, float, float, float]:
    """West, south, east, north in degrees."""
    box = load_config("datasets")["study_area"]
    return box["west"], box["south"], box["east"], box["north"]


def in_study_area(lon: float, lat: float) -> bool:
    west, south, east, north = study_area()
    return west <= lon <= east and south <= lat <= north
