# Verification

One table of what the README and docs/PROJECT.md claim, what was measured, how, and when.
"Pending" means nobody has confirmed it. Figures are from one Windows 11 laptop (RTX 3050 6GB).

## Claims

| Claim | Result | How verified | Date |
| --- | --- | --- | --- |
| Full demo about 90 s at 30x | end at 90 s | timed scripted demo (docs/SIMULATION.md) | 2026-12-04 |
| 10 ticks a second | mean gap 100.0 ms | `scripts/bench_tick.py` | 2026-12-04 |
| Compute per tick under 15 ms, browser running | met: p99 9.65 ms, max 19.95, 4 of 2836 ticks over | benchmark, 5 min | 2026-12-04 |
| The same with a Driver tab open | **not met: p99 16.03 ms** (p50 2.4, p95 11.18, max 81.89) | benchmark, 2 min; cause not investigated | 2026-12-04 |
| Messages under 20 KB on the wire | met: largest 5.6 KB (reconnect at end); driver channel under 20 KB | `tests/test_wire.py`, `tests/test_driver.py` | 2026-12-04 |
| 60 fps with a GPU, dispatcher alone | met: 142 to 143 fps; one frame over 50 ms (76.5 ms) | headed browser benchmark | 2026-12-04 |
| 60 fps, Driver view | met: 143.9 fps, none over 50 ms | benchmark, 2 min | 2026-12-04 |
| Dispatcher window with a Driver window open | average 88.9 fps, 45 frames over 50 ms | same run | 2026-12-04 |
| 60 fps without a GPU | not met: much slower; no warning or low-power mode | software rendering seen in earlier runs; feature 25 skipped | 2026-12-04 |
| Startup under 5 s | 3.4 s to load the twin (19 s on battery) | `scripts/benchmark.py` | 2026-12-04 |
| Demo figures: 5.2 min saved, 2 hospitals, 26 wards, 16,547 residents | reproduced, one seed | scripted demo | 2026-12-04 |
| Runs without an API key | pass | all tests and CI use the mock | 2026-12-04 |
| Gemini reads and translates reports | verified live | real calls, see below | 2026-12-04 |
| Gemini rewords the recommendation note | pending: fake replies only | feature 27 skipped | |
| OpenAI provider | unverified, no key | | |
| Kannada report changes nothing until verified | pass | Playwright `flood.spec.ts` | 2026-12-04 |
| Drafts are never sent | pass: copy or download only | Playwright and code review | 2026-12-04 |
| Offline basemap from cached roads | pass with the basemap forced | Playwright (`?basemap=offline`) | 2026-12-04 |
| Whole app with the network blocked | pending | feature 28 deferred | |
| Manual disconnect test (Wi-Fi off) | pending | | |
| Data labelled Real, Estimated or Simulated | present in panels, README and data/SOURCES.md | manual check | 2026-12-04 |
| Driver: instructions, ranking, statuses, requests, reroute | pass | `tests/test_driver.py` | 2026-12-04 |
| Driver view layout, phone and laptop size | looked at | headless screenshots | 2026-12-04 |
| Driver view phone browser test, start to end | pending: skipped on the owner's instruction before it passed | `frontend/e2e/driver.spec.ts` | |
| Driver view on a real phone over Wi-Fi | pending | | |
| Real GPS and spoken instructions on a device | pending | | |
| Fresh clone from GitHub: `make setup` | pass, 38 s | new temporary folder, no `.env` | 2026-12-04 |
| Fresh clone from GitHub: `make demo` | pending: stopped on the owner's instruction before it reported a result | | |
| `make preflight` and runbook | not built | feature 29 skipped | |

## Gemini and Kannada reports (2026-12-04)

Model reading reports: `gemini-3.5-flash-lite` through the Interactions API, `store: false`,
structured output with a JSON schema, thinking level minimal.

Test set: `data/sim/citizen_reports_generated.json`, 17 Simulated reports written by a different
model (`gemini-3.6-flash`) about places drawn by seeded random sampling from the gazetteer. One of
18 was removed on review because it was entirely in English. Eight are Kannada typed in Latin
letters.

| Check | Result | How |
| --- | --- | --- |
| Right road or landmark in the top 3, with Gemini | 13 of 17 | `scripts/eval_reports.py --record`, real calls |
| The same without a model | 10 of 17 | same script |
| Reply time over the 17 real calls | mean 5.6 s, slowest 13.1 s (free tier, includes any retries) | same run |
| End to end in the app with a new typed report | translated and placed in 2.9 s; Sony World Signal ranked first | real servers and Gemini, headless browser |
| Ticks during that call | 29 ticks, worst compute 3.5 ms, worst gap 100.6 ms | `/api/perf/ticks` |
| Replay of recorded replies | passes without a key | `tests/test_gemini_reports.py` |

A hit means a suggestion carries the expected name or, for a junction or flood point, lies within
250 m of it. The four misses with Gemini: "8th Main" (matched "8th Main Road", a different place
in the gazetteer), "HAL Old Airport Road" (matched "HAL Airport Road"), "Neelasandra Bazaar Street"
(only the area, Neelasandra) and "Munnekolalu" (no suggestion). The set is small, and one model
wrote it about another model's task, so it says little about real messages from real people.
