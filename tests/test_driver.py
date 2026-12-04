"""The driver view: instructions on small made-up routes, then the real twin."""

import asyncio
import json

import pytest

from citycare.agents.runner import AgentRunner
from citycare.api import schemas
from citycare.api.service import SimulationService
from citycare.driver import instructions as turns
from citycare.driver.ranking import Option, recommend
from citycare.driver.view import CONFIG, StepNotAllowed, UnitTracker, allowed_steps, live_route
from citycare.llm.provider import MockProvider

EAST, NORTH = (0.001, 0.0), (0.0, 0.001)


def path(*steps):
    """steps: (name, direction, junction at end, roundabout); 100 m each."""
    at, segments = (77.6, 12.9), []
    for name, direction, *rest in steps:
        junction = rest[0] if rest else True
        roundabout = rest[1] if len(rest) > 1 else False
        end = (at[0] + direction[0], at[1] + direction[1])
        segments.append(turns.Segment(name, [at, end], 100.0, roundabout, junction))
        at = end
    return segments


def texts(segments):
    return [m.text for m in turns.build(segments, "St. John's")]


def test_route_start_and_arrival():
    found = turns.build(path(("Hosur Road", EAST)), "St. John's")

    assert [(m.kind, m.at_m) for m in found] == [("depart", 0), ("arrive", 100)]
    assert texts(path(("Hosur Road", EAST))) == ["Start on Hosur Road", "Arrive at St. John's"]


@pytest.mark.parametrize(
    ("direction", "kind", "words"),
    [
        (NORTH, "left", "Turn left onto Sarjapur Road"),
        ((0.0, -0.001), "right", "Turn right onto Sarjapur Road"),
        ((0.001, 0.0007), "slight_left", "Bear left onto Sarjapur Road"),
        ((-0.001, -0.0007), "sharp_right", "Turn sharp right onto Sarjapur Road"),
        (EAST, "straight", "Continue onto Sarjapur Road"),
    ],
)
def test_turns_from_the_change_of_bearing(direction, kind, words):
    found = turns.build(path(("Hosur Road", EAST), ("Sarjapur Road", direction)), "x")

    assert (found[1].kind, found[1].text, found[1].at_m) == (kind, words, 100)


def test_u_turn():
    found = turns.build(path(("Hosur Road", EAST), ("Hosur Road", (-0.001, 0.0))), "x")

    assert found[1].text == "Make a U-turn onto Hosur Road"


def test_unnamed_road():
    found = texts(path(("Hosur Road", EAST), (None, NORTH), (None, NORTH)))

    assert found[1] == "Turn left onto the unnamed road"
    assert turns.wording("straight", None) == "Continue on the unnamed road"
    assert texts(path((None, EAST)))[0] == "Start on the unnamed road"


def test_a_road_that_only_bends_says_nothing():
    bend = path(("Hosur Road", EAST), ("Hosur Road", (0.001, 0.0008)))

    assert [m.kind for m in turns.build(bend, "x")] == ["depart", "arrive"]


def test_roundabout():
    found = turns.build(
        path(("A Road", EAST), (None, NORTH, True, True), (None, EAST, True, True),
             ("B Road", NORTH)),
        "x",
    )  # fmt: skip

    assert [m.text for m in found][1:-1] == ["At the roundabout, leave onto B Road"]


@pytest.mark.parametrize(
    ("metres", "said"),
    [(12, "now"), (47, "in 50 m"), (296, "in 300 m"), (430, "in 450 m"), (980, "in 1.0 km"),
     (2340, "in 2.3 km")],
)  # fmt: skip
def test_distance_wording(metres, said):
    assert turns.distance_text(metres) == said


def option(key, eta, icu=0.5, surge=False, closure=None, suitable=True):
    return Option(key, eta, 0.7, icu, suitable, surge, closure)


def test_recommendation_changes_when_icu_passes_the_threshold_or_the_road_floods():
    near, far = option("near", 300), option("far", 500)
    assert recommend([near, far], CONFIG)[0] == "near"

    assert recommend([option("near", 300, icu=0.9), far], CONFIG)[0] == "far"
    chosen, reason = recommend(
        [option("near", 900), option("far", 500, closure="Silk Board")], CONFIG
    )
    assert chosen == "far" and reason.endswith("route avoids the Silk Board closure")
    assert recommend([near, option("far", 100, surge=True)], CONFIG)[0] == "near"
    assert "near capacity" in recommend([option("near", 300, icu=1.0)], CONFIG)[1]


# The real twin


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    from citycare.weather.provider import MockWeatherProvider
    from citycare.weather.service import WeatherService

    weather = WeatherService(MockWeatherProvider(), tmp_path_factory.mktemp("w") / "w.json")
    service = SimulationService(AgentRunner(MockProvider(), background=False), weather=weather)
    service.build()
    return service


def fresh(service):
    asyncio.run(service.reset("sept_2022", run=True))
    return service


def until(service, found, limit=900):
    for _ in range(limit):
        if found():
            return
        service.advance()
    raise AssertionError("did not happen")


def read(queue):
    messages = []
    while not queue.empty():
        messages.append(json.loads(queue.get_nowait()))
    return messages


def first_on_the_road(service):
    engine = service.engine
    until(service, lambda: any(a.status == "to_incident" and a.moving
                               for a in engine.ambulances.values()))  # fmt: skip
    return next(a for a in engine.ambulances.values() if a.status == "to_incident")


