"""Owns the running simulation: the clock, the clients and the pending recommendation."""

import asyncio
import json
import logging
import time
from collections import deque

from citycare.agents.models import Recommendation
from citycare.agents.runner import AgentRunner
from citycare.data.paths import load_config
from citycare.demo.director import Director
from citycare.drafts.build import build_drafts, signature
from citycare.drafts.models import Drafts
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
        self.running = False
        self.speed = DEFAULT_SPEED
        self.seq = 0
        self.failed = False
        self.tick_ms: deque[float] = deque(maxlen=100)
        self.clients: set[asyncio.Queue] = set()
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
        return {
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
        return {
            **self.ready().snapshot(),
            "status": self.status(),
            "recommendation": recommendation.model_dump() if recommendation else None,
            "reports": [r.model_dump() for r in self.desk.listing()],
            "drafts": self.drafts.model_dump(),
            "weather": self.weather_view().model_dump(),
        }

    def broadcast(self, kind: str, payload: dict) -> None:
        if not self.clients:
            return
        text = self.message(kind, payload)
        for queue in list(self.clients):
            if queue.full():
                # A client that fell behind gets a fresh snapshot instead of a backlog.
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(self.message("snapshot", self.snapshot()))
            else:
                queue.put_nowait(text)

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(QUEUE_LIMIT)
        queue.put_nowait(self.message("snapshot", self.snapshot()))
        self.clients.add(queue)
        return queue

    # Ticking

    def publish(self, diff: dict) -> None:
        """Send what one engine step or action changed, then let the agents look at it."""
        events = diff.pop("events")
        self.broadcast("tick", diff)
        for event in events:
            self.broadcast("event", event)
        engine = self.ready()
        self.runner.observe(engine, events)
        self.collect()
        self.refresh_drafts()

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
            self.collect()
            return
        started = time.perf_counter()
        diff = engine.step(self.speed / engine.config["ticks_per_second"])
        self.tick_ms.append((time.perf_counter() - started) * 1000)
        self.publish(diff)
        if self.director:
            self.director.step(self)
        if engine.finished:
            self.running = False
            self.acknowledge("finished")

    async def loop(self) -> None:
        clock = asyncio.get_running_loop()
        due = clock.time()
        while True:
            try:
                self.advance()
            except Exception:
                self.running = False
                log.exception("simulation tick failed")
            rate = self.engine.config["ticks_per_second"] if self.engine else 10
            due = max(due + 1 / rate, clock.time())
            await asyncio.sleep(due - clock.time())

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
            self.engine.log("demo", "Scripted demo: a script is acting as the coordinator")
        self.running = run
        self.broadcast("snapshot", self.snapshot())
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

    # Citizen reports

    def publish_report(self, view: ReportView) -> ReportView:
        diff = self.ready().diff()
        self.broadcast("report", view.model_dump(mode="json"))
        self.publish(diff)
        return view

    async def submit_report(self, text: str) -> ReportView:
        engine = self.ready()
        found = await asyncio.to_thread(self.desk.read, text)
        return self.publish_report(self.desk.file(engine, found))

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
            self.broadcast("snapshot", self.snapshot())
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
