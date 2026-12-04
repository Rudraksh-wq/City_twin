import pytest
from pydantic import ValidationError

from citycare.data.hospitals import load_beds
from citycare.data.paths import raw_path
from citycare.twin import seed as seeding
from citycare.twin.models import Event
from citycare.twin.repository import TwinRepository

NOW = "2022-09-05T00:00:00+05:30"


def _row(i, lat, include=True):
    return {"hospital_id": f"H{i:02d}", "name": f"Hospital {i}", "lat": lat, "lon": 77.6,
            "category": "hospital", "total_beds": 100, "icu_beds": 10, "status": "Estimated",
            "bed_source": "assumed", "include": include}  # fmt: skip


WARDS = [
    {"population_2011": 900, "population_in_study_area": 100},
    {"population_2011": 100, "population_in_study_area": 40},
]


def _seeded(rows):
    repository = TwinRepository()
    seeding.seed(repository, rows, WARDS, NOW, allow_unconfirmed=True)
    return repository


def test_seeding_waits_for_confirmation(monkeypatch):
    monkeypatch.setattr(seeding, "load_config", lambda name: {"hospital_list_confirmed": False})

    with pytest.raises(seeding.UnconfirmedHospitalList):
        seeding.seed(TwinRepository(), [], WARDS, NOW)


def test_fleet_follows_population_share():
    assert seeding.zone_fleet_size(WARDS, {"public_fleet_city": 45}) == 6


def test_seed_skips_excluded_and_starts_within_capacity():
    repository = _seeded([_row(1, 12.90), _row(2, 12.95), _row(3, 12.93, include=False)])

    hospitals = repository.hospitals()
    assert [h.id for h in hospitals] == ["H01", "H02"]
    assert all(0.6 <= h.occupied_beds / 90 <= 0.8 for h in hospitals)
    assert {a.base_hospital_id for a in repository.ambulances()} == {"H01", "H02"}


def test_seed_is_deterministic():
    rows = [_row(1, 12.90), _row(2, 12.95)]

    assert _seeded(rows).hospitals() == _seeded(rows).hospitals()


def test_updates_persist_and_invalid_occupancy_is_rejected():
    repository = _seeded([_row(1, 12.90)])
    ambulance = repository.ambulances()[0]
    repository.save_ambulance(
        ambulance.model_copy(update={"status": "to_incident", "route": [(77.6, 12.9)]})
    )

    assert repository.ambulances()[0].route == [(77.6, 12.9)]
    with pytest.raises(ValidationError):
        type(repository.hospitals()[0]).model_validate(
            {**repository.hospitals()[0].model_dump(), "occupied_icu": 11}
        )


def test_events_return_newest_first():
    repository = TwinRepository()
    first = repository.add_event(Event(sim_time=NOW, kind="rain", message="Rain rising"))
    repository.add_event(Event(sim_time=NOW, kind="flood", message="Silk Board closed"))

    assert first.id == 1
    assert [e.kind for e in repository.events()] == ["flood", "rain"]


def test_draft_list_seeds_a_zone_fleet():
    repository = TwinRepository()
    seeding.seed(repository, load_beds(raw_path("hospitals_beds")), seeding.load_wards(), NOW, True)

    assert len(repository.hospitals()) >= 15
    assert len(repository.ambulances()) == 6
