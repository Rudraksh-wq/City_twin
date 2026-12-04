# Live simulation

`backend/citycare/sim/engine.py` runs the twin one tick at a time and returns only what changed.
Every assumption is in `config/simulation.yaml`, `config/flood.yaml` and `config/scenarios.yaml`.

## What is real and what is assumed

Roads, hospital locations, BBMP flood points, ward population (2011) and the shape of the rainfall
series are real. Rainfall totals are scaled (Estimated). Emergency calls, occupancy, ambulance
positions, flood thresholds, hospital demand and the length of stay are assumptions (Simulated).

The demand assumptions (24 hour average stay, 75% typical occupancy, 70% more arrivals after 50 mm
of rain, 6 minute pull towards nearer hospitals) were chosen so that a storm of a few hours has a
visible effect. They are not measurements, and results depend on them.

## Plan against no plan

When a plan is approved the engine forks a copy that never receives it. Both see the same rain and
the same calls.

- Ambulance minutes saved: waiting time without the plan minus with it. It can be negative.
- Hospitals kept below capacity: at or under 95% of beds with the plan, above 95% without it.

`uv run python scripts/evaluate_plan.py`, 20 seeds, 5 September 2022 replay, results on 2026-12-04:

| Plan approved | Mean minutes saved | Range | Better / worse | Mean hospitals kept |
| --- | --- | --- | --- | --- |
| Shortly after the first road closes | 4.3 | -6.5 to 17.5 | 15 / 3 of 20 | 0.05 |
| Shortly after the first hidden-surge warning | 0.8 | -2.1 to 5.7 | 8 / 3 of 20 | 0.25 |

The benefit is modest and not guaranteed. Pre-positioning helps most before ambulances are all busy.

## Performance

`uv run python scripts/benchmark.py` on the development laptop: start-up 3.3 s, tick mean 2.6 ms,
p95 6.4 ms, largest 13.5 ms; message mean 1.4 KB, largest 8.8 KB.

## The scripted demo

Replay of 5 Sept 2022 with the default seed. At 30x speed: first roads close at about 30 s, first
plan approved at 38 s, Kannada report at 42 s and verified at 47 s, hidden-surge warning at 50 s,
second approval at 53 s, end at 90 s. Final impact on 2026-12-04: 4.5 ambulance minutes saved,
2 hospitals kept at or under capacity, 26 wards and about 16,500 residents without timely access.

This is one seed. Over 20 seeds the benefit varies and is sometimes negative (table above).

In the rain model Silk Board closes from rain at about 31 s. Bellandur only reaches "closing"; in
the demo its road closes because the coordinator verifies the report.

