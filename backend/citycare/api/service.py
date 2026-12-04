"""Owns the running simulation: the clock, the clients and the pending recommendation."""

import asyncio
import json
import logging
import time
import zlib
from collections import deque

from citycare.agents.models import Recommendation
from citycare.agents.runner import AgentRunner
from citycare.api.pacing import Pacer
from citycare.api.timing import TickLog
from citycare.data.paths import load_config
from citycare.demo.director import Director
from citycare.drafts.build import build_drafts, signature
from citycare.drafts.models import Drafts
from citycare.driver import view as driving
from citycare.driver.hub import DriverHub
from citycare.llm.provider import get_provider
from citycare.reports.desk import ReportDesk
from citycare.reports.gazetteer import Gazetteer, build_gazetteer
from citycare.reports.models import ReportView
from citycare.sim.engine import Engine
from citycare.sim.scenario import replay
from citycare.twin.world import World, load_world
from citycare.weather.models import Mode, Preset, WeatherView
from citycare.weather.provider import WeatherError
from citycare.weather.service import WeatherService

log = logging.getLogger(__name__)

DEFAULT_SPEED = 30
QUEUE_LIMIT = 100
BUSY_TICK_MS = 8.0
DRAFTS_WAIT_TICKS = 5
CATCH_UP_REPORTS = 20
WIRE_EVENT_DATA = ("ambulance",)  # the only event detail the dashboard reads


def wire_event(event: dict) -> dict:
    return {**event, "data": {k: v for k, v in event["data"].items() if k in WIRE_EVENT_DATA}}


def deflated_size(raw: bytes) -> int:
    """Size after permessage-deflate on a fresh window, so slightly more than the socket sends."""
    compressor = zlib.compressobj(wbits=-12)
    return len(compressor.compress(raw) + compressor.flush(zlib.Z_SYNC_FLUSH)) - 4


def refill(queue: asyncio.Queue, texts: list[str]) -> None:
    while not queue.empty():
        queue.get_nowait()
    for text in texts:
        queue.put_nowait(text)


class NotReady(RuntimeError):
    pass


class UnknownRecommendation(KeyError):
    pass


