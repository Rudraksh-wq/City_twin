import json

import numpy as np

from citycare.data.paths import load_config
from citycare.ml import load_forecaster as lf
from citycare.sim.demand import arrivals_per_hour, discharge_probability

ROW = dict(
    occupancy=0.8,
    recent_arrivals_per_bed=0.015,
    catchment_ratio=1.0,
    rain_3h_mm=0.0,
    closed_point_share=0.0,
    access_routes=4,
    total_beds=200,
)


def test_normal_demand_balances_discharges():
    demand = load_config("simulation")["demand"]

    arrivals = arrivals_per_hour(100, 1.0, 0.0, demand)

    assert np.isclose(arrivals, 100 * demand["typical_occupancy"] / demand["average_stay_hours"])
    assert 0 < discharge_probability(4, demand) < 4 / demand["average_stay_hours"]


def test_generator_is_deterministic():
    first, second = lf.generate(200, seed=1), lf.generate(200, seed=1)

    assert np.array_equal(first[0], second[0]) and np.array_equal(first[1], second[1])


def test_trained_model_beats_no_change_baseline():
    _, metrics = lf.train(samples=4000, seed=3)

    assert metrics["data"] == "synthetic"
    assert metrics["model"]["mae"] < 0.8 * metrics["baseline_no_change"]["mae"]


def test_saved_model_predicts_more_load_for_rerouted_demand():
    surge = ROW | dict(
        catchment_ratio=2.5, recent_arrivals_per_bed=0.04, rain_3h_mm=60.0, closed_point_share=0.5
    )

    calm, busy = lf.forecast([ROW, surge])

    assert busy > calm + 0.05
    assert json.loads(lf.METRICS_PATH.read_text())["data"] == "synthetic"
