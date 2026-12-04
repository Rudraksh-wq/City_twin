"""Mutable records the live engine works on."""

from dataclasses import dataclass, field


@dataclass
class HospitalState:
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
    node: int
    access_routes: int
    capacity_updated_s: float = 0.0
    turned_away: int = 0

    @property
    def occupancy(self) -> float:
        return (self.occupied_beds + self.occupied_icu) / self.total_beds

    @property
    def icu_occupancy(self) -> float:
        return self.occupied_icu / self.icu_beds if self.icu_beds else 0.0

    def free(self, icu: bool) -> int:
        if icu:
            return self.icu_beds - self.occupied_icu
        return self.total_beds - self.icu_beds - self.occupied_beds


@dataclass
class Call:
    id: str
    node: int
    ward: str
    kind: str
    needs_icu: bool
    created_s: float
    ambulance_id: str | None = None
    arrived_s: float | None = None


@dataclass
class AmbulanceState:
    id: str
    home_node: int  # where it started; the no-plan comparison uses this
    base_node: int  # where it returns to now
    node: int
    status: str = "idle"
    path: list[int] = field(default_factory=list)
    leg: int = 0
    fraction: float = 0.0
    timer_s: float = 0.0
    target_node: int | None = None
    call: Call | None = None
    destination_id: str | None = None
    # Set only while a driver view is crewing this ambulance.
    crewed: bool = False
    reported: str | None = None  # the last step the crew pressed
    preferred_id: str | None = None  # hospital chosen by the crew or the dispatcher

    @property
    def moving(self) -> bool:
        return self.leg < len(self.path)


@dataclass(frozen=True)
class Plan:
    id: str
    sites: dict[str, int]  # ambulance id to waiting road node
    divert: tuple[str, ...]  # hospital ids to relieve
    covered_before: float
    covered_after: float
    mean_minutes_before: float
    mean_minutes_after: float