class SimulationService:
    def __init__(
        self,
        runner: AgentRunner | None = None,
        scenario: str = "sept_2022",
        weather: WeatherService | None = None,
    ) -> None:
        self.runner = runner or AgentRunner()
        self.weather = weather or WeatherService()
        self.mode: Mode = "replay"
        self.what_if: str | None = None
        self.director: Director | None = None
        self.scenario = scenario
        self.world: World | None = None
        self.engine: Engine | None = None
        self.recommendation: Recommendation | None = None
        self.drafts = Drafts()
        self.drafts_key: tuple = ()
        self.drafts_waited = 0
        self.running = False
        self.speed = DEFAULT_SPEED
        self.seq = 0
        self.failed = False
        self.tick_ms: deque[float] = deque(maxlen=100)
        self.ticks = TickLog()
        self.last_snapshot = self.last_tick = ""
        self.clients: set[asyncio.Queue] = set()
        self.drivers = DriverHub(self.message)
        self.provider = get_provider()
        self.gazetteer: Gazetteer | None = None
        self.desk: ReportDesk | None = None

    # Loading

    def build(self) -> None:
        self.world = self.world or load_world()
        scenario = self.weather.scenario() if self.mode == "live" else replay(self.scenario)
        engine = Engine(self.world, scenario)
        self.what_if = None
        self.director = None
        self.gazetteer = self.gazetteer or build_gazetteer(
            self.world, engine.flood_points, engine.blocked
        )
        self.desk = ReportDesk(self.gazetteer, self.provider)
        self.engine = engine
        self.drivers.reset()
        self.runner.reset()
        self.recommendation = None
        self.drafts, self.drafts_key = Drafts(), ()

    async def load(self) -> None:
        try:
            await asyncio.to_thread(self.build)
        except Exception:
            self.failed = True
            log.exception("the twin could not be loaded")

    def ready(self) -> Engine:
        if self.engine is None:
            raise NotReady
        return self.engine

    def perf(self) -> dict:
        recent = list(self.tick_ms) or [0.0]
        sizes = {}
        for kind, text in (("snapshot", self.last_snapshot), ("tick", self.last_tick)):
            raw = text.encode()
            sizes[f"{kind}_bytes"] = len(raw)
            sizes[f"{kind}_wire_bytes"] = deflated_size(raw) if raw else 0
        return {
            **sizes,
            "ticks": len(self.tick_ms),
            "mean_ms": round(sum(recent) / len(recent), 2),
            "max_ms": round(max(recent), 2),
        }

    # Messages

    def status(self) -> dict:
        engine = self.engine
        return {
            "running": self.running,
            "speed": self.speed,
            "finished": bool(engine and engine.finished),
            "plan_approved": bool(engine and engine.plan),
            "scripted": self.director is not None,
        }

    def message(self, kind: str, payload: dict) -> str:
        self.seq += 1
        body = {"v": 1, "type": kind, "seq": self.seq, "simTime": self.ready().clock,
                "payload": payload}  # fmt: skip
        return json.dumps(body, separators=(",", ":"))

    def snapshot(self) -> dict:
        recommendation = self.recommendation
        snapshot = self.ready().snapshot()
        return {
            **snapshot,
            "events": [wire_event(e) for e in snapshot["events"]],
            "status": self.status(),
            "recommendation": recommendation.model_dump() if recommendation else None,
            "weather": self.weather_view().model_dump(),
            **self.drivers.crew_state(),
        }

    def state(self) -> dict:
        return {
            **self.snapshot(),
            "reports": [r.model_dump() for r in self.desk.listing()],
            "drafts": self.drafts.model_dump(),
        }

    def catch_up(self) -> list[str]:
        """What a page needs from nothing: a snapshot, then drafts and reports one at a time."""
        self.last_snapshot = self.message("snapshot", self.snapshot())
        recent = reversed(self.desk.listing()[:CATCH_UP_REPORTS])  # oldest first
        return [
            self.last_snapshot,
            self.message("drafts", self.drafts.model_dump(mode="json")),
            *(self.message("report", r.model_dump(mode="json")) for r in recent),
        ]

    def resync(self) -> None:
        if self.engine:
            self.drivers.resync(self.engine)
        if self.clients:
            texts = self.catch_up()
            for queue in list(self.clients):
                refill(queue, texts)

    def broadcast(self, kind: str, payload: dict) -> None:
        if not self.clients:
            return
        text = self.message(kind, payload)
        if kind == "tick":
            self.last_tick = text
        for queue in list(self.clients):
            if queue.full():
                # A client that fell behind gets a fresh snapshot instead of a backlog.
                refill(queue, self.catch_up())
            else:
                queue.put_nowait(text)

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(QUEUE_LIMIT)
        for text in self.catch_up():
            queue.put_nowait(text)
        self.clients.add(queue)
        return queue

    # Ticking

    def publish(self, diff: dict, spent_ms: float = 0.0) -> None:
        """Send what one engine step or action changed, then let the agents look at it."""
        events = diff.pop("events")
        self.broadcast("tick", diff)
        for event in events:
            self.broadcast("event", wire_event(event))
        engine = self.ready()
        self.runner.observe(engine, events)
        self.collect()
        # Drafts feed nothing back into the simulation, so on a busy tick they wait for the next.
        if spent_ms < BUSY_TICK_MS or self.drafts_waited >= DRAFTS_WAIT_TICKS or engine.finished:
            self.drafts_waited = 0
            self.refresh_drafts()
        else:
            self.drafts_waited += 1
        self.drivers.publish(engine)

    def refresh_drafts(self) -> None:
        engine = self.ready()
        key = signature(engine)
        if key != self.drafts_key:
            self.drafts_key, self.drafts = key, build_drafts(engine)
            self.broadcast("drafts", self.drafts.model_dump(mode="json"))

    def collect(self) -> None:
        replayed = self.director is not None and self.running and not self.engine.finished
        tick = self.engine.ticks if replayed else None
        if recommendation := self.runner.poll(tick):
            self.recommendation = recommendation
            self.broadcast("recommendation", recommendation.model_dump())

    def advance(self) -> None:
        """One real-time tick."""
        engine = self.engine
        if engine is None:
            return
        if not self.running or engine.finished:
            self.ticks.idle()
            self.collect()
            return
        self.ticks.begin()
        planning = self.runner.busy
        started = time.perf_counter()
        diff = engine.step(self.speed / engine.config["ticks_per_second"])
        step_ms = (time.perf_counter() - started) * 1000
        self.tick_ms.append(step_ms)
        self.publish(diff, step_ms)
        if self.director:
            self.director.step(self)
        if engine.finished:
            self.running = False
            self.acknowledge("finished")
        self.ticks.end(step_ms, planning or self.runner.busy)

    async def loop(self) -> None:
        pacer = Pacer()
        try:
            while True:
                try:
                    self.advance()
                except Exception:
                    self.running = False
                    log.exception("simulation tick failed")
                rate = self.engine.config["ticks_per_second"] if self.engine else 10
                await pacer.wait(1 / rate)
        finally:
            pacer.close()

    # Actions

    def acknowledge(self, action: str) -> dict:
        payload = {"action": action, "status": self.status()}
        self.broadcast("ack", payload)
        return payload

    def start(self) -> dict:
        self.ready()
        self.running = True
        return self.acknowledge("start")

    def pause(self) -> dict:
        self.ready()
        self.running = False
        return self.acknowledge("pause")

    def set_speed(self, speed: int) -> dict:
        self.ready()
        # Live mode follows real time.
        self.speed = 1 if self.mode == "live" else speed
        return self.acknowledge("speed")

    async def reset(
        self, scenario: str | None = None, run: bool = False, scripted: bool = False
    ) -> dict:
        self.ready()
        self.running = False
        if scenario:
            self.scenario, self.mode = scenario, "replay"
        if self.mode == "live":
            self.speed = 1
        await asyncio.to_thread(self.build)
        if scripted:
            self.director, self.speed = Director(), DEFAULT_SPEED
            self.runner.scripted = True
            self.engine.log("demo", "Scripted demo: a script is acting as the coordinator")
        self.running = run
        self.resync()
        return self.acknowledge("run" if run else "reset")

    def approve(self, recommendation_id: str) -> dict:
        engine = self.ready()
        current = self.recommendation
        if current is None or current.id != recommendation_id:
            raise UnknownRecommendation(recommendation_id)
        engine.apply_plan(self.runner.plans[current.plan.id])
        self.recommendation = None
        diff = engine.diff()
        payload = self.acknowledge("approve")
        self.publish(diff)
        return payload

    # Driver views

    def _after_crew(self) -> None:
        self.publish(self.ready().diff())
        self.broadcast("requests", self.drivers.crew_state())

    def driver_plan(self, unit: str) -> dict:
        plan, _ = driving.UnitTracker(unit).update(self.ready(), self.drivers.request_for(unit))
        return plan

    def crew_status(self, unit: str, step: str) -> dict:
        driving.press(self.ready(), unit, step)
        self._after_crew()
        return self.driver_plan(unit)

    def crew_accept(self, unit: str, hospital_id: str) -> dict:
        driving.accept(self.ready(), unit, hospital_id)
        self._after_crew()
        return self.driver_plan(unit)

    def crew_request(self, unit: str, hospital_id: str) -> dict:
        request = self.drivers.ask(self.ready(), unit, hospital_id)
        self._after_crew()
        return request

    def flood_ahead(self, unit: str) -> dict:
        self.drivers.flooded += driving.flood_ahead(self.ready(), unit)
        self._after_crew()
        return self.driver_plan(unit)

    def decide_request(self, request_id: str, approve: bool) -> dict:
        request = self.drivers.decide(self.ready(), request_id, approve)
        self._after_crew()
        return request

    # Citizen reports

    def publish_report(self, view: ReportView) -> ReportView:
        diff = self.ready().diff()
        self.broadcast("report", view.model_dump(mode="json"))
        self.publish(diff)
        return view

    async def submit_report(self, text: str) -> ReportView:
        self.ready()
        # A model call can take seconds: it runs on a worker thread while ticks carry on.
        found = await asyncio.to_thread(self.desk.read, text)
        return self.publish_report(self.desk.file(self.ready(), found))

    def locate_report(self, report_id: str, lon: float, lat: float) -> ReportView:
        return self.publish_report(self.desk.locate(self.ready(), report_id, lon, lat))

    def verify_report(self, report_id: str, candidate_id: str, effect: str) -> ReportView:
        engine = self.ready()
        return self.publish_report(self.desk.verify(engine, report_id, candidate_id, effect))

    def reject_report(self, report_id: str) -> ReportView:
        return self.publish_report(self.desk.reject(self.ready(), report_id))

    # Weather

    def weather_view(self) -> WeatherView:
        return self.weather.view(self.mode, self.what_if)

    def publish_weather(self) -> WeatherView:
        view = self.weather_view()
        if self.engine:
            self.broadcast("weather", view.model_dump(mode="json"))
        return view

    def apply_weather(self) -> None:
        """Feed a new fetch into a live run."""
        if self.engine and self.mode == "live" and self.weather.data:
            self.engine.update_rain(self.weather.scenario(self.engine.time_s))
            self.publish(self.engine.diff())
            # Ticks do not carry the rain series, so send the new one in a snapshot.
            self.resync()
        self.publish_weather()

    async def weather_loop(self) -> None:
        while True:
            try:
                await asyncio.to_thread(self.weather.refresh)
                self.apply_weather()
            except Exception:
                log.exception("weather refresh failed")
            await asyncio.sleep(self.weather.config["refresh_seconds"])

    async def set_mode(self, mode: Mode) -> WeatherView:
        self.ready()
        if mode == "live":
            if self.weather.data is None:
                await asyncio.to_thread(self.weather.refresh)
            if self.weather.data is None:
                raise WeatherError("No weather data yet. Check the connection and try again.")
        previous, self.mode = self.mode, mode
        if previous == "live" and mode == "replay":
            self.speed = DEFAULT_SPEED
        await self.reset(run=mode == "live")
        return self.publish_weather()

    def set_what_if(self, preset: Preset | None) -> WeatherView:
        engine = self.ready()
        if preset is None:
            self.what_if = None
            engine.set_what_if(0.0)
        elif preset == "storm_2022":
            self.what_if = "The wettest hours of the 2022 storm added to current conditions"
            stations = engine.scenario.points or load_config("datasets")["rain_points"]
            window = engine.flood_config["window_hours"]
            engine.set_what_if(0.0, self.weather.storm_extra(stations, window), self.what_if)
        else:
            rate = self.weather.preset_mm(preset)
            self.what_if = f"{preset.capitalize()} rain, {rate:g} mm/h added"
            engine.set_what_if(rate, described=self.what_if)
        self.publish(engine.diff())
        return self.publish_weather()
