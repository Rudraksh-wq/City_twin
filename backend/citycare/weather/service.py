"""Fetch, cache and turn weather into what the twin and the panel need."""

import contextlib
import logging
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import ValidationError

from citycare.config import ROOT, get_settings
from citycare.data.paths import load_config
from citycare.sim.scenario import Scenario, replay
from citycare.weather.models import Mode, Preset, WeatherData, WeatherView
from citycare.weather.provider import (
    MockWeatherProvider,
    OpenMeteoProvider,
    WeatherError,
    WeatherProvider,
    india_now,
)

log = logging.getLogger(__name__)

CACHE = ROOT / "data" / "cache" / "weather_live.json"
CONDITIONS = (
    (0, "Clear sky"), (3, "Cloudy"), (48, "Fog"), (57, "Drizzle"), (65, "Rain"),
    (67, "Freezing rain"), (77, "Snow"), (82, "Rain showers"), (86, "Snow showers"),
    (99, "Thunderstorm"),
)  # fmt: skip


def condition(code: int) -> str:
    return next((name for upper, name in CONDITIONS if code <= upper), "Unknown")


def default_provider() -> WeatherProvider:
    return (
        MockWeatherProvider() if get_settings().weather_provider == "mock" else OpenMeteoProvider()
    )


class WeatherService:
    def __init__(self, provider: WeatherProvider | None = None, cache: Path = CACHE,
                 now=india_now) -> None:  # fmt: skip
        self.provider = provider or default_provider()
        self.cache, self.now = cache, now
        self.config = load_config("weather")
        self.failed = False
        self.data: WeatherData | None = None
        with contextlib.suppress(OSError, ValidationError):
            self.data = WeatherData.model_validate_json(cache.read_text(encoding="utf-8"))

    def refresh(self) -> bool:
        try:
            data = self.provider.fetch()
        except WeatherError as error:
            log.warning("%s", error)
            self.failed = True
            return False
        self.data, self.failed = data, False
        self.cache.parent.mkdir(parents=True, exist_ok=True)
        self.cache.write_text(data.model_dump_json(), encoding="utf-8")
        return True

    @property
    def stale(self) -> bool:
        if self.data is None:
            return False
        age = self.now() - datetime.fromisoformat(self.data.fetched_at)
        return self.failed or age > timedelta(seconds=2 * self.config["refresh_seconds"])

    def scenario(self, sim_seconds: float = 0.0) -> Scenario:
        """The rain input for live mode: the clock follows real time."""
        if self.data is None:
            raise WeatherError("No weather data yet. Check the connection and try again.")
        times = self.data.points[0].times
        hours = times[:-1]
        elapsed = (self.now() - datetime.fromisoformat(hours[0])).total_seconds() / 3600
        elapsed = min(max(elapsed, 0.0), float(len(hours)))
        return Scenario(
            key="live",
            label="Live weather",
            caption="Live weather",
            # A value reported at an hour fell during the hour before it.
            rain={p.key: p.precipitation_mm[1:] for p in self.data.points},
            hours=hours,
            start_index=elapsed - sim_seconds / 3600,
            rain_hours_per_sim_hour=1.0,
            duration_seconds=None,
            points=self.config["points"],
        )

    def storm_extra(self, stations: dict[str, dict], window_hours: int) -> dict[str, float]:
        """The wettest flood window of the 2022 storm, for each of the given rain points."""
        storm = replay("sept_2022")
        known = load_config("datasets")["rain_points"]
        extra = {}
        for key, place in stations.items():
            nearest = min(
                storm.rain,
                key=lambda s: (
                    (known[s]["lat"] - place["lat"]) ** 2 + (known[s]["lon"] - place["lon"]) ** 2
                ),
            )
            series = storm.rain[nearest]
            extra[key] = max(sum(series[i : i + window_hours]) for i in range(len(series)))
        return extra

    def preset_mm(self, preset: Preset) -> float:
        return self.config["what_if_mm_per_hour"][preset]

    def view(self, mode: Mode, what_if: str | None) -> WeatherView:
        label = "Simulated (what-if)" if what_if else "Real (live weather)"
        empty = dict.fromkeys(
            (
                "updated",
                "condition",
                "temperature_c",
                "rain_rate_mm",
                "humidity_percent",
                "wind_kmh",
                "last_24h_mm",
                "next_6h_mm",
                "next_24h_mm",
            )  # fmt: skip
        )
        if self.data is None:
            return WeatherView(mode=mode, available=False, stale=False,
                               source=self.config["source"], label=label, what_if=what_if,
                               **empty)  # fmt: skip
        points = self.data.points
        centre = next((p for p in points if p.key == "centre"), points[0])
        now = self.now().isoformat(timespec="minutes")
        past = sum(t <= now for t in centre.times)

        def total(first: int, last: int) -> float:
            sums = [sum(p.precipitation_mm[max(first, 0) : last]) for p in points]
            return round(sum(sums) / len(sums), 1)

        return WeatherView(
            mode=mode, available=True, stale=self.stale, updated=self.data.fetched_at,
            source=self.data.source, label=label, what_if=what_if,
            condition=condition(centre.weather_code), temperature_c=centre.temperature_c,
            rain_rate_mm=centre.rain_rate_mm, humidity_percent=centre.humidity_percent,
            wind_kmh=centre.wind_kmh, last_24h_mm=total(past - 24, past),
            next_6h_mm=total(past, past + 6), next_24h_mm=total(past, past + 24),
        )  # fmt: skip
