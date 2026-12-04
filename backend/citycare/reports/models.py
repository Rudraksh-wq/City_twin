"""What the coordinator sees for each report."""

from typing import Literal

from pydantic import BaseModel

from citycare.reports.extract import Issue, Translation

LonLat = tuple[float, float]


class Candidate(BaseModel):
    id: str
    place: str
    kind: str
    confidence: float | None  # None when the coordinator picked the road
    lon: float
    lat: float
    road: str
    edges: list[int]
    lines: list[list[LonLat]]
    context: list[str]  # facts that may help; none of them prove the report


class ReportView(BaseModel):
    id: str
    channel: Literal["app"]
    status: Literal["pending", "verified", "rejected"]
    received_clock: str
    label: str
    original: str
    language: Literal["en", "kn"]
    english: str
    issue: Issue
    severity_words: list[str]
    places: list[str]
    extracted_by: str
    translation: Translation
    candidates: list[Candidate]
    verified_candidate: str | None = None
    effect: Literal["close", "slow"] | None = None
