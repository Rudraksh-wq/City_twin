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


class HospitalView(Strict):
    id: str
    name: str
    lat: float
    lon: float
    category: str
    total_beds: int
    icu_beds: int
    occupied_beds: int
    occupied_icu: int
    capacity_label: str
    capacity_source: str
    access_routes: int
    capacity_updated_s: float
    turned_away: int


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


class HospitalTick(Strict):
    id: str
    occupied_beds: int
    occupied_icu: int
    capacity_updated_s: float


class AmbulanceView(Strict):
    id: str
    lon: float
    lat: float
    progress: float
    status: str
    destination_id: str | None


class FloodTick(Strict):
    id: str
    status: Literal["normal", "watch", "closing", "closed"]
    rain_mm: float
    mm_to_close: float


class FloodPointView(FloodTick):
    name: str
    lat: float
    lon: float
    layer: str
    threshold_mm: float


class FloodRoads(Strict):
    points: dict[str, list[list[LonLat]]]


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


class OutlookView(Strict):
    hospital_id: str
    name: str
    catchment_ratio: float
    predicted: float
    predicted_without_rerouting: float
    dry: bool
    hidden_surge: bool


class ScenarioView(Strict):
    key: str
    label: str
    caption: str
    duration_s: float | None
    hours: list[str]
    start_hour: float
    rain: dict[str, list[float]]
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
    hospitals: list[HospitalView]
    ambulances: list[AmbulanceView]
    routes: dict[str, list[LonLat]]
    flood: list[FloodPointView]
    wards: dict[str, int]
    outlooks: list[OutlookView]
    events: list[EventView]
    impact: Impact
    recommendation: Recommendation | None
    reports: list[ReportView]
    drafts: Drafts
    weather: WeatherView


class Tick(Strict):
    time_s: float
    clock: str
    rain_hour: float
    rain_mm: float
    ambulances: list[AmbulanceView]
    routes: dict[str, list[LonLat]]
    hospitals: list[HospitalTick]
    flood: list[FloodTick]
    impact: Impact
    wards: dict[str, int] | None = None
    outlooks: list[OutlookView] | None = None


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
