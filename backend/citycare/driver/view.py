"""What one ambulance's driver needs to see.

Nothing here runs inside the simulation. A route and its instructions are worked out once, when
the route changes; each tick only reads a position along it. Travel times come from the
shortest-path trees the engine already keeps for every hospital.
"""

from dataclasses import asdict

import numpy as np

from citycare.data.paths import in_study_area, load_config
from citycare.driver import instructions
from citycare.driver.ranking import Option, recommend
from citycare.sim import travel
from citycare.sim.engine import Engine
from citycare.sim.flood import Status
from citycare.sim.state import AmbulanceState

CONFIG = load_config("driver")
SPEED_LIMIT = "Speed limit (OpenStreetMap)"
CALIBRATED = "Estimated speed"
STEP_NAMES = {
    "available": "available",
    "to_patient": "en route to patient",
    "patient_on_board": "patient on board",
    "to_hospital": "en route to hospital",
    "arrived": "arrived at hospital",
    "handed_over": "patient handed over",
}
MAX_REPORTED_LINES = 40


class StepNotAllowed(ValueError):
    pass


# Crew actions


def allowed_steps(ambulance: AmbulanceState) -> list[str]:
    """The buttons that make sense for what the ambulance is doing now."""
    status, reported = ambulance.status, ambulance.reported
    if status in ("idle", "repositioning"):
        return ["available"] if reported == "handed_over" else []
    if status == "to_incident":
        return [] if reported == "to_patient" else ["to_patient"]
    if status == "on_scene":
        return ["patient_on_board"]
    if status == "to_hospital":
        return [] if reported == "to_hospital" else ["to_hospital"]
    if status == "handover":
        return ["handed_over"] if reported == "arrived" else ["arrived"]
    return []


def press(engine: Engine, unit: str, step: str) -> None:
    ambulance = engine.ambulances[unit]
    if step not in allowed_steps(ambulance):
        raise StepNotAllowed(f"{STEP_NAMES[step].capitalize()} is not the next step for {unit}")
    ambulance.crewed = True
    if step == "patient_on_board":
        engine.leave_scene(ambulance)
    elif step == "handed_over":
        engine.release_patient(ambulance)
    ambulance.reported = step
    engine.log("crew", f"{unit} crew: {STEP_NAMES[step]}", ambulance=unit)


def accept(engine: Engine, unit: str, hospital_id: str) -> None:
    ambulance = engine.ambulances[unit]
    if ambulance.call is None or ambulance.status == "handover":
        raise StepNotAllowed(f"{unit} has no patient to take anywhere")
    ambulance.crewed = True
    engine.choose_destination(ambulance, hospital_id)
    name = engine.hospitals[hospital_id].name
    engine.log("crew", f"{unit} crew accepted {name}", ambulance=unit, hospital=hospital_id)


def flood_ahead(engine: Engine, unit: str) -> list:
    """A what-if: water over a road further along this route. Returns the closed lines.

    Only a stretch with another way round is chosen, so the ambulance can still get there.
    """
    ambulance = engine.ambulances[unit]
    if not ambulance.moving:
        raise StepNotAllowed(f"{unit} is not driving anywhere")
    network = engine.world.network
    ahead = ambulance.path[ambulance.leg + 1 :]
    reached = np.cumsum(network.length_m[ahead]) if ahead else np.zeros(0)
    far = [e for e, at in zip(ahead, reached, strict=True) if at >= CONFIG["flood_ahead_m"]]
    near = [e for e in ahead if e not in far][::-1]
    start = int(network.edge_v[ambulance.path[ambulance.leg]])
    for edge in (far + near)[: CONFIG["flood_ahead_tries"]]:
        u, v = network.edge_u[edge], network.edge_v[edge]
        back = np.flatnonzero((network.edge_u == v) & (network.edge_v == u))
        closed = [edge, *(int(e) for e in back)]
        seconds = engine.router.seconds.copy()
        seconds[closed] = np.inf
        if travel.Router(network, seconds).path(start, ambulance.target_node):
            name = network.name[edge] or "an unnamed road"
            engine.close_road(closed, "simulated what-if from the driver view", name)
            return _lines(engine, [edge])
    raise StepNotAllowed("No road further along this route has another way round")


# Route geometry


