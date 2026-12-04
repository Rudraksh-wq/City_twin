"""The shared contract. TypeScript types are generated from these through OpenAPI."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from citycare.agents.models import Recommendation
from citycare.drafts.models import Drafts
from citycare.reports.models import ReportView
from citycare.weather.models import Mode, Preset, WeatherView

CONTRACT_VERSION = 1
Speed = Literal[1, 10, 30, 60]
LonLat = tuple[float, float]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Health(Strict):
    status: Literal["ok", "loading", "error"]
    version: str
    llm_provider: str


class Perf(Strict):
    ticks: int
    mean_ms: float
    max_ms: float
    snapshot_bytes: int  # last full snapshot, as JSON
    snapshot_wire_bytes: int  # the same, deflated as the socket sends it
    tick_bytes: int
    tick_wire_bytes: int


class HospitalStatic(Strict):
    id: str
    name: str
    lat: float
    lon: float
    category: str
    total_beds: int
    icu_beds: int
    capacity_label: str
    capacity_source: str
    access_routes: int


class HospitalState(Strict):
    id: str
    occupied_beds: int
    occupied_icu: int


class ErSlot(Strict):
    triage: Literal["red", "yellow", "green"]
    stage: Literal["nursing", "doctor", "investigation", "shifting", "boarding"]


class ErFrame(Strict):
    minute: int
    beds: list[ErSlot | None]
    waiting: dict[str, int]


class ErFigures(Strict):
    arrivals: float
    mean_queue: float
    longest_queue: float
    full_share: float
    boarding_at_end: float


class ErView(Strict):
    hospital_id: str
    name: str
    clock: str
    category: str
    ed_beds: int
    arrival_multiplier: float
    free_inpatient_beds: int
    horizon_hours: int
    runs: int
    dry_day_load: float
    now: ErFigures | None
    dry_day: ErFigures | None
    frames: list[ErFrame]


class AmbulanceView(Strict):
    id: str
    lon: float
    lat: float
    progress: float
    status: str
    destination_id: str | None


class FloodStatic(Strict):
    id: str
    name: str
    lat: float
    lon: float
    layer: str
    threshold_mm: float


class FloodState(Strict):
    id: str
    status: Literal["normal", "watch", "closing", "closed"]
    mm_to_close: float


class StaticData(Strict):
    """Served once over HTTP with an ETag, not over the socket."""

    hospitals: list[HospitalStatic]
    flood_points: list[FloodStatic]
    flood_roads: dict[str, list[list[LonLat]]]


class EventView(Strict):
    id: int
    sim_time: str
    kind: str
    severity: Literal["info", "warning", "critical"]
    message: str
    data: dict


class Impact(Strict):
    wards_losing_access: int
    residents_losing_access: int
    ambulance_minutes_saved: float
    hospitals_kept_below_capacity: int
    calls: int
    calls_waiting: int
    patients_delivered: int
    mean_response_minutes: float | None


class ScenarioView(Strict):
    key: str
    label: str
    caption: str
    duration_s: float | None
    first_hour: str  # hourly series from here
    start_hour: float
    rain_mean: list[float]  # mm per hour, averaged over the sampled points
    what_if_mm_per_hour: float


class SimStatus(Strict):
    running: bool
    speed: Speed
    finished: bool
    plan_approved: bool
    scripted: bool  # a demo script is acting as the coordinator


class Snapshot(Strict):
    scenario: ScenarioView
    status: SimStatus
    time_s: float
    clock: str
    rain_hour: float
    rain_mm: float
    hospitals: list[HospitalState]
    ambulances: list[AmbulanceView]
    routes: dict[str, list[LonLat]]
    flood: list[FloodState]
    wards: dict[str, int]
    events: list[EventView]
    impact: Impact
    recommendation: Recommendation | None
    weather: WeatherView


class State(Snapshot):
    """The whole current state over HTTP. On the socket, drafts and reports follow the snapshot."""

    reports: list[ReportView]
    drafts: Drafts


class Tick(Strict):
    time_s: float
    clock: str
    rain_hour: float
    rain_mm: float
    ambulances: list[AmbulanceView]
    routes: dict[str, list[LonLat]]
    hospitals: list[HospitalState]
    flood: list[FloodState]
    impact: Impact
    wards: dict[str, int] | None = None


class Ack(Strict):
    action: str
    status: SimStatus


class _Message(Strict):
    v: Literal[1] = CONTRACT_VERSION
    seq: int
    simTime: str


class SnapshotMessage(_Message):
    type: Literal["snapshot"] = "snapshot"
    payload: Snapshot


class TickMessage(_Message):
    type: Literal["tick"] = "tick"
    payload: Tick


class EventMessage(_Message):
    type: Literal["event"] = "event"
    payload: EventView


class RecommendationMessage(_Message):
    type: Literal["recommendation"] = "recommendation"
    payload: Recommendation


class AckMessage(_Message):
    type: Literal["ack"] = "ack"
    payload: Ack


class ReportMessage(_Message):
    type: Literal["report"] = "report"
    payload: ReportView


class DraftsMessage(_Message):
    type: Literal["drafts"] = "drafts"
    payload: Drafts


class WeatherMessage(_Message):
    type: Literal["weather"] = "weather"
    payload: WeatherView


class ModeRequest(Strict):
    mode: Mode


class WhatIfRequest(Strict):
    preset: Preset


MESSAGES = (
    SnapshotMessage,
    TickMessage,
    EventMessage,
    RecommendationMessage,
    AckMessage,
    ReportMessage,
    DraftsMessage,
    WeatherMessage,
)
ServerMessage = Annotated[
    SnapshotMessage
    | TickMessage
    | EventMessage
    | RecommendationMessage
    | AckMessage
    | ReportMessage
    | DraftsMessage
    | WeatherMessage,
    Field(discriminator="type"),
]


class SpeedRequest(Strict):
    speed: Speed


class ReportRequest(Strict):
    text: str = Field(min_length=1, max_length=500)
    channel: Literal["app"] = "app"


class SampleReport(Strict):
    id: str
    label: str
    language: Literal["en", "kn"]
    text: str


class LocateRequest(Strict):
    lon: float
    lat: float


class VerifyRequest(Strict):
    candidate_id: str
    effect: Literal["close", "slow"] = "close"


class RunRequest(Strict):
    scenario: Literal["sept_2022", "may_2025"] = "sept_2022"
    scripted: bool = False
