"""What the agents pass to each other and hand to the coordinator."""

from typing import Literal

from pydantic import BaseModel

Trigger = Literal["hidden_surge", "road_closed", "access"]


class SurgeFact(BaseModel):
    hospital_id: str
    name: str
    predicted_percent: int
    catchment_ratio: float


class Situation(BaseModel):
    """Numbers taken from the twin between two ticks. Nothing here comes from a model's text."""

    clock: str
    trigger: Trigger
    rain_mm: int
    closed_points: list[str]
    wards_losing_access: list[str]
    residents_losing_access: int
    surges: list[SurgeFact]
    hospital_names: dict[str, str]
    horizon_hours: int
    access_minutes: float
    coverage_minutes: float
    reported_roads: list[str]


class Intervention(BaseModel):
    rank: int
    kind: Literal["relieve_hospitals", "preposition_ambulances", "alert_wards"]
    title: str
    detail: str


class PlanSummary(BaseModel):
    id: str
    covered_percent_before: int
    covered_percent_after: int
    mean_minutes_before: float
    mean_minutes_after: float
    relieve: list[str]


class AdvisoryRef(BaseModel):
    id: str
    title: str
    label: str


class Recommendation(BaseModel):
    id: str
    trigger: Trigger
    clock: str
    headline: str
    interventions: list[Intervention]
    note: str
    note_source: str
    advisories: list[AdvisoryRef]
    plan: PlanSummary
