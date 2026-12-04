# CityCare Twin BLR

**A live digital twin of Bengaluru's emergency healthcare network during floods**

Track: Sustainability and Social Impact · Author: Asmita Banerjee · Final version (1 Dec 2026)

---

## 1. One-line summary

CityCare Twin BLR replays a real Bengaluru flood on a real map of the city, and also runs on today's live weather. Ambulances drive along actual roads, hospitals fill up in real time, flooded roads close, and AI agents predict which hospitals will overload and which wards will lose ambulance access, then recommend actions before it happens. Citizens can report flooded roads in Kannada or English, a coordinator verifies them, and approved plans produce ready-to-use pre-alert drafts for hospitals and traffic police.

It builds climate resilience for a city facing more frequent urban floods and protects equitable access to emergency care.

---

## 2. Problem statement

When heavy rain floods Bengaluru, emergency healthcare breaks down because the city's data is disconnected, not because it lacks hospitals.

- **Floods:** BBMP has mapped flood-vulnerable points and low-lying areas, and KSNDMC runs flood alerts, but alert data is used mainly for rescue and evacuation, not to anticipate impact.
- **Roads:** one flooded underpass reroutes traffic and ambulances across whole zones. Bengaluru is already the world's second most congested city (TomTom Traffic Index 2025), with an average rush-hour speed of 13.9 km/h.
- **Hospitals:** there is no live, public, city-wide view of bed and ICU capacity outside the COVID-era BBMP dashboard.
- **Ambulances:** Bengaluru has roughly 45 public ambulances for about 1.1 crore people (IUDX). Across Karnataka, the CAG found the 30-minute response target was met in only 72% of cases.

No system connects these. Nobody can ask: *"If this underpass floods, which hospital overloads next, which wards lose ambulance access, and where should ambulances go instead?"* Decisions stay reactive, and hospitals far from the water can be overwhelmed by rerouted patients without warning.

**Real events this project replays:**
- **4–5 Sept 2022:** IMD recorded 131.6 mm for Bengaluru city; KSNDMC recorded 67.5 mm at Bellandur and 83.5 mm at Varthur. The Outer Ring Road, Bellandur, Sarjapur Road and Silk Board flooded, and Bellandur lake overflowed.
- **18–19 May 2025:** IMD recorded 105.5 mm in 24 hours. Silk Board junction flooded, with a traffic jam of about 10 km.

---

## 3. Existing work and the gap

Bengaluru has strong single-domain systems; none links floods to hospital access.

| System | What it does | What it misses |
| --- | --- | --- |
| Mobility Digital Twin (Bengaluru Traffic Police, ₹1 cr tender, 2025) | Predictive traffic control | No hospitals, beds or ambulances |
| KSNDMC flood alerts + IISc ward-level flood model | Rainfall and flood forecasts | No link to healthcare access |
| BBMP bed dashboard (COVID-19, 2020) | Live beds in 102 hospitals | Pandemic-only; no roads or floods |
| Hospital and ER digital twins (e.g. BathHack, EDSim) | Inside-the-hospital simulation | Not city-scale |
| Flood routing hackathon projects (e.g. The Ark, AquaTwin, ClearRoute) | Flood-aware routing, ICU-based diversion | Not Bengaluru, no real-event replay, no hidden-surge prediction |

**The gap:** research shows floods create hidden risks for hospitals far from flood zones, because rerouted traffic sends them patient surges (TU Delft). No Bengaluru tool models this. CityCare Twin BLR connects the existing pieces into one live simulation.

---

## 4. Proposed solution

CityCare Twin BLR builds a live model of Bengaluru's real road network, real hospitals and real BBMP flood points, then lets AI agents simulate a crisis before it unfolds.

1. **Twin:** real OpenStreetMap roads and hospitals, BBMP flood points, ward boundaries with census population, and bed, ICU and ambulance state, held in one knowledge graph.
2. **Live simulation:** a minute-by-minute engine replays real rainfall. Flood points close, emergency calls arise, ambulances drive real routes and reroute when roads flood, and hospitals fill and empty.
3. **Watch:** a Watcher agent spots meaningful changes (rain rising, an underpass closing, an ICU filling).
4. **Simulate:** a Simulator agent runs what-ifs on the twin. Routing, capacity and forecasts come from code and ML models, never from the LLM.
5. **Plan:** a Planner agent ranks interventions (pre-position ambulances, reroute to hospitals with capacity, alert wards) and writes a dispatcher-style reasoning note.
6. **Decide:** a human coordinator reviews and approves on the live map.
7. **Live weather:** a Live now mode runs the same twin on today's real weather (current, past 24 hours and forecast), so the demo shows how the weather right now affects flood points, roads, wards and hospital load. A labelled what-if rain control shows how the twin responds to a storm.
8. **Citizen reports:** a person reports a flooded road in Kannada or English; the location appears on the map and changes the simulation only after a coordinator presses Verify road.
9. **Drafts:** after approval, the twin drafts a hospital pre-alert and a traffic-police corridor request. Nothing is sent.

