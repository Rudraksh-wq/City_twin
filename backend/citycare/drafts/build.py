"""Every field comes from the twin; the wording is a fixed template."""

import math

from citycare.drafts.models import BANNER, CorridorRequest, Drafts, PreAlert
from citycare.sim.engine import Engine
from citycare.sim.state import AmbulanceState

EN_ROUTE = ("to_incident", "on_scene", "to_hospital")
SIMULATED = "All times, patients and bed figures here are simulated."


def _active(engine: Engine) -> list[AmbulanceState]:
    if engine.plan is None:
        return []
    return [a for a in engine.ambulances.values() if a.call and a.status in EN_ROUTE]


def _age_minutes(engine: Engine, hospital_id: str) -> int:
    return int((engine.time_s - engine.hospitals[hospital_id].capacity_updated_s) // 60)


def _stale(engine: Engine, hospital_id: str) -> bool:
    age = engine.time_s - engine.hospitals[hospital_id].capacity_updated_s
    return age > engine.config["capacity_stale_seconds"]


def signature(engine: Engine) -> tuple:
    """Changes when a draft's destination, stage or warning changes."""
    return tuple(
        (a.id, a.call.id, a.status, a.destination_id,
         bool(a.destination_id) and _stale(engine, a.destination_id))
        for a in _active(engine)
    )  # fmt: skip


def _trip(engine: Engine, ambulance: AmbulanceState):
    """Destination, whether it is provisional, seconds to get there and the edges driven."""
    router = engine.router
    ahead = list(ambulance.path[ambulance.leg :]) if ambulance.moving else []
    seconds = 0.0
    if ahead:
        seconds = float(router.seconds[ahead[0]]) * (1 - ambulance.fraction)
        seconds += float(sum(router.seconds[e] for e in ahead[1:]))
    if ambulance.status == "to_hospital":
        if ambulance.destination_id is None:
            return None
        return engine.hospitals[ambulance.destination_id], False, seconds, ahead
    call = ambulance.call
    hospital = engine._choose_hospital(call.node, call, set())
    if hospital is None:
        return None
    onward = router.path(call.node, hospital.node)
    if ambulance.status == "on_scene":
        seconds, ahead = ambulance.timer_s, []
    else:
        seconds += engine.config["on_scene_seconds"]
    seconds += router.time(call.node, hospital.node)
    return hospital, True, seconds, ahead + (onward or [])


def corridor(engine: Engine, edges: list[int]) -> list[str]:
    """Named roads in driving order with the junction where each begins."""
    names = engine.world.network.name
    roads: list[str] = []
    for edge in edges:
        name = str(names[edge] or "")
        if name and (not roads or roads[-1] != name):
            roads.append(name)
    steps = roads[:1]
    for before, after in zip(roads, roads[1:], strict=False):
        steps.append(f"Junction of {before} and {after}")
        steps.append(after)
    return steps


def build_drafts(engine: Engine) -> Drafts:
    drafts = Drafts(banner=BANNER, prepared_clock=engine.clock)
    for ambulance in _active(engine):
        trip = _trip(engine, ambulance)
        if trip is None or not math.isfinite(trip[2]):
            continue
        hospital, provisional, seconds, edges = trip
        call = ambulance.call
        minutes = max(1, math.ceil(seconds / 60))
        capability = engine.config["call_types"][call.kind]["capability"]
        if call.needs_icu:
            capability += ", ICU bed"
        age, stale = _age_minutes(engine, hospital.id), _stale(engine, hospital.id)
        updated = engine.clock_at(hospital.capacity_updated_s).replace("T", " ")
        warning = " WARNING: this bed figure is old. Confirm by phone." if stale else ""
        destination = "likely destination" if provisional else "destination"
        text = "\n".join(
            [
                "DRAFT hospital pre-alert",
                BANNER,
                f"To: {hospital.name} ({destination})",
                f"Ambulance: {ambulance.id}",
                f"Estimated arrival: about {minutes} min (simulated, from the current route)",
                f"Capability requested: {capability} ({call.kind} call)",
                f"Beds last updated: {age} min ago in simulation time "
                f"({updated} on the replay clock).{warning}",
                SIMULATED,
            ]
        )
        drafts.prealerts.append(
            PreAlert(
                ambulance_id=ambulance.id,
                hospital_id=hospital.id,
                hospital=hospital.name,
                provisional=provisional,
                eta_minutes=minutes,
                capability=capability,
                capacity_age_minutes=age,
                capacity_updated_clock=updated,
                stale=stale,
                text=text,
            )  # fmt: skip
        )
        route = corridor(engine, edges)
        listed = [f"{i}. {step}" for i, step in enumerate(route, start=1)]
        text = "\n".join(
            [
                "DRAFT traffic police corridor request",
                BANNER,
                f"Ambulance: {ambulance.id}, to {hospital.name}",
                f"Estimated arrival: about {minutes} min (simulated)",
                "Route in driving order (road names from OpenStreetMap):",
                *(listed or ["No named road on the remaining route."]),
                SIMULATED,
            ]
        )
        drafts.police.append(
            CorridorRequest(
                ambulance_id=ambulance.id,
                hospital=hospital.name,
                eta_minutes=minutes,
                route=route,
                text=text,
            )  # fmt: skip
        )
    return drafts
