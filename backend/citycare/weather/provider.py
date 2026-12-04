"""Where weather comes from: Open-Meteo, or a deterministic mock for tests and offline use."""

from datetime import datetime, timedelta, timezone
from typing import Protocol

import httpx

from citycare.data.paths import load_config
from citycare.weather.models import PointWeather, WeatherData

INDIA = timezone(timedelta(hours=5, minutes=30))


def india_now() -> datetime:
    return datetime.now(INDIA).replace(tzinfo=None)


class WeatherError(RuntimeError):
    pass


class WeatherProvider(Protocol):
    def fetch(self) -> WeatherData: ...


class OpenMeteoProvider:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self.config = load_config("weather")
        self._client = client or httpx.Client(timeout=self.config["timeout_seconds"])

    def fetch(self) -> WeatherData:
        points = self.config["points"]
        query = {
            "latitude": ",".join(str(p["lat"]) for p in points.values()),
            "longitude": ",".join(str(p["lon"]) for p in points.values()),
            "current": "temperature_2m,precipitation,rain,relative_humidity_2m,"
            "wind_speed_10m,weather_code",
            "hourly": "precipitation",
            "past_hours": 24,
            "forecast_hours": 48,
            "timezone": "Asia/Kolkata",
        }
        try:
            response = self._client.get(self.config["url"], params=query)
            response.raise_for_status()
            body = response.json()
            replies = body if isinstance(body, list) else [body]
            found = [
                PointWeather(
                    key=key,
                    name=point["name"],
                    temperature_c=reply["current"]["temperature_2m"],
                    rain_rate_mm=reply["current"]["precipitation"],
                    humidity_percent=reply["current"]["relative_humidity_2m"],
                    wind_kmh=reply["current"]["wind_speed_10m"],
                    weather_code=reply["current"]["weather_code"],
                    times=reply["hourly"]["time"],
                    precipitation_mm=[v or 0.0 for v in reply["hourly"]["precipitation"]],
                )
                for (key, point), reply in zip(points.items(), replies, strict=True)
            ]
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            raise WeatherError(f"weather request failed: {type(error).__name__}") from None
        return WeatherData(fetched_at=_minute(india_now()), source=self.config["source"],
                           points=found)  # fmt: skip


class MockWeatherProvider:
    """Steady rain of a chosen strength around the current hour."""

    def __init__(self, mm_per_hour: float = 0.0, now=india_now) -> None:
        self.mm_per_hour, self.now = mm_per_hour, now

    def fetch(self) -> WeatherData:
        now = self.now()
        first = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23)
        times = [_minute(first + timedelta(hours=i)) for i in range(72)]
        points = [
            PointWeather(
                key=key,
                name=p["name"],
                temperature_c=24.0,
                rain_rate_mm=self.mm_per_hour,
                humidity_percent=70,
                wind_kmh=8,
                weather_code=63 if self.mm_per_hour else 3,
                times=times,
                precipitation_mm=[self.mm_per_hour] * len(times),
            )  # fmt: skip
            for key, p in load_config("weather")["points"].items()
        ]
        return WeatherData(fetched_at=_minute(now), source="Mock weather (not real)",
                           points=points)  # fmt: skip


def _minute(moment: datetime) -> str:
    return moment.isoformat(timespec="minutes")