**Design principle:** numbers come from code and models; the LLM extracts, explains and ranks. This keeps recommendations auditable and avoids hallucinated figures.

---

## 5. Key features

| Feature | What it does | Technique |
| --- | --- | --- |
| **Live flood simulation** | Ambulances move along real roads, hospitals fill in real time, roads close as rain rises | Time-stepped simulation engine + WebSocket streaming |
| **Real-event replay** | Replays the 5 Sept 2022 (or 19 May 2025) flood using real hourly rainfall | Open-Meteo historical rainfall, calibrated to IMD/KSNDMC totals |
| **Hidden-surge detector** | Flags hospitals that are dry but will overload from rerouted patients | Graph rerouting + XGBoost load forecaster |
| **Rainfall slider and access map** | Shows wards losing ambulance access as rainfall rises | Scenario simulation on the road graph |
| **Access-road redundancy score** | Rates how many independent routes reach each hospital; flags fragile ones | Network analysis (edge-disjoint paths, betweenness) |
| **Ambulance pre-positioning** | Recommends where to station ambulances before a flood peaks | Coverage optimisation |
| **Explainable planner** | Ranks interventions with a reasoning note; answers questions using BBMP/KSNDMC advisories | LangGraph agents + RAG |
| **Impact panel** | Wards and estimated residents losing access, ambulance minutes saved, hospitals kept below capacity | Computed from the simulation |
| **Live weather mode** | A Live now mode runs the twin on today's real weather (current, past 24 h, forecast) and shows how it affects flood points, roads, wards, hospital load and impact; a labelled what-if rain control shows how the twin responds to a storm | Open-Meteo forecast API + the same simulation engine |
| **Kannada and English citizen reports** | A person reports a flooded road in Kannada or English; the app extracts the location, shows it on the map, and a coordinator verifies the road before the simulation changes | LLM extraction + code-based geocoding on OSM roads |
| **Hospital pre-alert and corridor drafts** | After a plan is approved, drafts a hospital pre-alert (destination, simulated ETA, requested capability, last capacity update) and a traffic-police corridor request (route, ETA). Drafts only, nothing is sent | Deterministic templates from twin state |
| ER zoom (stretch goal) | Click a hospital to see an agent-based ER simulation | LLM agents |

---

## 6. What the live demo looks like

A full-screen real map of Bengaluru (South-East zone: Koramangala, HSR Layout, Bellandur, Silk Board) in a dark control-room style.

