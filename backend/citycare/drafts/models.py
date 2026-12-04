"""Draft messages for a coordinator to copy or download."""

from pydantic import BaseModel

BANNER = "Draft only. Nothing is sent. Signal holds and real delivery need an operational partner."


class PreAlert(BaseModel):
    ambulance_id: str
    hospital_id: str
    hospital: str
    provisional: bool  # destination not final until the patient is on board
    eta_minutes: int
    capability: str
    capacity_age_minutes: int
    capacity_updated_clock: str
    stale: bool
    text: str


class CorridorRequest(BaseModel):
    ambulance_id: str
    hospital: str
    eta_minutes: int
    route: list[str]  # named roads and the junctions between them, in driving order
    text: str


class Drafts(BaseModel):
    banner: str = BANNER
    prepared_clock: str = ""
    prealerts: list[PreAlert] = []
    police: list[CorridorRequest] = []
