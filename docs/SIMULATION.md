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

`uv run python scripts/benchmark.py` on the development laptop (headless, 2026-12-04): start-up
3.5 s, tick mean 3.1 ms, p95 7.6 ms, largest 15.9 ms; message mean 1.4 KB, largest 8.8 KB.

## The scripted demo

Replay of 5 Sept 2022 with the default seed. At 30x speed: first roads close at about 30 s, first
plan approved at 38 s, Kannada report at 42 s and verified at 47 s, hidden-surge warning at 50 s,
second approval at 54 s, end at 90 s. Final impact on 2026-12-04: 5.2 ambulance minutes saved,
2 hospitals kept at or under capacity, 26 wards and about 16,500 residents without timely access.

This is one seed. Over 20 seeds the benefit varies and is sometimes negative (table above).

In the rain model Silk Board closes from rain at about 31 s. Bellandur only reaches "closing"; in
the demo its road closes because the coordinator verifies the report.

## Measured performance

Measured on 2026-12-04 on a Windows 11 laptop on mains power, browser and backend on the same
machine, scripted demo at 30x.

| Target | Measured |
| --- | --- |
| Startup under 5 s | 3.4 s to load the twin |
| Compute per tick under 15 ms at p99, browser running | 9.7 ms at p99, largest 20.0 ms (see tick timing) |
| Message under 20 KB on the wire | see below |
| Map at 60 fps | 71 to 72 fps with GPU rendering; much slower with software rendering |

On battery with the processor throttled, everything ran 4 to 5 times slower (startup 19 s, plan
build about 1 s) and the browser test timed out. Plug in for a demo.

The scripted demo hands over a finished plan a fixed 25 ticks after asking for it, so the run is
the same each time. If planning takes longer than that, the twin waits.

## Tick timing with the browser running

`uv run python scripts/bench_tick.py --minutes 5`: real servers, a visible Chromium window on the
RTX 3050 replaying the scripted demo about four times over, mains power, 2026-12-04. Compute is the
whole tick on the server loop (simulation step, messages, drafts). The gap is wall-clock time from
one tick to the next, target 100 ms.

| ms | p50 | p95 | p99 | max | ticks over 15 ms |
| --- | --- | --- | --- | --- | --- |
| Compute, before | 1.99 | 8.75 | 14.51 | 37.79 | 28 of 2827 |
| Compute, after | 1.75 | 6.24 | 9.65 | 19.95 | 4 of 2836 |
| Gap, before | 94.6 | 110.4 | 122.2 | 138.9 | |
| Gap, after | 100.0 | 100.5 | 100.7 | 117.8 | |

Causes found by timing each part of the tick, and the fixes:

- Preparing a plan rebuilt a fixed list of ambulance waiting sites on the tick loop (about 14 ms).
  It is now built once.
- The catchment calculation allocated an extra matrix, and the forecaster used worker threads for a
  few dozen rows. Both are gone.
- Draft texts are rebuilt on the next quiet tick when the current one is busy (at most five ticks
  later). Drafts feed nothing back into the simulation, and the demo's figures did not change.
- asyncio's timer follows the 15.6 ms Windows clock. The loop now waits with a high-resolution
  timer and corrects drift.
- Python garbage collection and message serialisation were measured and were not causes.

The four remaining ticks over 15 ms (largest 20.0 ms): two rebuilt drafts (about 11 ms) after a
step of 7 to 8 ms, just under the level at which drafts wait; two fell while the planner thread was
running, with the step itself at 17 ms and almost no processor time of its own, which means it was
waiting for Python's interpreter lock. Both appear at the same point of every other replay. A
separate planner process would remove the second kind and was not judged worth its complexity.

In the same runs the browser drew at 142 to 143 frames a second (median frame 6.9 ms). The
longest frame was 41.7 ms before and 76.5 ms after, one frame over 50 ms in the second run; its
cause was not investigated here.

## Socket message sizes

Counted on a real socket by `tests/test_wire.py` (a proxy between server and client), through one
whole scripted demo and a reconnect at its end. The test fails if any message exceeds 20 KB.

| Message | Largest on the wire | Largest as JSON |
| --- | --- | --- |
| Starting snapshot | 1.2 KB | 6.0 KB |
| Snapshot on reconnect at the end | 5.6 KB | 24.2 KB |
| Tick | 1.6 KB | 6.7 KB |
| Drafts | 1.7 KB | 11.8 KB |
| Citizen report | 1.5 KB | 6.2 KB |

Before this change (2026-12-04, measured by deflating the JSON): starting snapshot 24.2 KB of JSON,
5.1 KB deflated; at the end 63.0 KB and 13.8 KB. Hospital and flood-point details and flood road
lines are now served once by `GET /api/static` (42 KB, 8 KB gzipped). Ward boundaries are 101 KB
gzipped and the offline road lines 270 KB gzipped, loaded only when needed. All three carry an ETag.
MessagePack was measured and rejected: deflated, the end snapshot was 9.2 KB against 5.7 KB for JSON.

## Emergency room view

Click a hospital. Code in `backend/citycare/er/model.py`, figures in `config/er.yaml` (sources D20
and D21). Each patient is an agent: triage, wait for an emergency bed (red first), nurse, doctor,
tests, then home or ward. Arrivals are the category's published daily patients scaled by bed count,
multiplied by how much the twin's demand for that hospital has risen (rain and rerouting). Ward beds
free now come from the twin. No language model is involved.

Assumptions of ours: stage times are log-normal around the published mean and spread; the sickest
are admitted first up to the published admitted share; ward beds that come free go to whoever is
waiting in the emergency room; four hours ahead after a one-day warm-up; 20 runs averaged.

Limits: staff are not modelled; bed and patient medians come from many hospitals and timings from
one; specialist hospitals use general figures. For government hospitals under 300 beds the figures
overfill the room on a dry day, so no numbers are shown.

## Driver view

`backend/citycare/driver/`: instructions from road names and bearing changes, ranking from
`config/driver.yaml`, one tracker per watched ambulance. A route is rebuilt only when it changes.
`/ws?driver=<unit>` sends a full view when something shown changes and a small position message each
tick. With one Driver tab open (2026-12-04, 2 minutes) tick compute p99 was 16.03 ms against a
15 ms target; see docs/VERIFICATION.md.
