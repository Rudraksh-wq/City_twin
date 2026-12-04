"""Hospital-load forecaster: occupancy demanded a few hours ahead, trained on synthetic data.

Run `uv run python -m citycare.ml.load_forecaster` to retrain and rewrite docs/MODEL.md.
"""

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import xgboost as xgb

from citycare.config import ROOT
from citycare.data.paths import load_config
from citycare.sim.demand import arrivals_per_hour, discharge_probability

FEATURES = (
    "occupancy",
    "recent_arrivals_per_bed",
    "catchment_ratio",
    "rain_3h_mm",
    "closed_point_share",
    "access_routes",
    "total_beds",
)
MODEL_PATH = ROOT / "data" / "sim" / "load_forecaster.json"
METRICS_PATH = ROOT / "data" / "sim" / "load_forecaster_metrics.json"


def generate(
    samples: int, seed: int, settings: dict | None = None
) -> tuple[np.ndarray, np.ndarray]:
    """Synthetic hospital-hours. The target may exceed 1: demand beyond capacity."""
    settings = settings or load_config("simulation")
    demand, horizon = settings["demand"], settings["forecaster"]["horizon_hours"]
    rng = np.random.default_rng(seed)
    beds = np.round(np.exp(rng.uniform(np.log(30), np.log(1400), samples)))
    occupancy = rng.uniform(0.45, 1.0, samples)
    rain = rng.gamma(1.2, 22.0, samples) * (rng.random(samples) > 0.25)
    closed = np.clip(rain / 90.0 + rng.normal(0, 0.15, samples), 0, 1)
    ratio = np.exp(rng.normal(0, 0.25, samples) + closed * rng.uniform(-0.3, 1.4, samples))
    routes = rng.integers(1, 12, samples)
    expected = arrivals_per_hour(beds, ratio, rain, demand)
    recent = rng.poisson(expected) / beds
    occupied = np.round(beds * occupancy).astype(int)
    leaving = rng.binomial(occupied, discharge_probability(horizon, demand))
    arriving = rng.poisson(expected * horizon)
    target = (occupied - leaving + arriving) / beds
    table = np.column_stack([occupancy, recent, ratio, rain, closed, routes, beds])
    return table, target


def _errors(predicted: np.ndarray, actual: np.ndarray) -> dict:
    residual = predicted - actual
    return {
        "mae": round(float(np.mean(np.abs(residual))), 5),
        "rmse": round(float(np.sqrt(np.mean(residual**2))), 5),
        "r2": round(float(1 - np.sum(residual**2) / np.sum((actual - actual.mean()) ** 2)), 4),
    }


def train(samples: int | None = None, seed: int | None = None) -> tuple[xgb.Booster, dict]:
    settings = load_config("simulation")
    samples = samples or settings["forecaster"]["samples"]
    seed = settings["seed"] if seed is None else seed
    table, target = generate(samples, seed, settings)
    cut = int(samples * (1 - settings["forecaster"]["test_share"]))
    # The model learns the change in occupancy, which is easier than the level.
    change = target - table[:, 0]
    matrix = xgb.DMatrix(table[:cut], label=change[:cut], feature_names=list(FEATURES))
    parameters = {"max_depth": 4, "eta": 0.05, "subsample": 0.9, "nthread": 1, "seed": seed}
    booster = xgb.train(parameters, matrix, num_boost_round=300)
    metrics = {
        "data": "synthetic",
        "samples": samples,
        "test_samples": samples - cut,
        "horizon_hours": settings["forecaster"]["horizon_hours"],
        "seed": seed,
        "model": _errors(predict(booster, table[cut:]), target[cut:]),
        "baseline_no_change": _errors(table[cut:, 0], target[cut:]),
    }
    return booster, metrics


def predict(booster: xgb.Booster, table: np.ndarray) -> np.ndarray:
    table = np.atleast_2d(table)
    return table[:, 0] + booster.predict(xgb.DMatrix(table, feature_names=list(FEATURES)))


@lru_cache(maxsize=1)
def load_model(path: Path = MODEL_PATH) -> xgb.Booster:
    booster = xgb.Booster()
    booster.load_model(path)
    # A few dozen rows: worker threads cost more than they save and make tick times uneven.
    booster.set_param({"nthread": 1})
    return booster


def forecast(rows: list[dict], booster: xgb.Booster | None = None) -> list[float]:
    """`rows` carry one value per name in FEATURES."""
    table = np.array([[row[name] for name in FEATURES] for row in rows], dtype=float)
    return [float(v) for v in predict(booster or load_model(), table)]


def report(metrics: dict) -> str:
    model, base = metrics["model"], metrics["baseline_no_change"]
    lines = [
        "# Hospital-load forecaster",
        "",
        "XGBoost regression predicting the share of beds demanded "
        f"{metrics['horizon_hours']} hours ahead. A value above 1 means demand exceeds capacity.",
        "",
        "**All training and test data is synthetic**, generated from the demand assumptions in",
        "`config/simulation.yaml`. The scores show that the model recovers those assumptions. They",
        "say nothing about accuracy on real hospitals.",
        "",
        f"Inputs: {', '.join(FEATURES)}.",
        "",
        "Samples: {samples}, held out: {test_samples}, seed: {seed}.".format(**metrics),
        "",
        "| Held-out synthetic data | MAE | RMSE | R2 |",
        "| --- | --- | --- | --- |",
        f"| Model | {model['mae']} | {model['rmse']} | {model['r2']} |",
        f"| Baseline: occupancy unchanged | {base['mae']} | {base['rmse']} | {base['r2']} |",
        "",
        "Retrain with `uv run python -m citycare.ml.load_forecaster`.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    booster, metrics = train()
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    booster.save_model(MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8", newline="\n")
    (ROOT / "docs" / "MODEL.md").write_text(report(metrics), encoding="utf-8", newline="\n")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