def closure_name(engine: Engine, edge: int) -> str:
    for key, edges in engine.blocked.items():
        if edge in edges and engine.status[key] is Status.CLOSED:
            return engine.flood_points[key]["name"]
    return engine.world.network.name[edge] or "an unnamed road"


def _seconds(engine: Engine, edges: list[int]) -> np.ndarray:
    seconds = engine.router.seconds[edges]
    # A stretch that closed after the ambulance entered it is still finished, slowly.
    return np.where(np.isfinite(seconds), seconds, 2 * engine.dry_seconds[edges])


def _degree(engine: Engine) -> np.ndarray:
    if not hasattr(engine.world.network, "_degree"):
        network = engine.world.network
        pairs = np.unique(
            np.sort(np.stack([network.edge_u, network.edge_v], axis=1), axis=1), axis=0
        )
        network._degree = np.bincount(pairs.ravel(), minlength=network.node_count)
    return engine.world.network._degree


class Route:
    """Everything about a path that does not change while it is being driven."""

    def __init__(self, engine: Engine, edges: list[int], destination: str) -> None:
        network, degree = engine.world.network, _degree(engine)
        self.edges = list(edges)
        self.lengths = network.length_m[self.edges] if self.edges else np.zeros(0)
        self.before = np.concatenate([[0.0], np.cumsum(self.lengths)])
        segments = [
            instructions.Segment(
                network.name[e],
                [(float(x), float(y)) for x, y in network.coords[e]],
                float(network.length_m[e]),
                network.roundabout[e],
                bool(degree[network.edge_v[e]] > 2),
            )
            for e in self.edges
        ]
        self.maneuvers = instructions.build(segments, destination)
        self.line = [[round(x, 5), round(y, 5)] for x, y in engine.router.path_coords(self.edges)]

    @property
    def total_m(self) -> float:
        return float(self.before[-1])


def hazards(engine: Engine, route: Route, leg: int) -> list[dict]:
    """Water on the road ahead that has not closed it."""
    found: dict[str, dict] = {}
    watched = {
        edge: key
        for key, edges in engine.blocked.items()
        if engine.status[key] in (Status.WATCH, Status.CLOSING)
        for edge in edges
    }
    for index in range(leg, len(route.edges)):
        edge = route.edges[index]
        key = watched.get(edge)
        slowed = 0 < engine.factors.get(edge, 1.0) < 1
        if key is None and not slowed:
            continue
        name = engine.flood_points[key]["name"] if key else closure_name(engine, edge)
        kind = "slow" if slowed else engine.status[key].name.lower()
        found.setdefault(
            name, {"name": name, "kind": kind, "at_m": round(float(route.before[index]))}
        )
    return list(found.values())[:6]


# Hospitals


def hospitals(
    engine: Engine, node: int, lead_s: float, kind: str | None
) -> tuple[list, str | None, str]:
    """The nearest hospitals by flood-aware time, the recommended one and why."""
    accepts = engine.config["call_types"][kind]["accepts"] if kind else None
    surging = {
        o.hospital_id for o in engine.outlooks
        if o.hidden_surge or o.predicted >= CONFIG["bed_threshold"]
    }  # fmt: skip
    timed = []
    for h in engine.hospitals.values():
        seconds = float(engine.router.tree(h.node, towards=True)[0][node])
        if np.isfinite(seconds):
            timed.append((seconds + lead_s, h))
    timed.sort(key=lambda pair: (pair[0], pair[1].id))
    options, paths = [], {}
    for seconds, h in timed:
        dry = engine.dry_router.path(node, h.node) or []
        shut = next((e for e in dry if engine.factors.get(e) == 0), None)
        options.append(
            Option(
                h.id,
                seconds,
                h.occupancy,
                h.icu_occupancy if h.icu_beds else None,
                accepts is None or h.category in accepts,
                h.id in surging,
                None if shut is None else closure_name(engine, shut),
            )
        )
        paths[h.id] = h
    chosen, reason = recommend(options, CONFIG)
    shown = options[: CONFIG["hospitals_shown"]]
    if chosen and all(o.id != chosen for o in shown):
        shown = [*shown[:-1], next(o for o in options if o.id == chosen)]
    rows = []
    for option in shown:
        h = paths[option.id]
        path = engine.router.path(node, h.node) or []
        share = h.occupancy
        flags = []
        if option.surge:
            flags.append("Filling from rerouted demand")
        if h.access_routes <= CONFIG["fragile_routes"]:
            flags.append("Few road approaches")
        if not option.suitable:
            flags.append("Not the usual kind for this patient")
        rows.append(
            {
                "id": h.id,
                "name": h.name,
                "eta_s": round(option.eta_s),
                "distance_m": round(float(engine.world.network.length_m[path].sum())),
                "occupancy": round(share, 3),
                "icu_occupancy": None if option.icu_share is None else round(option.icu_share, 3),
                "level": "critical" if share > 0.9 else "warning" if share >= 0.8 else "normal",
                "flags": flags,
            }
        )
    return rows, chosen, reason


