"""Driver views and their requests. One tracker per ambulance, however many are watching it."""

import asyncio
from collections.abc import Callable

from citycare.driver.view import UnitTracker, accept
from citycare.sim.engine import Engine

QUEUE_LIMIT = 100
Message = Callable[[str, dict], str]


class UnknownRequest(KeyError):
    pass


class DriverHub:
    def __init__(self, message: Message) -> None:
        self.message = message
        self.queues: dict[str, set[asyncio.Queue]] = {}
        self.trackers: dict[str, UnitTracker] = {}
        self.requests: dict[str, dict] = {}
        self.flooded: list = []  # lines closed by the what-if button
        self._raised = 0

    def reset(self) -> None:
        """A new run: forget the routes and requests of the old one."""
        self.trackers = {unit: UnitTracker(unit) for unit in self.queues}
        self.requests = {}
        self.flooded = []

    # Requests for another hospital

    def request_for(self, unit: str) -> dict | None:
        return next((r for r in reversed(self.requests.values()) if r["unit"] == unit), None)

    def ask(self, engine: Engine, unit: str, hospital_id: str) -> dict:
        self._raised += 1
        name = engine.hospitals[hospital_id].name
        # A newer request from the same ambulance replaces its open one.
        self.requests = {
            k: r for k, r in self.requests.items() if r["unit"] != unit or r["status"] != "open"
        }
        request = {
            "id": f"Q{self._raised:03d}",
            "unit": unit,
            "hospital_id": hospital_id,
            "hospital_name": name,
            "clock": engine.clock,
            "status": "open",
        }
        self.requests[request["id"]] = request
        engine.log("crew", f"{unit} crew asks to go to {name} instead", "warning", ambulance=unit)
        return request

    def decide(self, engine: Engine, request_id: str, approve: bool) -> dict:
        request = self.requests.get(request_id)
        if request is None or request["status"] != "open":
            raise UnknownRequest(request_id)
        if approve:
            accept(engine, request["unit"], request["hospital_id"])
        outcome = "approved" if approve else "declined"
        request = {**request, "status": outcome}
        self.requests[request_id] = request
        engine.log("crew", f"Dispatcher {outcome} the request from {request['unit']}")
        return request

    def crew_state(self) -> dict:
        """What the dispatcher is shown about the driver views."""
        return {"requests": list(self.requests.values())[-10:], "flooded": self.flooded[-10:]}

    # Watching

    def full(self, engine: Engine, unit: str) -> list[str]:
        """What a driver view needs from nothing."""
        tracker = self.trackers[unit] = UnitTracker(unit)
        plan, drive = tracker.update(engine, self.request_for(unit))
        return [self.message("driver", plan), self.message("drive", drive)]

    def subscribe(self, engine: Engine, unit: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(QUEUE_LIMIT)
        for text in self.full(engine, unit):
            queue.put_nowait(text)
        self.queues.setdefault(unit, set()).add(queue)
        return queue

    def unsubscribe(self, engine: Engine | None, unit: str, queue: asyncio.Queue) -> None:
        watching = self.queues.get(unit, set())
        watching.discard(queue)
        if not watching:
            self.queues.pop(unit, None)
            self.trackers.pop(unit, None)
            if engine:  # nobody is crewing it, so it carries on by itself
                engine.ambulances[unit].crewed = False

    def publish(self, engine: Engine) -> None:
        for unit, watching in self.queues.items():
            tracker = self.trackers.setdefault(unit, UnitTracker(unit))
            plan, drive = tracker.update(engine, self.request_for(unit))
            texts = [self.message("drive", drive)]
            if plan:
                texts.insert(0, self.message("driver", plan))
            for queue in list(watching):
                if queue.qsize() + len(texts) > QUEUE_LIMIT:
                    self._refill(engine, unit, queue)
                    continue
                for text in texts:
                    queue.put_nowait(text)

    def _refill(self, engine: Engine, unit: str, queue: asyncio.Queue) -> None:
        while not queue.empty():
            queue.get_nowait()
        for text in self.full(engine, unit):
            queue.put_nowait(text)

    def resync(self, engine: Engine) -> None:
        for unit, watching in self.queues.items():
            for queue in watching:
                self._refill(engine, unit, queue)
