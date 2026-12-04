"""FastAPI application."""

import asyncio
import contextlib
import hashlib
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic.json_schema import models_json_schema

from citycare import __version__
from citycare.api import schemas
from citycare.api.service import NotReady, SimulationService, UnknownRecommendation, refill
from citycare.config import ROOT, get_settings
from citycare.drafts.models import Drafts
from citycare.driver.hub import UnknownRequest
from citycare.driver.view import StepNotAllowed, live_route
from citycare.er.model import run_view
from citycare.reports.desk import ReportError
from citycare.reports.extract import samples
from citycare.reports.models import ReportView
from citycare.weather.models import WeatherView
from citycare.weather.provider import WeatherError


def compact(value: dict) -> bytes:
    return json.dumps(value, separators=(",", ":")).encode()


def create_app(service: SimulationService | None = None, tick: bool = True) -> FastAPI:
    settings = get_settings()
    service = service or SimulationService()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        service.ticks.watch_gc()
        tasks = [asyncio.create_task(service.load())]
        if tick:
            tasks.append(asyncio.create_task(service.loop()))
            tasks.append(asyncio.create_task(service.weather_loop()))
        yield
        for task in tasks:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        service.runner.close()
        service.ticks.close()

    app = FastAPI(title="CityCare Twin BLR", version=__version__, lifespan=lifespan)
    app.state.service = service
    app.add_middleware(GZipMiddleware, minimum_size=4096)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(NotReady)
    async def not_ready(_: Request, __: NotReady) -> JSONResponse:
        return JSONResponse({"detail": "The twin is still loading"}, status_code=503)

    @app.exception_handler(ReportError)
    async def bad_report(_: Request, error: ReportError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.exception_handler(WeatherError)
    async def no_weather(_: Request, error: WeatherError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=503)

    @app.exception_handler(StepNotAllowed)
    async def step_not_allowed(_: Request, error: StepNotAllowed) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.get("/api/health", response_model=schemas.Health)
    async def health() -> schemas.Health:
        status = "error" if service.failed else "ok" if service.engine else "loading"
        return schemas.Health(
            status=status, version=__version__, llm_provider=service.provider.name
        )

    @app.get("/api/perf", response_model=schemas.Perf)
    async def perf() -> dict:
        """Recent tick timings for the development overlay."""
        return service.perf()

    @app.get("/api/perf/ticks")
    async def perf_ticks(after: int = 0) -> dict:
        """Raw tick timings, read by scripts/bench_tick.py."""
        return {"ticks": service.ticks.after(after)}

    @app.get("/api/state", response_model=schemas.State)
    async def state() -> dict:
        return service.state()

    @app.post("/api/sim/start", response_model=schemas.Ack)
    async def start() -> dict:
        return service.start()

    @app.post("/api/sim/pause", response_model=schemas.Ack)
    async def pause() -> dict:
        return service.pause()

    @app.post("/api/sim/speed", response_model=schemas.Ack)
    async def speed(request: schemas.SpeedRequest) -> dict:
        return service.set_speed(request.speed)

    @app.post("/api/sim/reset", response_model=schemas.Ack)
    async def reset() -> dict:
        return await service.reset()

    @app.post("/api/sim/run", response_model=schemas.Ack)
    async def run(request: schemas.RunRequest) -> dict:
        return await service.reset(request.scenario, run=True, scripted=request.scripted)

    @app.post("/api/recommendations/{recommendation_id}/approve", response_model=schemas.Ack)
    async def approve(recommendation_id: str) -> dict:
        try:
            return service.approve(recommendation_id)
        except UnknownRecommendation:
            raise HTTPException(404, "That recommendation is no longer open") from None

    @app.get("/api/reports/samples", response_model=list[schemas.SampleReport])
    async def report_samples() -> list[dict]:
        fields = ("id", "label", "language", "text")
        return [{k: s[k] for k in fields} for s in samples()]

    @app.get("/api/reports", response_model=list[ReportView])
    async def reports() -> list[ReportView]:
        service.ready()
        return service.desk.listing()

    @app.post("/api/reports", response_model=ReportView)
    async def submit_report(request: schemas.ReportRequest) -> ReportView:
        return await service.submit_report(request.text)

    def known(action):
        try:
            return action()
        except KeyError:
            raise HTTPException(404, "No such report") from None

    @app.post("/api/reports/{report_id}/locate", response_model=ReportView)
    async def locate_report(report_id: str, request: schemas.LocateRequest) -> ReportView:
        return known(lambda: service.locate_report(report_id, request.lon, request.lat))

    @app.post("/api/reports/{report_id}/verify", response_model=ReportView)
    async def verify_report(report_id: str, request: schemas.VerifyRequest) -> ReportView:
        return known(lambda: service.verify_report(report_id, request.candidate_id, request.effect))

    @app.post("/api/reports/{report_id}/reject", response_model=ReportView)
    async def reject_report(report_id: str) -> ReportView:
        return known(lambda: service.reject_report(report_id))

    @app.get("/api/drafts", response_model=Drafts)
    async def drafts() -> Drafts:
        """Text for a coordinator to copy or download. Nothing here sends anything."""
        service.ready()
        return service.drafts

    @app.get("/api/weather", response_model=WeatherView)
    async def weather() -> WeatherView:
        return service.weather_view()

    @app.post("/api/weather/mode", response_model=WeatherView)
    async def weather_mode(request: schemas.ModeRequest) -> WeatherView:
        return await service.set_mode(request.mode)

    @app.post("/api/weather/what-if", response_model=WeatherView)
    async def what_if(request: schemas.WhatIfRequest) -> WeatherView:
        return service.set_what_if(request.preset)

    @app.post("/api/weather/what-if/reset", response_model=WeatherView)
    async def what_if_reset() -> WeatherView:
        return service.set_what_if(None)

    built: dict[str, tuple[bytes, str]] = {}

    def cached(request: Request, key: str, build) -> Response:
        """Data that never changes while the server runs: built once, revalidated by ETag."""
        service.ready()
        if key not in built:
            body = build()
            built[key] = body, f'"{hashlib.sha256(body).hexdigest()[:20]}"'
        body, etag = built[key]
        headers = {"ETag": etag, "Cache-Control": "no-cache"}
        if request.headers.get("if-none-match", "").removeprefix("W/") == etag:
            return Response(status_code=304, headers=headers)
        return Response(body, media_type="application/json", headers=headers)

    def static_json() -> bytes:
        data = schemas.StaticData.model_validate(service.engine.static_view())
        return data.model_dump_json().encode()

    @app.get("/api/static", response_model=schemas.StaticData)
    async def static(request: Request) -> Response:
        """Hospital and flood-point details and flood road lines, loaded once by the dashboard."""
        return cached(request, "static", static_json)

    @app.get("/api/wards")
    async def wards(request: Request) -> Response:
        """Study-area ward boundaries; ids match the keys used in `wards` messages."""

        def build() -> bytes:
            features = [
                {**f, "id": f"ward:{f['properties']['ward_no']}"} for f in service.world.wards
            ]
            return compact({"type": "FeatureCollection", "features": features})

        return cached(request, "wards", build)

    @app.get("/api/hospitals/{hospital_id}/er", response_model=schemas.ErView)
    async def emergency_room(hospital_id: str) -> dict:
        """The next few hours inside one emergency room, from the twin's current state."""
        engine = service.ready()
        if hospital_id not in engine.hospitals:
            raise HTTPException(404, "Unknown hospital")
        inputs = engine.er_inputs(hospital_id)  # read on the loop, simulate off it
        about = {"name": engine.hospitals[hospital_id].name, "clock": engine.clock}
        view = await asyncio.to_thread(run_view, **inputs)
        return {"hospital_id": hospital_id, **about, **view}

    def unit_known(unit: str) -> str:
        if unit not in service.ready().ambulances:
            raise HTTPException(404, "Unknown ambulance")
        return unit

    def hospital_known(hospital_id: str) -> str:
        if hospital_id not in service.ready().hospitals:
            raise HTTPException(404, "Unknown hospital")
        return hospital_id

    @app.get("/api/driver/units", response_model=list[schemas.DriverUnit])
    async def driver_units() -> list[dict]:
        return [{"id": a.id, "status": a.status} for a in service.ready().ambulances.values()]

    @app.get("/api/driver/{unit}", response_model=schemas.DriverPlan)
    async def driver_plan(unit: str) -> dict:
        return service.driver_plan(unit_known(unit))

    @app.post("/api/driver/{unit}/status", response_model=schemas.DriverPlan)
    async def crew_status(unit: str, request: schemas.CrewStatusRequest) -> dict:
        return service.crew_status(unit_known(unit), request.status)

    @app.post("/api/driver/{unit}/accept", response_model=schemas.DriverPlan)
    async def crew_accept(unit: str, request: schemas.HospitalChoice) -> dict:
        return service.crew_accept(unit_known(unit), hospital_known(request.hospital_id))

    @app.post("/api/driver/{unit}/request", response_model=schemas.ChangeRequest)
    async def crew_request(unit: str, request: schemas.HospitalChoice) -> dict:
        return service.crew_request(unit_known(unit), hospital_known(request.hospital_id))

    @app.post("/api/driver/{unit}/flood-ahead", response_model=schemas.DriverPlan)
    async def flood_ahead(unit: str) -> dict:
        """A simulated what-if for the demonstration. It changes the shared twin."""
        return service.flood_ahead(unit_known(unit))

    @app.post("/api/driver/requests/{request_id}", response_model=schemas.ChangeRequest)
    async def decide_request(request_id: str, decision: schemas.RequestDecision) -> dict:
        try:
            return service.decide_request(request_id, decision.approve)
        except UnknownRequest:
            raise HTTPException(404, "That request is no longer open") from None

    @app.post("/api/driver-live", response_model=schemas.LiveRoute)
    async def driver_live(request: schemas.LiveRequest) -> dict:
        """A route from a real GPS position. The position is used for this answer only."""
        if request.hospital_id:
            hospital_known(request.hospital_id)
        return live_route(service.ready(), request.lon, request.lat, request.hospital_id)

    @app.get("/api/roads")
    async def roads(request: Request) -> Response:
        """Road lines for the offline basemap, one per pair of junctions."""
        return cached(request, "roads", road_lines)

    def road_lines() -> bytes:
        network, seen, lines = service.world.network, set(), []
        for edge in range(network.edge_count):
            pair = frozenset((int(network.edge_u[edge]), int(network.edge_v[edge])))
            if pair in seen:
                continue
            seen.add(pair)
            kind = network.highway[edge].removesuffix("_link")
            major = kind in ("motorway", "trunk", "primary", "secondary", "tertiary")
            path = [[round(float(x), 5), round(float(y), 5)] for x, y in network.coords[edge]]
            lines.append({"major": major, "path": path})
        return compact({"lines": lines})

    @app.get("/api/sources", response_class=PlainTextResponse)
    async def sources() -> str:
        return (ROOT / "data" / "SOURCES.md").read_text(encoding="utf-8")

    @app.websocket("/ws")
    async def stream(socket: WebSocket, driver: str | None = None) -> None:
        """The dashboard's channel, or with ?driver=<ambulance> one ambulance's channel."""
        await socket.accept()
        if service.engine is None:
            await socket.close(code=1013, reason="loading")
            return
        if driver is not None and driver not in service.engine.ambulances:
            await socket.close(code=1008, reason="unknown ambulance")
            return
        queue = service.drivers.subscribe(service.engine, driver) if driver else service.subscribe()

        async def send() -> None:
            while True:
                await socket.send_text(await queue.get())

        async def receive() -> None:
            while True:
                text = await socket.receive_text()
                with contextlib.suppress(json.JSONDecodeError, AttributeError):
                    if json.loads(text).get("type") == "resync":
                        texts = (
                            service.drivers.full(service.engine, driver) if driver
                            else service.catch_up()
                        )  # fmt: skip
                        refill(queue, texts)

        tasks = [asyncio.create_task(send()), asyncio.create_task(receive())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                with contextlib.suppress(WebSocketDisconnect, RuntimeError, asyncio.QueueFull):
                    task.result()
        finally:
            if driver:
                service.drivers.unsubscribe(service.engine, driver, queue)
            else:
                service.clients.discard(queue)
            for task in tasks:
                task.cancel()

    def openapi() -> dict:
        if app.openapi_schema:
            return app.openapi_schema
        document = get_openapi(title=app.title, version=app.version, routes=app.routes)
        _, extra = models_json_schema(
            [(m, "serialization") for m in schemas.MESSAGES],
            ref_template="#/components/schemas/{model}",
        )
        for name, schema in extra["$defs"].items():
            document["components"]["schemas"].setdefault(name, schema)
        app.openapi_schema = document
        return document

    app.openapi = openapi
    return app


app = create_app()
