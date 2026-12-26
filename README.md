# CityCare Twin BLR

A digital twin of Bengaluru's emergency healthcare network during floods.

## Why it matters

When Bengaluru floods, an ambulance that was minutes from a hospital can be cut off by one
waterlogged junction, and a hospital far from the water can quietly fill with patients turned away
from the others. Flood data, road data and hospital data exist, but not in one picture.

This project joins them for South-East Bengaluru (Koramangala, HSR Layout, Bellandur, Silk Board)
so a coordinator can see three things early enough to act:

- which wards are losing timely ambulance access,
- which dry hospitals are about to overload from rerouted demand,
- where idle ambulances should wait.

In the replay of 5 September 2022 (131.6 mm, IMD), the model puts 26 wards, about 16,500 residents
(2011 census), beyond 14.5 minutes of a hospital. These are model results, not records of what
happened. The thresholds and demand behind them are our assumptions.

It is a decision-support prototype. A person approves every plan and verifies every citizen report,
and nothing is ever sent to a hospital, the police or the public.

![Dashboard at the end of the replay](docs/screenshots/dashboard.png)

## What it does

| | |
| --- | --- |
| Flood replay | Real hourly rainfall, scaled to reported totals, closes real BBMP flood points on the real road network |
| Access and routing | Ambulances route around closures; wards that lose timely access are shaded |
| Hidden surge | Flags hospitals that are dry but predicted to fill, using catchment changes and an XGBoost forecaster trained on synthetic data |
| Plans | Recommends where ambulances wait and where new patients go; reports the effect against the same run without the plan |
| Citizen reports | Kannada or English text is placed on the map; the simulation changes only after a coordinator verifies it |
| Drafts | Hospital pre-alerts and traffic-police corridor requests to copy or download |
| Live weather | Today's model weather, or a clearly labelled what-if rain |
| Emergency room view | Click a hospital to simulate its emergency room for four hours against a dry day |

| Citizen report | Drafts |
| --- | --- |
| ![A verified Kannada report](docs/screenshots/citizen-report.png) | ![Hospital pre-alert drafts](docs/screenshots/drafts.png) |

![Emergency room view](docs/screenshots/emergency-room.png)

## How it fits together

```mermaid
flowchart LR
  subgraph sources [Data, cached in the repository]
    osm[OpenStreetMap roads and hospitals]
    bbmp[BBMP flood points]
    census[Wards and 2011 population]
    rain[Open-Meteo rainfall]
  end
  subgraph backend [Python backend, FastAPI]
    graph_[Road and knowledge graph]
    engine[Simulation engine, 10 ticks a second]
    models[Forecaster, surge and ambulance optimiser]
    agents[Watcher, simulator and planner agents]
    reports[Report reading and gazetteer]
    llm[Language model: Gemini, or the mock without a key]
  end
  ui[React dashboard: MapLibre and deck.gl]
  person((Coordinator))

  osm --> graph_
  bbmp --> graph_
  census --> graph_
  rain --> engine
  graph_ --> engine
  engine --> models --> agents
  llm -. wording only .-> agents
  llm -. extraction only .-> reports
  reports --> ui
  agents --> ui
  engine -- WebSocket diffs --> ui
  ui --> person
  person -- approve, verify --> engine
```

All numbers come from code and models. The language model only extracts places from text and words
recommendations, and its note is checked against the computed figures.

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Node.js 22 or newer. `make` is optional.

```sh
git clone https://github.com/Rudraksh-wq/City_twin.git
cd City_twin
make setup         # or: npm install && npm run setup
make dev           # or: npm run dev
```

The dashboard is at http://localhost:5173 and the API at http://localhost:8000. No API key is
needed.

### With and without a Gemini key

| | Without a key | With `GEMINI_API_KEY` in `.env` |
| --- | --- | --- |
| Kannada translation | Only the built-in sample reports; anything else shows "Translation unavailable, showing original text" | Gemini translates any Kannada or mixed report |
| Placing a report on the map | Code matches place names in the original text | The same, with places Gemini lists as an extra signal |
| Recommendation note | Fixed template | Reworded by Gemini and dropped if it adds a figure (tested with fake replies only, not against the real service) |

