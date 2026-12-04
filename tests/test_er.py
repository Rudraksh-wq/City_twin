import pytest

from citycare.er.model import admission_chance, load_config, room_for, run_view, simulate


@pytest.fixture(scope="module")
def config():
    return load_config()


def test_room_comes_from_published_category_figures(config):
    room = room_for("H03", 206, config)  # a private hospital under 300 beds
    assert room.category == "private_small"
    assert room.beds == round(206 * 0.05)
    assert room.dry_arrivals_per_hour == pytest.approx(25 / 200 * 206 / 24)
    assert room_for("H10", 888, config).category == "government_large"


def test_sickest_are_admitted_first(config):
    chance = admission_chance(0.37, config["triage_shares"])
    assert chance["red"] == 1 and chance["green"] == 0
    assert 0.08 + 0.45 * chance["yellow"] == pytest.approx(0.37)


def test_patients_never_share_a_bed(config):
    room = room_for("H01", 1350, config)
    patients = simulate(room, 2.0, 5, 40.0, 1, config)
    stays = sorted(
        (p.bed, p.seated, p.left if p.left is not None else float("inf"))
        for p in patients
        if p.bed is not None
    )
    for (bed, _, left), (other, seated, _) in zip(stays, stays[1:], strict=False):
        assert bed != other or seated >= left
    assert {p.bed for p in patients if p.bed is not None} <= set(range(room.beds))


def test_more_demand_means_longer_waits_and_the_run_repeats():
    calm = run_view("H06", 250, 1.0, 40, 8.0)
    surge = run_view("H06", 250, 2.5, 40, 8.0)
    assert surge["now"]["arrivals"] > calm["now"]["arrivals"]
    assert surge["now"]["mean_queue"] > calm["now"]["mean_queue"]
    assert surge["dry_day"] == calm["dry_day"]
    assert surge == run_view("H06", 250, 2.5, 40, 8.0)
    assert len(surge["frames"]) == 49
    assert all(len(f["beds"]) == surge["ed_beds"] for f in surge["frames"])


def test_full_wards_keep_admitted_patients_in_emergency_beds():
    roomy = run_view("H01", 1350, 1.5, 200, 40.0)
    full = run_view("H01", 1350, 1.5, 0, 0.0)
    assert full["now"]["boarding_at_end"] > roomy["now"]["boarding_at_end"] == 0


def test_no_figures_when_the_published_numbers_overfill_the_room():
    view = run_view("H12", 100, 1.5, 10, 3.0)  # a government hospital under 300 beds
    assert view["dry_day_load"] > 1
    assert view["now"] is None and view["dry_day"] is None and view["frames"] == []