def test_closing_a_road_on_the_route_reroutes_within_a_tick(service):
    engine = fresh(service).engine
    ambulance = first_on_the_road(service)
    queue = service.drivers.subscribe(engine, ambulance.id)
    before = read(queue)[0]["payload"]
    edge = ambulance.path[len(ambulance.path) // 2]

    engine.close_road([edge], "test closure", "Test Road")
    service.advance()

    after = [m["payload"] for m in read(queue) if m["type"] == "driver"][-1]
    assert after["route"] != before["route"] and edge not in ambulance.path
    assert after["alert"]["text"].startswith("Road closed ahead: ")
    assert after["alert"]["text"].endswith("Rerouting.")
    assert after["alert"]["extra_minutes"] >= 0
    service.drivers.unsubscribe(engine, ambulance.id, queue)


def test_driver_messages_match_the_contract_and_stay_small(service):
    engine = fresh(service).engine
    ambulance = first_on_the_road(service)
    queue = service.drivers.subscribe(engine, ambulance.id)
    sizes, kinds = [], set()
    for _ in range(300):
        service.advance()
        while not queue.empty():
            text = queue.get_nowait()
            message = json.loads(text)
            kinds.add(message["type"])
            model = {"driver": schemas.DriverMessage, "drive": schemas.DriveMessage}
            model[message["type"]].model_validate_json(text)
            sizes.append(len(text.encode()))
    service.drivers.unsubscribe(engine, ambulance.id, queue)

    assert kinds == {"driver", "drive"} and max(sizes) < 20 * 1024


def test_full_job_through_the_status_buttons(service):
    engine = fresh(service).engine
    ambulance = first_on_the_road(service)
    unit = ambulance.id
    queue = service.drivers.subscribe(engine, unit)

    with pytest.raises(StepNotAllowed):
        service.crew_status(unit, "handed_over")
    assert allowed_steps(ambulance) == ["to_patient"]
    service.crew_status(unit, "to_patient")
    until(service, lambda: ambulance.status == "on_scene")
    for _ in range(120):  # a crewed ambulance waits at the scene for its crew
        service.advance()
    assert ambulance.status == "on_scene"
    service.crew_status(unit, "patient_on_board")
    assert ambulance.status == "to_hospital"
    service.crew_status(unit, "to_hospital")
    until(service, lambda: ambulance.status == "handover", 2000)
    service.crew_status(unit, "arrived")
    service.crew_status(unit, "handed_over")
    assert ambulance.status == "repositioning"
    service.crew_status(unit, "available")

    said = [e["message"] for e in engine.events if e["kind"] == "crew"]
    assert said[0] == f"{unit} crew: en route to patient"
    assert said[-1] == f"{unit} crew: available"
    service.drivers.unsubscribe(engine, unit, queue)
    assert not ambulance.crewed


def test_a_request_changes_nothing_until_the_dispatcher_approves(service):
    engine = fresh(service).engine
    ambulance = first_on_the_road(service)
    unit = ambulance.id
    service.crew_status(unit, "to_patient")
    until(service, lambda: ambulance.status == "on_scene")
    service.crew_status(unit, "patient_on_board")
    first = ambulance.destination_id
    other = next(h for h in engine.hospitals if h != first)

    request = service.crew_request(unit, other)
    assert ambulance.destination_id == first and request["status"] == "open"
    service.decide_request(request["id"], True)
    assert ambulance.destination_id == other
    assert service.snapshot()["requests"][-1]["status"] == "approved"


def test_nobody_watching_means_the_ambulance_carries_on(service):
    engine = fresh(service).engine
    ambulance = first_on_the_road(service)
    queue = service.drivers.subscribe(engine, ambulance.id)
    service.crew_status(ambulance.id, "to_patient")
    service.drivers.unsubscribe(engine, ambulance.id, queue)

    until(service, lambda: ambulance.status == "to_hospital")


def test_real_gps_inside_and_outside_the_study_area(service):
    engine = fresh(service).engine
    outside = live_route(engine, 77.59, 13.10, None)
    assert (outside["covered"], outside["message"]) == (False, "Outside the covered area")

    start = engine.hospitals[next(iter(engine.hospitals))]
    lon, lat = engine.world.network.lonlat[engine.ambulances["A03"].node]
    inside = live_route(engine, float(lon), float(lat), start.id)
    schemas.LiveRoute.model_validate(inside)
    assert inside["covered"] and inside["plan"]["destination"]["hospital_id"] == start.id


def test_a_tracker_rebuilds_only_when_something_changed(service):
    engine = fresh(service).engine
    first_on_the_road(service)
    tracker = UnitTracker(next(iter(engine.ambulances)))
    assert tracker.update(engine)[0] is not None
    plan, drive = tracker.update(engine)
    assert plan is None and "lon" in drive


def test_the_what_if_button_floods_the_road_ahead_and_reroutes(service):
    engine = fresh(service).engine
    ambulance = first_on_the_road(service)
    queue = service.drivers.subscribe(engine, ambulance.id)
    before = read(queue)[0]["payload"]

    service.flood_ahead(ambulance.id)

    after = [m["payload"] for m in read(queue) if m["type"] == "driver"][0]
    assert after["alert"]["text"].endswith("Rerouting.") and after["route"] != before["route"]
    assert ambulance.moving
    assert len(service.snapshot()["flooded"]) == 1
    assert any("simulated what-if" in e["message"] for e in engine.events)
    service.drivers.unsubscribe(engine, ambulance.id, queue)
    fresh(service)
    assert service.snapshot()["flooded"] == []