# One ambulance


def _destination(engine: Engine, ambulance: AmbulanceState) -> dict:
    status = ambulance.status
    if status in ("to_incident", "on_scene") and ambulance.call:
        ward = engine.world.graph.node(ambulance.call.ward)["ward_name"]
        return {"kind": "patient", "name": f"the patient in {ward}", "hospital_id": None}
    if status in ("to_hospital", "handover") and ambulance.destination_id:
        hospital = engine.hospitals[ambulance.destination_id]
        return {"kind": "hospital", "name": hospital.name, "hospital_id": hospital.id}
    if status == "repositioning":
        return {"kind": "waiting_point", "name": "the waiting point", "hospital_id": None}
    return {"kind": "none", "name": "", "hospital_id": None}


def _card(engine: Engine, ambulance: AmbulanceState, destination: dict, eta_s: float) -> dict:
    """One plain sentence about what to do now, from fixed templates."""
    minutes = max(1, round(eta_s / 60))
    status, name = ambulance.status, destination["name"]
    if status == "to_incident":
        return {"title": f"Go to {name}", "detail": f"ETA {minutes} min"}
    if status == "on_scene":
        return {"title": f"Load {name}", "detail": "Press Patient on board when you leave"}
    if status == "to_hospital" and destination["kind"] == "hospital":
        alerted = engine.plan is not None
        detail = (
            "Hospital has been pre-alerted (simulated draft)" if alerted
            else "No pre-alert draft until the dispatcher approves a plan"
        )  # fmt: skip
        return {"title": f"Take the patient to {name}, ETA {minutes} min", "detail": detail}
    if status == "to_hospital":
        return {"title": "No hospital can be reached", "detail": "Wait for the dispatcher"}
    if status == "handover":
        return {"title": "Hand over at the emergency entrance", "detail": name}
    if status == "repositioning":
        return {"title": "Return to the waiting point", "detail": f"ETA {minutes} min"}
    return {"title": "Wait for a call", "detail": "You are available"}


