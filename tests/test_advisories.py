import pytest

from citycare.rag.advisories import default_index, load_advisories


def test_every_advisory_is_labelled_as_a_sample():
    advisories = load_advisories()

    assert len(advisories) >= 8
    assert all(a.label == "Sample" and "not issued by" in a.text for a in advisories)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("water at Silk Board junction", "silk-board-waterlogging"),
        ("Bellandur lake is overflowing", "bellandur-lake-overflow"),
        ("dry hospital filling with rerouted patients", "hospital-surge"),
        ("where should idle ambulances wait in heavy rain", "ambulance-prepositioning"),
        ("citizen report of a flooded road", "citizen-reports"),
    ],
)
def test_search_returns_the_relevant_advisory_first(query, expected):
    assert default_index().search(query)[0].advisory.id == expected


def test_unrelated_text_matches_nothing_strongly():
    assert not default_index().search("zzzz qqqq", minimum=0.2)
