"""Agent-based emergency room: each patient is an agent moving through the room.

A patient arrives, is triaged, waits for an emergency bed (red before yellow before green), is seen
by a nurse and a doctor, waits for investigations, then leaves or is shifted to a ward. A patient
being admitted keeps the emergency bed until an inpatient bed is free. Staff are not modelled.
"""

import heapq
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import count

import numpy as np
import yaml

from citycare.config import ROOT

TRIAGE = ("red", "yellow", "green")
IN_BED = ("nursing", "doctor", "investigation", "shifting")


@lru_cache(maxsize=1)
def load_config() -> dict:
    return yaml.safe_load((ROOT / "config" / "er.yaml").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Room:
    category: str
    label: str
    beds: int
    dry_arrivals_per_hour: float
    admitted_share: float


def room_for(hospital_id: str, total_beds: int, config: dict) -> Room:
    owner = "government" if hospital_id in config["government_hospitals"] else "private"
    size = "large" if total_beds > config["large_hospital_beds"] else "small"
    key = f"{owner}_{size}"
    figures = config["categories"][key]
    return Room(
        category=key,
        label=figures["label"],
        beds=max(1, round(total_beds * figures["ed_bed_share"])),
        dry_arrivals_per_hour=figures["daily_patients"]
        / figures["inpatient_beds"]
        * total_beds
        / 24,  # fmt: skip
        admitted_share=figures["admitted_share"],
    )


def admission_chance(admitted_share: float, shares: dict) -> dict[str, float]:
    """The sickest are admitted first until the published admitted share is reached."""
    left, chance = admitted_share, {}
    for colour in TRIAGE:
        chance[colour] = min(1.0, left / shares[colour])
        left = max(0.0, left - shares[colour])
    return chance


@dataclass(eq=False)
class Patient:
    arrived: float
    triage: str
    admitted: bool
    minutes: dict[str, float]
    bed: int | None = None
    seated: float | None = None
    left: float | None = None
    finished_at: float = field(default=np.inf)  # when the last stage ends, once seated

    def stage(self, now: float) -> str:
        elapsed = now - self.seated
        for name in IN_BED:
            elapsed -= self.minutes[name]
            if elapsed < 0:
                return name
        return "boarding"


def _durations(rng: np.random.Generator, spec: dict, size: int) -> np.ndarray:
    """Log-normal with the published mean and spread, kept inside the observed range."""
    variance = np.log1p((spec["sd"] / spec["mean"]) ** 2)
    values = rng.lognormal(np.log(spec["mean"]) - variance / 2, np.sqrt(variance), size)
    return np.clip(values, spec["min"], spec["max"])


def _patients(
    rng: np.random.Generator, room: Room, multiplier: float, config: dict
) -> list[Patient]:
    """Everyone who arrives from the start of the warm-up to the end of the horizon (minutes)."""
    shares = config["triage_shares"]
    chance = admission_chance(room.admitted_share, shares)
    patients = []
    for start, end, rate in (
        (-config["warmup_hours"] * 60, 0, room.dry_arrivals_per_hour),
        (0, config["horizon_hours"] * 60, room.dry_arrivals_per_hour * multiplier),
    ):
        size = int(rng.poisson(rate * (end - start) / 60))
        arrivals = np.sort(rng.uniform(start, end, size)).tolist()
        colours = rng.choice(len(TRIAGE), size, p=[shares[c] for c in TRIAGE]).tolist()
        draws = rng.random(size).tolist()
        stages = {n: _durations(rng, spec, size).tolist() for n, spec in config["stages"].items()}
        for k in range(size):
            triage = TRIAGE[colours[k]]
            admitted = draws[k] < chance[triage]
            minutes = {name: values[k] for name, values in stages.items()}
            if not admitted:
                minutes["shifting"] = 0.0
            patients.append(Patient(arrivals[k], triage, admitted, minutes))
    return patients


def dry_day_load(room: Room, config: dict) -> float:
    """Bed-hours wanted per bed-hour available on a dry day. At 1 or more the queue only grows."""
    mean = {name: spec["mean"] for name, spec in config["stages"].items()}
    in_bed = mean["nursing"] + mean["doctor"] + mean["investigation"]
    in_bed += room.admitted_share * mean["shifting"]
    return room.dry_arrivals_per_hour * in_bed / 60 / room.beds


def simulate(
    room: Room,
    multiplier: float,
    free_inpatient_beds: int,
    discharges_per_hour: float,
    seed: int,
    config: dict,
) -> list[Patient]:
    """One run. Times are minutes from now; inpatient beds are counted from now on."""
    rng = np.random.default_rng(seed)
    patients = _patients(rng, room, multiplier, config)
    end = config["horizon_hours"] * 60
    order = count()
    events: list[tuple[float, int, str, Patient | None]] = []
    for p in patients:
        heapq.heappush(events, (p.arrived + p.minutes["triage"], next(order), "triaged", p))
    freed = 0.0
    while discharges_per_hour > 0:
        freed += rng.exponential(60 / discharges_per_hour)
        if freed >= end:
            break
        heapq.heappush(events, (freed, next(order), "ward_bed", None))

    free = list(range(room.beds - 1, -1, -1))
    queues = {colour: deque() for colour in TRIAGE}
    boarding: deque[Patient] = deque()
    ward_free = free_inpatient_beds

    def seat(now: float) -> None:
        for colour in TRIAGE:
            while free and queues[colour]:
                p = queues[colour].popleft()
                p.bed, p.seated = free.pop(), now
                p.finished_at = now + sum(p.minutes[name] for name in IN_BED)
                heapq.heappush(events, (p.finished_at, next(order), "done", p))

    def leave(p: Patient, now: float) -> None:
        p.left = now
        free.append(p.bed)
        seat(now)

    while events:
        now, _, kind, p = heapq.heappop(events)
        if now > end:
            break
        if kind == "triaged":
            queues[p.triage].append(p)
            seat(now)
        elif kind == "done":
            if not p.admitted or now < 0:  # before "now" the wards are assumed to have room
                leave(p, now)
            elif ward_free > 0:
                ward_free -= 1
                leave(p, now)
            else:
                boarding.append(p)
        elif boarding:  # a ward bed came free and someone is waiting for it
            leave(boarding.popleft(), now)
    return patients


def _waiting(p: Patient, now: float) -> bool:
    ready = p.arrived + p.minutes["triage"]
    return ready <= now and (p.seated is None or p.seated > now)


def _in_bed(p: Patient, now: float) -> bool:
    return p.seated is not None and p.seated <= now and (p.left is None or p.left > now)


def frames(patients: list[Patient], beds: int, config: dict) -> list[dict]:
    out = []
    patients = [p for p in patients if p.left is None or p.left > 0]
    for minute in range(0, config["horizon_hours"] * 60 + 1, config["frame_minutes"]):
        room: list[dict | None] = [None] * beds
        waiting = dict.fromkeys(TRIAGE, 0)
        for p in patients:
            if _in_bed(p, minute):
                room[p.bed] = {"triage": p.triage, "stage": p.stage(minute)}
            elif _waiting(p, minute):
                waiting[p.triage] += 1
        out.append({"minute": minute, "beds": room, "waiting": waiting})
    return out


def measure(patients: list[Patient], beds: int, config: dict) -> dict[str, float]:
    end = config["horizon_hours"] * 60
    present = [p for p in patients if p.left is None or p.left > 0]
    marks = range(0, end + 1, config["frame_minutes"])
    queue = [sum(_waiting(p, m) for p in present) for m in marks]
    full = [sum(_in_bed(p, m) for p in present) >= beds for m in marks]
    boarding = sum(_in_bed(p, end) and p.stage(end) == "boarding" for p in present)
    return {
        "arrivals": float(sum(0 <= p.arrived < end for p in present)),
        "mean_queue": float(np.mean(queue)),
        "longest_queue": float(max(queue)),
        "full_share": float(np.mean(full)),
        "boarding_at_end": float(boarding),
    }


def run_view(
    hospital_id: str,
    total_beds: int,
    multiplier: float,
    free_inpatient_beds: int,
    discharges_per_hour: float,
    config: dict | None = None,
) -> dict:
    """The room now against the same room on a dry day, with one run kept for playback.

    No figures are given when the published numbers overfill the room even on a dry day: the queue
    would then only measure how long the model had been running.
    """
    config = config or load_config()
    room = room_for(hospital_id, total_beds, config)
    load = dry_day_load(room, config)
    results: dict[str, dict | None] = {"now": None, "dry_day": None}
    playback: list[dict] = []
    # A dry day assumes wards have room, so the difference shows what the flood adds.
    scenarios = (("now", multiplier, free_inpatient_beds), ("dry_day", 1.0, 10**6))
    for name, factor, ward_free in scenarios if load < 1 else ():
        measured = []
        for run in range(config["runs"]):
            patients = simulate(room, factor, ward_free, discharges_per_hour,
                                config["seed"] + run, config)  # fmt: skip
            measured.append(measure(patients, room.beds, config))
            if name == "now" and run == 0:
                playback = frames(patients, room.beds, config)
        results[name] = {
            key: round(float(np.mean([m[key] for m in measured])), 2) for key in measured[0]
        }
    return {
        "category": room.label,
        "ed_beds": room.beds,
        "arrival_multiplier": round(multiplier, 2),
        "free_inpatient_beds": free_inpatient_beds,
        "horizon_hours": config["horizon_hours"],
        "runs": config["runs"],
        "dry_day_load": round(load, 2),
        **results,
        "frames": playback,
    }