class UnitTracker:
    """Follows one ambulance and remembers what its driver views were last told.

    The full view is rebuilt only when something it shows may have changed. In between, a tick
    costs one position lookup.
    """

    def __init__(self, unit: str) -> None:
        self.unit = unit
        self.route: Route | None = None
        self._router = None
        self._status = ""
        self._leg = 0
        self._eta: tuple[float, float] | None = None  # (seconds left, simulated time)
        self._alert: tuple[dict, float] | None = None
        self._hospitals: tuple[list, str | None, str] = ([], None, "")
        self._hospitals_tick = -10_000
        self._signature: tuple = ()

    def _follow(
        self, engine: Engine, ambulance: AmbulanceState, name: str
    ) -> tuple[bool, int | None]:
        """Rebuild the route if it changed. Returns that, and the edge that closed ahead if one
        forced a new way (arriving or being sent elsewhere does not count)."""
        edges = ambulance.path if ambulance.moving else []
        held = self.route.edges if self.route else []
        if edges == held and engine.router is self._router and ambulance.status == self._status:
            return False, None
        shut = None
        if edges and ambulance.status == self._status and engine.router is not self._router:
            shut = next(
                (e for e in held[self._leg :]
                 if e not in edges and not np.isfinite(engine.router.seconds[e])),
                None,
            )  # fmt: skip
        rebuilt = self.route is None or edges != held or ambulance.status != self._status
        if rebuilt:
            self.route = Route(engine, edges, name)
        self._router, self._status = engine.router, ambulance.status
        return True, shut

    def _drive(self, engine: Engine, ambulance: AmbulanceState) -> dict:
        network, route = engine.world.network, self.route
        lon, lat, _ = engine.position(ambulance)
        moving = ambulance.moving and route and route.edges
        along = remaining = eta = heading = distance = 0.0
        index, banner, road, speed, label = None, "", None, None, ""
        if moving:
            leg, edge = ambulance.leg, ambulance.path[ambulance.leg]
            along = float(route.before[leg] + ambulance.fraction * route.lengths[leg])
            remaining = route.total_m - along
            seconds = _seconds(engine, route.edges[leg:])
            eta = float(seconds.sum() - ambulance.fraction * seconds[0])
            coords = [(float(x), float(y)) for x, y in network.coords[edge]]
            heading = _heading(coords, ambulance.fraction)
            ahead = [(i, m) for i, m in enumerate(route.maneuvers) if m.at_m > along + 1]
            if ahead:
                index, maneuver = ahead[0]
                distance = maneuver.at_m - along
                banner = instructions.banner(maneuver, distance)
            road = network.name[edge]
            limit = network.maxspeed_kmh[edge]
            speed = round(float(limit or engine.speeds[edge]))
            label = SPEED_LIMIT if limit else CALIBRATED
            self._eta = (eta, engine.time_s)
        else:
            self._eta = None
        return {
            "lon": round(lon, 5),
            "lat": round(lat, 5),
            "heading": round(heading, 1),
            "along_m": round(along),
            "remaining_m": round(remaining),
            "eta_s": round(eta),
            "arrival_clock": engine.clock_at(engine.time_s + eta) if moving else None,
            "next_index": index,
            "next_distance_m": round(distance),
            "banner": banner,
            "road": road,
            "speed_kmh": speed,
            "speed_label": label,
        }

    def update(self, engine: Engine, request: dict | None = None) -> tuple[dict | None, dict]:
        """(the full view when it may have changed, this tick's position)."""
        ambulance = engine.ambulances[self.unit]
        destination = _destination(engine, ambulance)
        before = self._eta
        changed, shut = self._follow(engine, ambulance, destination["name"] or "the destination")
        drive = self._drive(engine, ambulance)
        self._leg = ambulance.leg if ambulance.moving else 0
        if shut is not None and before and drive["next_index"] is not None:
            extra = (drive["eta_s"] - (before[0] - (engine.time_s - before[1]))) / 60
            text = f"Road closed ahead: {closure_name(engine, shut)}. Rerouting."
            alert = {"text": text, "extra_minutes": round(max(extra, 0.0), 1)}
            self._alert = (alert, engine.time_s + CONFIG["alert_seconds"])
        if self._alert and engine.time_s > self._alert[1]:
            self._alert = None
        signature = (
            ambulance.status, ambulance.reported, destination["hospital_id"],
            round(drive["eta_s"] / 60), engine.ticks // CONFIG["hospital_refresh_ticks"],
            request and (request["id"], request["status"]), self._alert and self._alert[1],
        )  # fmt: skip
        if not changed and signature == self._signature:
            return None, drive
        self._signature = signature
        due = engine.ticks - self._hospitals_tick >= CONFIG["hospital_refresh_ticks"]
        # After a closure, wait for the engine to finish its trees rather than computing them here.
        if (changed or due or not self._hospitals[0]) and not (
            engine.analysing and self._hospitals[0]
        ):
            kind = ambulance.call.kind if ambulance.call else None
            lead = engine._lead_seconds(ambulance)
            self._hospitals = hospitals(engine, engine._start_node(ambulance), lead, kind)
            self._hospitals_tick = engine.ticks
        return self.view(engine, ambulance, destination, drive, request), drive

    def view(self, engine, ambulance, destination, drive, request) -> dict:
        route = self.route
        rows, recommended, reason = self._hospitals
        return {
            "unit": self.unit,
            "status": ambulance.status,
            "reported": ambulance.reported,
            "allowed": allowed_steps(ambulance),
            "card": _card(engine, ambulance, destination, drive["eta_s"]),
            "destination": destination,
            "route": route.line,
            "instructions": [asdict(m) for m in route.maneuvers],
            "total_m": round(route.total_m),
            "hazards": hazards(engine, route, min(ambulance.leg, len(route.edges))),
            "hospitals": rows,
            "recommended_id": recommended,
            "reason": reason,
            "needs_hospital": ambulance.call is not None and ambulance.status != "handover",
            "alert": self._alert[0] if self._alert else None,
            "request": request,
            **_water(engine),
        }


