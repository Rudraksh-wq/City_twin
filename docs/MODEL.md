# Hospital-load forecaster

XGBoost regression predicting the share of beds demanded 4 hours ahead. A value above 1 means demand exceeds capacity.

**All training and test data is synthetic**, generated from the demand assumptions in
`config/simulation.yaml`. The scores show that the model recovers those assumptions. They
say nothing about accuracy on real hospitals.

Inputs: occupancy, recent_arrivals_per_bed, catchment_ratio, rain_3h_mm, closed_point_share, access_routes, total_beds.

Samples: 12000, held out: 2400, seed: 20220905.

| Held-out synthetic data | MAE | RMSE | R2 |
| --- | --- | --- | --- |
| Model | 0.03636 | 0.05334 | 0.9291 |
| Baseline: occupancy unchanged | 0.10489 | 0.16986 | 0.2805 |

Retrain with `uv run python -m citycare.ml.load_forecaster`.
