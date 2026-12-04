"""Turn-by-turn instructions from road names and the change of bearing at each junction.

Pure functions over a list of road segments. No model writes any of this.
"""

import math
from dataclasses import dataclass
from typing import Literal

STRAIGHT_DEG = 25
SLIGHT_DEG = 50
SHARP_DEG = 130
U_TURN_DEG = 170
SAME_ROAD_TURN_DEG = 60  # on one road, only a turn this sharp is announced
NOW_M = 30

Kind = Literal[
    "depart", "straight", "slight_left", "slight_right", "left", "right",
    "sharp_left", "sharp_right", "u_turn", "roundabout", "arrive",
]  # fmt: skip

VERBS: dict[str, str] = {
    "slight_left": "Bear left onto",
    "slight_right": "Bear right onto",
    "left": "Turn left onto",
    "right": "Turn right onto",
    "sharp_left": "Turn sharp left onto",
    "sharp_right": "Turn sharp right onto",
    "u_turn": "Make a U-turn onto",
    "roundabout": "At the roundabout, leave onto",
}


@dataclass(frozen=True)
class Segment:
    name: str | None
    coords: list[tuple[float, float]]  # (lon, lat), in driving order
    length_m: float
    roundabout: bool = False
    junction_at_end: bool = True  # more than two roads meet where it ends


@dataclass(frozen=True)
class Maneuver:
    kind: Kind
    road: str | None
    at_m: float  # distance from the start of the route
    lon: float
    lat: float
    text: str


def bearing(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Degrees clockwise from north."""
    east = (b[0] - a[0]) * math.cos(math.radians((a[1] + b[1]) / 2))
    return math.degrees(math.atan2(east, b[1] - a[1])) % 360


def _end_bearing(coords: list, at_start: bool) -> float:
    """Bearing of the first or last stretch, skipping repeated points."""
    points = coords if at_start else coords[::-1]
    origin = points[0]
    other = next((p for p in points[1:] if p != origin), points[-1])
    return bearing(origin, other) if at_start else bearing(other, origin)


def turn_angle(before: list, after: list) -> float:
    """Change of heading between two segments: negative is left, in (-180, 180]."""
    change = (_end_bearing(after, True) - _end_bearing(before, False)) % 360
    return change - 360 if change > 180 else change


def classify(angle: float) -> Kind:
    size = abs(angle)
    side = "left" if angle < 0 else "right"
    if size < STRAIGHT_DEG:
        return "straight"
    if size < SLIGHT_DEG:
        return f"slight_{side}"
    if size < SHARP_DEG:
        return side
    if size < U_TURN_DEG:
        return f"sharp_{side}"
    return "u_turn"


def called(road: str | None) -> str:
    return road or "the unnamed road"


def wording(kind: Kind, road: str | None) -> str:
    if kind == "straight":
        return f"Continue onto {road}" if road else "Continue on the unnamed road"
    return f"{VERBS[kind]} {called(road)}"


def distance_text(metres: float) -> str:
    """How a distance ahead is said: nearest 10 m when close, 50 m further out, then km."""
    if metres < NOW_M:
        return "now"
    if metres < 300:
        return f"in {round(metres / 10) * 10:.0f} m"
    if metres < 975:
        return f"in {round(metres / 50) * 50:.0f} m"
    return f"in {metres / 1000:.1f} km"


def banner(maneuver: Maneuver, ahead_m: float) -> str:
    where = distance_text(ahead_m)
    if where == "now":
        return maneuver.text
    return f"{maneuver.text} {where}"


def _at(kind: Kind, road: str | None, at_m: float, point: tuple, text: str) -> Maneuver:
    return Maneuver(kind, road, round(at_m, 1), round(point[0], 5), round(point[1], 5), text)


def build(segments: list[Segment], destination: str) -> list[Maneuver]:
    if not segments:
        return []
    first = segments[0]
    found = [_at("depart", first.name, 0, first.coords[0], f"Start on {called(first.name)}")]
    along = 0.0
    for index in range(len(segments) - 1):
        here, after = segments[index], segments[index + 1]
        along += here.length_m
        point = after.coords[0]
        if after.roundabout:
            if not here.roundabout:
                leaving = next((s for s in segments[index + 1 :] if not s.roundabout), after)
                text = wording("roundabout", leaving.name)
                found.append(_at("roundabout", leaving.name, along, point, text))
            continue
        if here.roundabout:
            continue  # already announced on the way in
        angle = turn_angle(here.coords, after.coords)
        kind = classify(angle)
        renamed = (here.name or "") != (after.name or "")
        if kind == "u_turn":
            announce = True
        elif renamed:
            announce = kind != "straight" or here.junction_at_end
        else:
            announce = here.junction_at_end and abs(angle) >= SAME_ROAD_TURN_DEG
        if announce:
            found.append(_at(kind, after.name, along, point, wording(kind, after.name)))
    total = along + segments[-1].length_m
    found.append(_at("arrive", None, total, segments[-1].coords[-1], f"Arrive at {destination}"))
    return found
