"""Weather data as fetched and as shown."""

from typing import Literal

from pydantic import BaseModel

Mode = Literal["replay", "live"]
Preset = Literal["light", "heavy", "extreme", "storm_2022"]


class PointWeather(BaseModel):
    key: str
    name: str
    temperature_c: float
    rain_rate_mm: float
    humidity_percent: float
    wind_kmh: float
    weather_code: int
    times: list[str]  # hourly, Asia/Kolkata
    precipitation_mm: list[float]  # rain during the hour ending at each time


class WeatherData(BaseModel):
    fetched_at: str  # Asia/Kolkata, to the minute
    source: str
    points: list[PointWeather]


class WeatherView(BaseModel):
    mode: Mode
    available: bool
    stale: bool
    updated: str | None
    source: str
    label: str
    condition: str | None
    temperature_c: float | None
    rain_rate_mm: float | None
    humidity_percent: float | None
    wind_kmh: float | None
    last_24h_mm: float | None
    next_6h_mm: float | None
    next_24h_mm: float | None
    what_if: str | None