Copy `.env.example` to `.env` and fill in `GEMINI_API_KEY`
([get one](https://aistudio.google.com/apikey)). Keys stay in the backend. With a key, the text of
reports you type is sent to Google; the app asks for it not to be stored. If a call fails, the app
falls back to the no-key behaviour and carries on.

## Demo

```sh
make demo          # or: npm run demo
```

This starts both servers, opens the browser and replays 5 September 2022 in about 90 seconds with
the mock model. A script acts as the coordinator, and the header says so: it approves the first
plan, files a Kannada report from Bellandur, verifies it, and approves again after the
hidden-surge warning.

- The script and its sample report always use the mock, so the run is the same every time.
  Reports you type yourself use Gemini when a key is set.
- `uv run python scripts/run_demo.py --offline` draws the map from cached roads, with no network.
- `uv run python scripts/demo_report.py` prints the same run as text.
- Plug a laptop in first. On battery the demo ran several times slower.

### What the demo's figures mean

With the default seed the run ends with 5.2 ambulance minutes saved by the plan and 2 hospitals
kept at or under 95% of beds. That is one seed. Over 20 seeds, approving at the first road closure
saved 4.3 minutes on average, ranging from 6.5 minutes worse to 17.5 better, and was worse in 3.
The benefit is modest and not guaranteed. See [docs/SIMULATION.md](docs/SIMULATION.md).

## Driver view

A second tab for the ambulance crew: open the Driver tab, or `/driver?unit=A01`. `make demo` prints
an address for a phone on the same Wi-Fi; anyone on that network can then use the controls
(`uv run python scripts/run_demo.py --local-only` keeps it to this laptop). `make dev` stays local.

It shows a heading-up map, the next turn with distance and arrival time, ranked hospitals with
occupancy and a reason worked out in code, a "What to do now" card and the job status buttons.
Status changes and requests for another hospital appear on the Dispatcher tab; a request changes
nothing until approved. Once a crew presses a button, that ambulance waits for them at the scene
and at handover until the driver view is closed.

The Sept 2022 replay on its own never closes a road under a moving ambulance. To see rerouting,
press "Simulate flooding ahead": a labelled what-if that closes a road further along the route.

Real GPS is optional and needs a secure page: it works at `localhost`, not on a phone over Wi-Fi
(HTTPS is not set up). It has been tested against the routing code, not outdoors with a device.

This is a demonstration, not certified navigation: simulated ambulances and occupancy, estimated
speeds, not for real emergency use.

Measured with a Driver tab open (2026-12-04, 2 minutes, RTX 3050, mains power): the Driver view ran
at 143.9 fps; tick compute p99 was 16.03 ms, **over the 15 ms target** (p50 2.4, p95 11.18, max
81.89); the dispatcher window averaged 88.9 fps with 45 frames over 50 ms.

## GPU notes

The map needs hardware graphics to be smooth. Measured on an RTX 3050 laptop on mains power. On a
laptop with two graphics chips, set the browser to "High performance" under Windows graphics
settings. There is no warning or low-power mode when the browser renders in software.

## Real, estimated and simulated

| Label | What carries it |
| --- | --- |
| Real | Roads, hospital locations, BBMP flood points, ward boundaries, 2011 population, shape of the rainfall series, 5 of 21 routed hospitals' bed counts |
| Estimated | Rainfall scaled to reported totals, bed counts for the other 16 hospitals, residents inside the study area |
| Simulated | Occupancy, emergency calls, ambulance positions, flood thresholds, hospital demand, sample reports and advisories |

Every source, with its link, date and licence, is in [data/SOURCES.md](data/SOURCES.md). Map data
(c) OpenStreetMap contributors, ODbL. The repository that supplies the ward boundaries states no
licence.

## Limitations

- Occupancy and ambulance calls are simulated; there is no live feed from any hospital or ambulance
  service.
- Flood thresholds and hospital demand are assumptions chosen to make a storm of a few hours
  visible. In the 2022 replay 47 of 53 study-area flood points close.
- Bellandur only reaches "closing" from rain alone. In the demo its road closes because the
  coordinator verifies the report.
- The forecaster is trained on synthetic data, so its scores say nothing about real hospitals
  ([docs/MODEL.md](docs/MODEL.md)).
- No live traffic. Speeds are city averages.
- Without a key only the sample Kannada reports are translated. Kannada typed in Latin letters is
  then treated as English.
- On 17 machine-generated reports the right road or landmark was among the top 3 suggestions 13
  times with Gemini and 10 times without ([docs/VERIFICATION.md](docs/VERIFICATION.md)). A person
  must still pick and verify the road.
- Gemini was run against the real service for reading and translating reports, not for rewording
  recommendation notes. OpenAI is unverified: there was no key.
- The emergency room view uses published figures for a kind of hospital, from other places in
  India, with no staffing model. For government hospitals under 300 beds those figures overfill the
  room even on a dry day, so no numbers are shown.
- With the browser running on the same laptop, 99% of ticks take under 9.7 ms, but about 1 in 700
  takes up to 20 ms ([docs/SIMULATION.md](docs/SIMULATION.md)). Without a GPU the map is much
  slower.
- With a Driver tab open, tick compute p99 was 16.03 ms, over the 15 ms target.
- Running fully offline has not been proven with a blocked network; only the cached-road basemap is
  tested. There is no `make preflight` command or runbook.
- Drafts are never sent. Signal holds and real delivery need an operational partner.

## Tests

```sh
npm run test
npm run lint
npm --prefix frontend run e2e    # end to end; first: npx --prefix frontend playwright install chromium
```

CI runs the backend and frontend checks, the end-to-end test and a secret scan.

## More

- [docs/PROJECT.md](docs/PROJECT.md): the specification
- [docs/SIMULATION.md](docs/SIMULATION.md): how the simulation works, evaluation and performance
- [docs/MODEL.md](docs/MODEL.md): the forecaster
- [docs/VERIFICATION.md](docs/VERIFICATION.md): what was measured and how
- [PROGRESS.md](PROGRESS.md): build log and decisions
