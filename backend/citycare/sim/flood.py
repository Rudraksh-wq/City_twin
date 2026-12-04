"""Rainfall to flood-point status to road effects. Pure functions; assumptions in flood.yaml."""

from enum import IntEnum

from citycare.data.hospitals import distance_m


class Status(IntEnum):
    NORMAL = 0
    WATCH = 1
    CLOSING = 2
    CLOSED = 3


def accumulation(hourly_mm: list[float], t_hours: float, window_hours: float) -> float:
    """Rain in (t - window, t], where value i fell evenly during hour [i, i + 1)."""
    start = max(0.0, t_hours - window_hours)
    end = min(float(len(hourly_mm)), t_hours)
    total = 0.0
    for hour in range(int(start), len(hourly_mm)):
        if hour >= end:
            break
        total += hourly_mm[hour] * (min(end, hour + 1) - max(start, hour))
    return total


def threshold_mm(point: dict, low_lying: list[tuple[float, float]], config: dict) -> float:
    """`point` has layer, lat, lon. `low_lying` is a list of (lon, lat)."""
    base = config["thresholds_mm"][point["layer"]]
    near = any(
        distance_m(point["lat"], point["lon"], lat, lon) <= config["low_lying_distance_m"]
        for lon, lat in low_lying
    )
    return base * config["low_lying_factor"] if near else float(base)


def next_status(previous: Status, rain_mm: float, threshold: float, config: dict) -> Status:
    """A closed point stays closed until the water has clearly drained (hysteresis)."""
    share = rain_mm / threshold
    if share >= 1.0 or (previous is Status.CLOSED and share >= config["reopen_share"]):
        return Status.CLOSED
    if share >= config["closing_share"]:
        return Status.CLOSING
    if share >= config["watch_share"]:
        return Status.WATCH
    return Status.NORMAL


def mm_to_close(rain_mm: float, threshold: float) -> float:
    return max(0.0, threshold - rain_mm)


def speed_factor(status: Status, config: dict) -> float:
    """Multiplier on speed; zero means impassable."""
    if status is Status.CLOSED:
        return 0.0
    if status is Status.NORMAL:
        return 1.0
    return config["speed_factor"][status.name.lower()]


def edge_factors(
    statuses: dict[str, Status], blocked: dict[str, list[int]], config: dict
) -> dict[int, float]:
    """Edges touched by any non-normal point; the worst point wins."""
    factors: dict[int, float] = {}
    for point, status in statuses.items():
        factor = speed_factor(status, config)
        if factor >= 1.0:
            continue
        for edge in blocked.get(point, []):
            factors[edge] = min(factor, factors.get(edge, 1.0))
    return factors