- **Ambulances** drive along actual roads with their route drawn and a short trail. When a road floods mid-trip, they visibly turn and reroute.
- **Hospitals** sit at their real locations, with an occupancy ring that rises live and shifts green → amber → red, pulsing above 90%.
- **Floods:** flood points pulse as they close, flooded roads turn water-blue, and wards losing ambulance access shade red.
- **Panels:** a hospitals list with live occupancy bars (left); the event feed, recommendation with Approve button, and impact panel (right); the simulation clock, play/pause, speed and rainfall timeline (bottom).
- **Modes:** Replay (a real past flood) and Live now (today's real weather for the study area). A Weather panel shows current conditions, past and forecast rain, and the status of each flood point. A what-if rain control adds labelled, simulated rain on top of live weather.
- **Report box:** type or choose a sample Kannada or English flood report, see the extracted location and candidate road on the map, and verify or reject it.
- **Drafts panel:** after Approve, tabs for the hospital pre-alert and the traffic-police corridor request, with Copy and Download only.
- **Data labels:** every panel shows whether its data is Real, Estimated or Simulated, with a link to the data sources.

**Demo script (about 2 minutes):**
0. Live now: show today's real weather for the area and its honest effect (if it is dry, nothing floods). Add the what-if storm to show roads closing and ambulances rerouting, then reset to live and switch to Replay.
1. Calm city: hospitals, flood points and ambulances in a normal state. Caption: "Replaying 5 Sept 2022, 131.6 mm (IMD)".
2. Rain builds from the real rainfall record.
3. Silk Board and Bellandur flood points close; wards turn red as they lose ambulance access.
4. Ambulances visibly reroute; hospitals fill in real time.
5. Hidden-surge alert: a hospital outside the flood zone is predicted to overload.
6. The planner recommends pre-positioning ambulances and rerouting patients, with its reasoning.
7. A Kannada citizen report arrives for a road near a flooding point; the coordinator verifies it, the road closes and ambulances reroute.
8. The coordinator approves the plan; hospital pre-alert and traffic-police corridor drafts appear, ambulances reposition, occupancy stabilises, and the impact panel updates.

---

## 7. System architecture

```
┌────────────────────────────────────────────────────────────────┐
│ Real data ingestion (fetch scripts, cached offline)            │
│ OSM roads + hospitals · BBMP flood points · wards + population │
│ Open-Meteo rainfall (replay) + live weather · traffic speeds   │
│ Citizen reports (Kannada / English, via the normalizer)        │
└───────────────────────────────┬────────────────────────────────┘
                                ▼
┌────────────────────────────────────────────────────────────────┐
│ Normalizer (LLM, structured JSON output)                       │
└───────────────────────────────┬────────────────────────────────┘
                                ▼
┌─ Structured state: the twin ───────────────────────────────────┐
│  Knowledge graph       Twin state            Advisory search   │
│  (NetworkX,            (SQLite, Postgres-    (embeddings +     │
│   Neo4j-ready)          ready): beds, ICU,    vector search,   │
│  roads, hospitals,      ambulances, events    RAG)             │
│  wards, flood points                                           │
└───────────────┬───────────────────────────────▲────────────────┘
                ▼                               │
┌─ Live simulation engine (10 ticks/s, diffs only) ──────────────┐
│ Rainfall timeline → flood closures → emergency calls →         │
│ dispatch → ambulances move on cached routes → reroute →        │
│ admissions/discharges                                          │
│ Uses: flood simulation · ML load forecaster ·                  │
│       ambulance optimiser · access-redundancy scores           │
└───────────────┬────────────────────────────────────────────────┘
                ▼                       (async, off the tick loop)
┌─ Agent layer (LangGraph) ──────────────────────────────────────┐
│ Watcher ─▶ Simulator ─▶ Planner ─▶ recommendation + reasoning  │
└───────────────┬────────────────────────────────────────────────┘
                ▼
┌─ Backend API (FastAPI) ────────────────────────────────────────┐
│ REST: state, scenarios, approve, health, weather, reports,     │
│       drafts                                                   │
│ WebSocket: snapshot · tick (diffs) · event · recommendation ·  │
│            weather · report · drafts                           │
└───────────────┬────────────────────────────────────────────────┘
                ▼
┌─ Frontend (React + Vite) ──────────────────────────────────────┐
│ MapLibre GL real map + deck.gl layers (60 fps interpolation)   │
│ Hospitals list · event feed · recommendation · impact panel    │
│ Weather panel · report box · pre-alert and corridor drafts     │
│ Simulation controls · offline fallback basemap                 │
└────────────────────────────────────────────────────────────────┘
```

Data flows top to bottom. The simulation engine and agents read and write the twin; the ML models produce every number the planner uses; the LLM runs asynchronously so it never slows the live map.

---

## 8. Data sources

The map, roads, hospitals, flood points, wards, population, rainfall and traffic speeds are real; live occupancy and individual emergency calls are simulated. Every value is labelled Real, Estimated or Simulated, and all sources are listed in `data/SOURCES.md`.

| Data | Source | Status |
| --- | --- | --- |
| Road network | OpenStreetMap via OSMnx | Real |
| Hospital locations | OpenStreetMap + National Hospital Directory with Geo Code (data.gov.in / AIKosh) + OpenCity Bengaluru Hospitals | Real |
| Hospital bed counts | Public sources where available (hospital sites, National Health Profile); otherwise estimated by hospital type; confirmed manually | Real / Estimated |
| BBMP flood-vulnerable points, low-lying areas | OpenCity (public-domain KML from BBMP) | Real |
| Ward boundaries | OpenCity BBMP ward maps (2022 and 2014 delimitations) | Real |
| Ward population and density | OpenCity BBMP ward-wise data (2011 census) | Real (2011), shown as estimates |
| Rainfall for the replay | Open-Meteo Historical Weather API (hourly, free, no key), calibrated to IMD/KSNDMC totals | Real |
| Live weather (Live now mode) | Open-Meteo Forecast API (current, past 24 h, next 48 h, free, no key); fallback provider only if it cannot be reached | Real |
| Citizen reports | Sample Kannada and English reports written for the demo | Simulated |
| Traffic speeds | TomTom Traffic Index 2025 (13.9 km/h rush hour) and Bengaluru Traffic Police ASTraM (18.2 km/h peak) | Real (city averages) |
| Ambulance fleet and response target | IUDX Ambulance Data Stories (45 public ambulances); GVK-EMRI (~14.5 min urban response) | Real |
| Ambulance positions and emergency calls | Scaled by ward population and rainfall intensity | Simulated |
| Live bed and ICU occupancy | No public live API | Simulated |

### 8.1 Dataset catalogue

Study area: South-East Bengaluru, bounding box roughly **north 12.96, south 12.89, west 77.59, east 77.71** (covers Koramangala, HSR Layout, Bellandur and Silk Board). Raw downloads go in `data/raw/`, processed files in `data/cache/`, and each dataset has a fetch script in `scripts/fetch/`.

| ID | Dataset | Source and access | Format | Fields used | Output file | Status · Licence |
| --- | --- | --- | --- | --- | --- | --- |
| D1 | **Road network (drivable)** | OpenStreetMap via OSMnx `graph_from_bbox(..., network_type="drive")` | GraphML | Node x/y; edge length, `highway`, `maxspeed`, `oneway`, geometry | `data/cache/se_blr_drive.graphml` | Real · ODbL (credit "© OpenStreetMap contributors") |
| D2 | **Hospitals (OSM)** | OSMnx `features_from_bbox` with tags `amenity=hospital`, `healthcare=hospital` | GeoJSON | Name, lat/lon, `emergency`, `beds` (when tagged), `operator` | `data/cache/hospitals_osm.geojson` | Real · ODbL |
| D3 | **National Hospital Directory with Geo Code (NIN health facilities)** | data.gov.in resource (API key, free) or AIKosh download: https://data.gov.in/resource/nin-health-faclities-geo-code-and-additional-parameters-updated-till-last-month | CSV / JSON | Hospital name, category, ownership, lat/long, address, pincode, specialities | `data/raw/nin_hospitals_karnataka.csv` | Real · Government Open Data Licence – India |
| D4 | **OpenCity Bengaluru Hospitals (BBMP)** | https://data.opencity.in/dataset/groups/bengaluru-hospitals | CSV | Hospital name, type, ward/zone, address (as available) | `data/raw/opencity_hospitals.csv` | Real · as stated on OpenCity |
| D5 | **Hospital master with beds** (built from D2–D4, confirmed by me) | Merged by name + distance; bed counts from public sources (hospital websites, National Health Profile medical college tables) or estimated by hospital type | CSV (editable) | `hospital_id, name, lat, lon, total_beds, icu_beds, has_emergency, bed_source, status` | `data/raw/hospitals_beds.csv` | Real / Estimated |
| D6 | **BBMP flood-vulnerable points and low-lying areas** | OpenCity: https://data.opencity.in/dataset/flooding-locations-in-bengaluru-urban (three layers: vulnerable locations, flood-prone locations, low-lying areas) | KML | Location name, point/polygon geometry | `data/cache/flood_points.geojson`, `data/cache/low_lying.geojson` | Real · Public domain |
| D7 | **BBMP SWD vulnerable points with coordinates (fallback)** | BBMP stormwater-drain vulnerable list 2020–21 (PDF via Citizen Matters): https://citizenmatters.in/wp-content/uploads/2020/06/SWD-Vul-lat-long-details-18.5.2020-1.pdf | PDF → CSV | Location, ward, lat/long, buffer radius (m), remarks | `data/raw/swd_vulnerable_2020.csv` | Real · public document |
| D8 | **Ward boundaries (198 wards, 2011-census based)** | OpenCity BBMP ward details (2014 delimitation): https://data.opencity.in/dataset/bengaluru-bbmp-ward-details · fallback GeoJSON: https://github.com/suvajit/opendata/tree/master/BBMP/data | KML / GeoJSON | Ward number, ward name, polygon | `data/cache/wards_198.geojson` | Real |
| D9 | **Ward boundaries (243 wards, 2022)** | OpenCity BBMP ward map 2022: https://data.opencity.in/dataset/bbmp-ward-information | KML | Ward number, ward name, polygon | `data/cache/wards_243.geojson` | Real · display only |
| D10 | **Ward population and density (2011 census)** | OpenCity BBMP ward-wise public goods data: https://data.opencity.in/dataset/bbmp-ward-wise-public-goods-data | CSV | `Ward_No, Ward Name, Population (2011), Area (sq km), Households, Population density` | `data/cache/ward_population.csv` | Real (2011) · shown as estimates. **Join to D8 (198 wards), not D9** |
| D11 | **Hourly rainfall for the real events** | Open-Meteo Historical Weather API (no key): `https://archive-api.open-meteo.com/v1/archive?latitude=..&longitude=..&start_date=..&end_date=..&hourly=precipitation&timezone=Asia/Kolkata` at Bellandur (12.93, 77.67), Silk Board (12.917, 77.623) and Varthur (12.94, 77.74). Events: 2022-09-04 → 2022-09-05 and 2025-05-18 → 2025-05-19 | JSON | Hourly `precipitation` (mm) | `data/cache/rain_2022_09.json`, `data/cache/rain_2025_05.json` | Real (reanalysis, ~10 km) · CC BY 4.0 |
| D12 | **Rainfall calibration totals** | IMD and KSNDMC figures from news reports: Sept 2022 — city 131.6 mm, Bellandur 67.5 mm, Varthur 83.5 mm; May 2025 — city 105.5 mm in 24 h | YAML | Event, station, total mm, source URL | `config/rain_calibration.yaml` | Real |
| D13 | **Traffic-speed calibration** | TomTom Traffic Index 2025 (13.9 km/h rush hour, 13.2 km/h evening); Bengaluru Traffic Police ASTraM (18.2 km/h peak) | YAML | City average speeds by period | `config/traffic_calibration.yaml` | Real (city averages) |
| D14 | **Ambulance fleet and response benchmarks** | IUDX Ambulance Data Stories (45 public ambulances, ~1.1 crore people); GVK-EMRI (~52 "108" ambulances, ~14.5 min urban response); CAG (30-min target met in 72% of cases) | YAML | Fleet size, population, response benchmarks | `config/ambulance_calibration.yaml` | Real |
| D15 | **Advisory corpus for RAG** | KSNDMC Urban Flood Monitoring PDF, BBMP/BTP flood and traffic advisories (as reported in news), labelled samples | PDF / text | Advisory text, date, source | `data/advisories/` | Real (labelled samples) |
| D16 | **Simulated data** | Generated with a fixed seed: emergency calls (scaled by D10 population and D11 rainfall), live bed/ICU occupancy (starting from a stated typical occupancy), ambulance positions, forecaster training data | Parquet / SQLite | Calls, occupancy, positions, training rows | `data/sim/` | Simulated |
| D17 | **Live weather** | Open-Meteo Forecast API (no key): `https://api.open-meteo.com/v1/forecast?latitude=..&longitude=..&current=temperature_2m,precipitation,rain,relative_humidity_2m,wind_speed_10m,weather_code&hourly=precipitation&past_days=1&forecast_days=2&timezone=Asia/Kolkata` at 4 to 5 points in the study area (Silk Board, Koramangala, HSR Layout, Bellandur, centre). Refreshed every 10 minutes | JSON | Current conditions; hourly precipitation, past and forecast | `data/cache/weather_live.json` (last good response, used offline and flagged stale) | Real · CC BY 4.0 |
| D18 | **Sample citizen reports** | Written for the demo: 4 to 6 reports in Kannada and English that name real roads, junctions and landmarks in the study area | JSON | Text, language, expected extracted place, expected road segment | `data/sim/citizen_reports.json` | Simulated |

**How the datasets connect:** (D17 live weather drives the same flood thresholds as D11 in Live now mode; D18 feeds the report box.) D1 is the backbone graph. Hospitals (D5) and flood points (D6/D7) snap to their nearest road node. Wards (D8) and population (D10) give each road node a demand weight. Rainfall (D11, calibrated by D12) drives which flood points close and when. D13 and D14 calibrate travel speeds and fleet size. D16 fills the gaps where no public data exists.

**Data the user must supply or confirm:** a data.gov.in API key if D3 needs one; confirmation of `hospitals_beds.csv` (D5) before seeding; manual downloads for any source that blocks scripts (Claude Code gives the exact URL and filename).

---

## 9. Tech stack

| Layer | Tools |
| --- | --- |
| Data ingestion | Python, OSMnx, GeoPandas, KML/GeoJSON loaders, Open-Meteo API |
| Knowledge graph | NetworkX (Neo4j-ready interface) |
| Twin state | SQLite (Postgres-ready) |
| Simulation engine | Python, cached shortest paths (NetworkX/igraph/scipy), deterministic seeds |
| ML models | XGBoost (hospital-load forecaster), coverage optimiser (greedy / OR-Tools) |
| GenAI | LLM normalizer with JSON-schema output (Pydantic), used for events and for Kannada and English citizen reports; sentence-transformers + FAISS (RAG); LangGraph agents |
| LLM providers | Gemini or OpenAI (configurable), plus a mock provider so everything runs without a key |
| Weather | Open-Meteo forecast API behind a provider interface (`WEATHER_PROVIDER`: open-meteo, fallback, mock) |
| Backend | FastAPI, WebSocket, Pydantic, python-dotenv |
| Frontend | React, Vite, TypeScript, MapLibre GL (free OSM-based style), deck.gl, React Flow |
| Contract | OpenAPI → generated TypeScript types (openapi-typescript) |
| Testing and CI | pytest, ruff, ESLint, Playwright end-to-end test, GitHub Actions, gitleaks/detect-secrets |

---

## 10. UI design principles

The dashboard should look like a real emergency operations control room, not an AI template.

- **Not allowed:** emoji, gradients, glow or blur, purple "AI" colour schemes, sparkle or robot icons, filler copy.
- **Colours:** solid and flat, from one theme file. Background `#0F1419`, panels `#161C23`, borders `#2A323C`, text `#E6E8EB` / `#8B949E`. Status colours only where they mean something: normal `#2EA043`, warning `#D29922`, critical `#DA3633`, water/info `#1F6FEB`.
- **Typography:** Inter or IBM Plex Sans; IBM Plex Mono or JetBrains Mono with tabular figures for numbers, times and IDs.
- **Icons:** one line-icon set (Lucide or Tabler), used sparingly.
- **Layout:** map-first, with thin, dense panels, a 4px radius, 1px borders and an 8px spacing grid.
- **Copy:** plain and specific, in sentence case: "Silk Board underpass closed", "ICU 92% full", "Approve plan".
- **Motion:** only meaningful motion (ambulances moving, occupancy filling, flood points pulsing).

---

## 11. Backend–frontend integration

- `make dev` starts the FastAPI backend (`:8000`) and the Vite frontend (`:5173`) together.
- The Vite dev server proxies `/api` and `/ws` to the backend; CORS is configured as well.
- Schemas are defined once in Pydantic, and TypeScript types are generated from OpenAPI.
- WebSocket messages use a versioned envelope `{type, seq, simTime, payload}` with types `snapshot`, `tick` (diffs), `event`, `recommendation`, `weather`, `report`, `drafts` and `ack`.
- The frontend shows connection status, reconnects automatically and re-syncs from a fresh snapshot.
- `GET /api/health` is checked on load, with a clear error state if the backend is down.
- A Playwright end-to-end test runs the full flood scenario and checks that ambulances move, occupancy rises, a flood point closes and a recommendation appears. It also checks that a sample Kannada report changes nothing until Verify road is pressed, that verifying closes the road, and that the pre-alert and corridor drafts appear after Approve.

---

## 12. Performance targets

| Target | Value | Measured (2026-12-04, see VERIFICATION.md) |
| --- | --- | --- |
| Full demo length | ~90 seconds at the default 30x speed (options: 1x, 10x, 30x, 60x) | 90 s |
| Simulation tick rate | 10 ticks per second, sending diffs only | mean gap 100.0 ms |
| Compute per tick | Under 15 ms | p99 9.65 ms; **16.03 ms with a Driver tab open (missed)** |
| WebSocket message size | Under 20 KB | largest 5.6 KB on the wire |
| Frontend frame rate | 60 fps, with ambulance positions interpolated between ticks | 142 to 143 fps on an RTX 3050; Driver view 143.9; much slower without a GPU |
| Startup time | Under 5 seconds (cached graph and data) | 3.4 s on mains power |

Routes are precomputed and cached; only affected routes are recomputed when a road floods. LLM calls run asynchronously and never block the simulation. Basemap tiles need internet, so an offline fallback basemap is drawn from cached road data.

---

## 13. API keys and security

| Key | Needed? | Purpose |
| --- | --- | --- |
| LLM key (Gemini or OpenAI) | Optional | Planner explanations, event extraction, advisory search. The mock provider works without it |
| data.gov.in API key | Optional | National Hospital Directory cross-check |
| Weather API key (`WEATHER_API_KEY`) | Only if Open-Meteo cannot be reached | Fallback weather provider (for example OpenWeatherMap or WeatherAPI.com). Claude Code asks for it and stops that step until it is given |
| GitHub login (`gh auth login`) | Yes | Creating the repo and merging features |

No key is needed for OpenStreetMap, Open-Meteo, OpenCity or the map style.

**Rules:** keys live only in `.env` (git-ignored), never in code, logs, commits or pull requests. `.env.example` lists every variable without values. A secret scanner runs before every commit and in CI. The frontend never receives a secret; all AI and data calls go through the backend.

---

## 14. Impact

- Moves flood response from rescue-only to predictive, for healthcare.
- Surfaces hidden hospital surges that no current Bengaluru system shows.
- Shortens ambulance trips by routing around closures toward hospitals with real capacity.
- Turns live weather into a live view of flood risk for emergency care, not only a replay.
- Gives residents a way to report flooded roads in their own language, with a human check before anything changes.
- Prepares hospital pre-alerts and corridor requests so a dispatcher's approval turns into action quickly.
- Makes the human cost visible: wards and residents losing access, ambulance minutes saved.
- Every recommendation is explainable and auditable.
- The same twin extends to outbreaks, accidents and large events, and to other Indian cities with OpenStreetMap data.

---

## 15. Limitations and how they're handled

| Limitation | How it's handled |
| --- | --- |
| No live bed data (no public city-wide API) | Realistic simulated occupancy; adapter ready for hospital feeds |
| Simplified flood model (roads close at known BBMP flood points; no hydrology) | Interface to plug in KSNDMC / IISc ward-level forecasts |
| No live traffic (OSM has roads, not congestion) | Speeds calibrated to TomTom and Bengaluru Traffic Police averages, plus flood slowdown |
| LLM reliability (hallucination risk) | LLM never produces numbers; all figures come from code and models |
| LLM latency and cost | LLM runs asynchronously, only on flagged events |
| Population data is from 2011 | Shown as estimates and labelled as such |
| No ground truth for the forecaster (synthetic training data) | Presented as a working method, not real-world accuracy |
| Real weather may be dry on demo day, so nothing floods live | Live mode reports honestly; a labelled what-if rain control and the real-flood replay show the response |
| Citizen reports can be wrong or malicious | A report never changes the simulation until a coordinator verifies the road; rainfall and hotspot proximity are shown as context only |
| Pre-alerts and corridor requests cannot be delivered or enforced | Drafts only; signal holds and delivery need an operational partner (Bengaluru already has ASTraM and e-Path work on emergency-vehicle priority) |
| Adoption needs data sharing with BBMP, KSNDMC, 108 operators and hospitals | Positioned as a decision-support layer on top of existing systems |

---

## 16. Future scope

- Live feeds from KSNDMC rain gauges, the IISc flood model and hospital information systems.
- Live traffic speeds, for example from the Mobility Digital Twin.
- Real 108 ambulance GPS for dispatch-grade recommendations.
- Coverage of all Bengaluru wards, then other flood-prone Indian cities.
- Outbreak scenarios such as dengue surges alongside floods.
- Telegram, WhatsApp or SMS intake for citizen reports.
- Delivery of pre-alerts and corridor requests through an operational partner (hospital systems, Bengaluru Traffic Police ASTraM and e-Path), including signal holds.
- Rain-radar overlay on the map.

---

## 17. Build plan

Built with Claude Code, one GitHub branch per feature: implement → test → push → pull request → squash-merge into `main`. Progress is tracked in `PROGRESS.md` (repo root; also the handoff file for resuming with another agent).

| # | Branch | Feature |
| --- | --- | --- |
| 0 | `chore/scaffold` | Repo layout, tooling, CI, `.gitignore`, `.env.example`, `make dev` |
| 1 | `feat/data-ingestion` | Fetch and cache all real data sources; `data/SOURCES.md` |
| 2 | `feat/twin-state` | SQLite twin state, seeded from confirmed hospital and bed data |
| 3 | `feat/knowledge-graph` | Roads ↔ hospitals ↔ wards ↔ flood points graph |
| 4 | `feat/flood-simulation` | Rainfall → flood closures → travel times |
| 5 | `feat/access-redundancy` | Hospital access-route fragility scores |
| 6 | `feat/load-forecaster` | XGBoost hospital-load model |
| 7 | `feat/hidden-surge-detector` | Flags overloading hospitals outside flood zones |
| 8 | `feat/ambulance-optimizer` | Ambulance pre-positioning |
| 9 | `feat/live-simulation-engine` | Time-stepped live simulation |
| 10 | `feat/llm-normalizer` | LLM provider interface + structured event extraction |
| 11 | `feat/advisory-rag` | Advisory search (RAG) |
| 12 | `feat/agents` | LangGraph Watcher, Simulator, Planner |
| 13 | `feat/api` | FastAPI REST + WebSocket |
| 14 | `feat/dashboard` | Live map dashboard |
| 15 | `feat/citizen-reports` | Kannada and English citizen reports with coordinator Verify road action |
| 16 | `feat/prealert-drafts` | Hospital pre-alert and traffic-police corridor drafts (drafts only) |
| 17 | `feat/live-weather` | Live weather mode with what-if rain control |
| 18 | `feat/integration-e2e` | End-to-end connection + Playwright test |
| 19 | `feat/demo-scenario` | Real-event flood replay (~90 s) + `make demo` |
| 20 | `perf/demo-polish` | Performance targets + final visual review |
| 21 | `feat/er-zoom` | Stretch: hospital ER view |
| 22 | `docs/final` | Final README, screenshots, sources |

**Estimated time:** about 8–10 hours of Claude Code work, plus 2–3 hours of testing and demo practice.

---

## 18. Sources

- Open-Meteo Forecast API — https://open-meteo.com/en/docs
- MIT RiskMap India (chatbot-based flood reporting in Chennai) — https://riskmap.mit.edu/india
- Actionable intelligence for sustainable traffic management, Bengaluru (Arcadis) — https://www.arcadis.cn/en/projects/asia/india/actionable-intelligence-for-sustainable-traffic-management
- Citizen Matters: Bengaluru's flood alert system, good for rescue, not prevention — https://citizenmatters.in/bengalurus-flood-alert-system-good-for-rescue-not-prevention/
- KSNDMC Urban Flood Monitoring — https://ksndmc.org/Content/Documents/General/Urban%20Flood%20Monitoring.pdf
- IISc ward-level flood model (Deccan Herald) — https://www.deccanherald.com/india/karnataka/bengaluru/iisc-flood-model-heads-to-b-luru-s-rescue-3031418
- AI-powered Mobility Digital Twin for Bengaluru — https://www.convergence-now.com/?p=14092
- BBMP real-time bed dashboard, 2020 (The News Minute) — https://www.thenewsminute.com/article/bengaluru-hospital-bed-availability-can-now-be-tracked-through-bbmp-dashboard-128587
- Bengaluru Ambulance Data Stories (IUDX) — https://ambulancestories.iudx.org.in/bengaluru/
- Plenty ambulances in city, but not enough for needy (Citizen Matters) — https://citizenmatters.in/plenty-ambulances-in-city-but-not-enough-for-needy/
- CAG audit of 108 services in Karnataka — https://cag.gov.in/webroot/uploads/download_audit_report/2020/5.Chapter%20II-05fd1cdd9ce5711.66448512.pdf
- Hidden risks in healthcare from flood-induced transport disruption (TU Delft) — https://research.tudelft.nl/en/publications/unveiling-hidden-risks-in-healthcare-from-flood-induced-transport/
- Sept 2022 flood rainfall (The News Minute) — https://www.thenewsminute.com/article/videos-bengaluru-citizens-push-buses-taxis-out-inundated-roads-167564
- May 2025 flood (Siasat / Deccan Herald) — https://www.siasat.com/heavy-downpour-sinks-bengaluru-oppn-tears-into-govt-on-city-infra-3222850/amp/
- TomTom Traffic Index: Bengaluru — https://www.tomtom.com/traffic-index/city/bengaluru
- Bengaluru Traffic Police counter TomTom numbers (Deccan Herald) — https://www.deccanherald.com/india/karnataka/bengaluru/slow-traffic-bengaluru-cops-counter-tomtom-traffic-index-survey-numbers-3902490
- Open-Meteo Historical Weather API — https://open-meteo.com/en/docs/historical-weather-api
- OpenCity: flooding locations in Bengaluru — https://data.opencity.in/dataset/flooding-locations-in-bengaluru-urban
- OpenCity: BBMP ward information — https://data.opencity.in/dataset/bbmp-ward-information
- OpenCity: BBMP ward details (2011 census) — https://data.opencity.in/dataset/bengaluru-bbmp-ward-details
- OpenCity: BBMP ward-wise public goods data — https://data.opencity.in/dataset/bbmp-ward-wise-public-goods-data
- OpenCity: Bengaluru hospitals — https://data.opencity.in/dataset/groups/bengaluru-hospitals
- NIN Health Facilities with Geo Code (data.gov.in) — https://data.gov.in/resource/nin-health-faclities-geo-code-and-additional-parameters-updated-till-last-month
- ChatGPT disaster triage accuracy study (JMIR) — https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11474136/
- The Ark (Devpost) — https://devpost.com/software/ark-otpv8n
- AquaTwin (AWS Builder Center) — https://builder.aws.com/content/3KYm7WUT8SsN2YAOQnDtISvvSiY/aquatwin-an-autonomous-flood-emergency-digital-twin-on-aws-serverless
- ClearRoute (Devpost) — https://devpost.com/software/clearroute-laq0f9
- BathHack hospital agent simulation (GitHub) — https://github.com/DylanTombs/BathHack
