"""Rain input for a run: which hours of which series map onto simulated time."""

import json
from dataclasses import dataclass

from citycare.data.paths import cache_path, load_config


@dataclass(frozen=True)
class Scenario:
    key: str
    label: str
    rain: dict[str, list[float]]  # point name to hourly mm
    hours: list[str]
    start_index: float  # rain hour shown at simulated time zero
    rain_hours_per_sim_hour: float
    duration_seconds: float | None  # None runs without an end (live mode)
    points: dict[str, dict] | None = None  # rain point locations, if not the replay ones
    caption: str = ""

    def rain_hour(self, sim_seconds: float) -> float:
        return self.start_index + sim_seconds / 3600 * self.rain_hours_per_sim_hour


def _caption(key: str) -> str:
    """The date and the reported rainfall total, with who reported it."""
    event = load_config("rain_calibration")["events"][key]
    return f"{event['label']}, {event['city_total_mm']:g} mm ({event['city_agency']})"


def replay(key: str) -> Scenario:
    spec = load_config("scenarios")[key]
    event = json.loads(cache_path("rainfall").read_text(encoding="utf-8"))[key]
    points = event["points"]
    hours = next(iter(points.values()))["time"]
    return Scenario(
        key=key,
        label=event["label"],
        rain={name: series["calibrated_mm"] for name, series in points.items()},
        hours=hours,
        start_index=float(hours.index(spec["rain_start"])),
        rain_hours_per_sim_hour=spec["rain_hours"] / (spec["duration_seconds"] / 3600),
        duration_seconds=float(spec["duration_seconds"]),
        caption=_caption(key),
    )