def _water(engine: Engine) -> dict:
    return {
        "closed": sorted(k for k, s in engine.status.items() if s is Status.CLOSED),
        "closing": sorted(k for k, s in engine.status.items() if s is Status.CLOSING),
        "reported_lines": _reported_lines(engine),
    }


def _heading(coords: list, fraction: float) -> float:
    if len(coords) < 2:
        return 0.0
    steps = np.hypot(*np.diff(np.asarray(coords), axis=0).T)
    reached = np.cumsum(steps)
    index = int(np.searchsorted(reached, fraction * reached[-1], side="left"))
    index = min(index, len(coords) - 2)
    return instructions.bearing(coords[index], coords[index + 1])


def _lines(engine: Engine, edges: list[int]) -> list:
    coords = engine.world.network.coords
    return [[[round(float(x), 5), round(float(y), 5)] for x, y in coords[e]] for e in edges]


def _reported_lines(engine: Engine) -> list:
    return _lines(engine, list(engine.reported)[-MAX_REPORTED_LINES:])


# Real GPS


def live_route(engine: Engine, lon: float, lat: float, hospital_id: str | None) -> dict:
    """Routes a real position over the same roads. Positions are real; speeds are estimates."""
    if not in_study_area(lon, lat):
        return {
            "covered": False,
            "message": "Outside the covered area",
            "plan": None,
            "drive": None,
        }
    network = engine.world.network
    node = network.nearest_node(lon, lat)
    gap = np.hypot(*(np.subtract(network.project(lon, lat), network.xy[node])))
    if gap > CONFIG["live_snap_m"]:
        message = f"No road within {CONFIG['live_snap_m']} m of your position"
        return {"covered": False, "message": message, "plan": None, "drive": None}
    rows, recommended, reason = hospitals(engine, node, 0.0, None)
    target = engine.hospitals.get(hospital_id or recommended or "")
    edges = (engine.router.path(node, target.node) or []) if target else []
    name = target.name if target else "the hospital"
    route = Route(engine, edges, name)
    seconds = float(_seconds(engine, edges).sum()) if edges else 0.0
    following = route.maneuvers[1] if len(route.maneuvers) > 1 else None
    heading = 0.0
    if edges:
        heading = _heading([(float(x), float(y)) for x, y in network.coords[edges[0]]], 0.0)
    limit = network.maxspeed_kmh[edges[0]] if edges else None
    drive = {
        "lon": round(float(network.lonlat[node][0]), 5),
        "lat": round(float(network.lonlat[node][1]), 5),
        "heading": round(heading, 1),
        "along_m": 0,
        "remaining_m": round(route.total_m),
        "eta_s": round(seconds),
        "arrival_clock": None,
        "next_index": 1 if following else None,
        "next_distance_m": round(following.at_m) if following else 0,
        "banner": instructions.banner(following, following.at_m) if following else "",
        "road": network.name[edges[0]] if edges else None,
        "speed_kmh": round(float(limit or engine.speeds[edges[0]])) if edges else None,
        "speed_label": (SPEED_LIMIT if limit else CALIBRATED) if edges else "",
    }
    minutes = max(1, round(seconds / 60))
    plan = {
        "unit": "GPS",
        "status": "real_gps",
        "reported": None,
        "allowed": [],
        "card": {"title": f"Drive to {name}, ETA {minutes} min",
                 "detail": "Real GPS on estimated road speeds"},
        "destination": {"kind": "hospital", "name": name,
                        "hospital_id": target.id if target else None},
        "route": route.line,
        "instructions": [asdict(m) for m in route.maneuvers],
        "total_m": round(route.total_m),
        "hazards": hazards(engine, route, 0),
        "hospitals": rows,
        "recommended_id": recommended,
        "reason": reason,
        "needs_hospital": False,
        "alert": None,
        "request": None,
        **_water(engine),
    }  # fmt: skip
    return {"covered": True, "message": None, "plan": plan, "drive": drive}
