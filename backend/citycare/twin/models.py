"""State records shared by the repository, the engine and the API."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

AmbulanceStatus = Literal[
    "idle", "to_incident", "on_scene", "to_hospital", "handover", "repositioning"
]
DataLabel = Literal["Real", "Estimated", "Simulated"]


class Hospital(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    category: str
    total_beds: int = Field(ge=0)
    icu_beds: int = Field(ge=0)
    occupied_beds: int = Field(ge=0)
    occupied_icu: int = Field(ge=0)
    capacity_label: DataLabel
    capacity_source: str
    capacity_updated_at: str

    @model_validator(mode="after")
    def within_capacity(self) -> "Hospital":
        if self.icu_beds > self.total_beds:
            raise ValueError("ICU beds exceed total beds")
        if self.occupied_icu > self.icu_beds:
            raise ValueError("occupied ICU beds exceed ICU beds")
        if self.occupied_beds > self.total_beds - self.icu_beds:
            raise ValueError("occupied general beds exceed general beds")
        return self


class Ambulance(BaseModel):
    id: str
    lat: float
    lon: float
    status: AmbulanceStatus = "idle"
    base_hospital_id: str
    destination_id: str | None = None
    route: list[tuple[float, float]] = Field(default_factory=list)


class Event(BaseModel):
    id: int | None = None
    sim_time: str
    kind: str
    severity: Literal["info", "warning", "critical"] = "info"
    message: str
    data: dict = Field(default_factory=dict)
