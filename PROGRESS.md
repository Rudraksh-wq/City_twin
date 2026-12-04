# Progress

Last updated: 2026-12-04 by Claude Code (Sonnet 5.5)

## Status
- Current feature: 31 docs/verification-release (pushed, not merged; stopped at the user's request)
- Branch state: features up to 30 are on main; 31 is an open pull request
- Last completed step: verification table and README updates; fresh clone passed make setup
- **Next step: merge the feature 31 PR once CI is green, run make demo from a fresh clone, tag v1.0.0 and publish the release**

## Feature checklist
- [x] 0 chore/scaffold (PR #1)
- [x] 1 feat/data-ingestion (PR #2)
- [x] 2 feat/twin-state (PR #3)
- [x] 3 feat/knowledge-graph (PR #4)
- [x] 4 feat/flood-simulation (PR #5)
- [x] 5 feat/access-redundancy (PR #6)
- [x] 6 feat/load-forecaster (PR #7)
- [x] 7 feat/hidden-surge-detector (PR #8)
- [x] 8 feat/ambulance-optimizer (PR #9)
- [x] 9 feat/live-simulation-engine (PR #10)
- [x] 10 feat/llm-normalizer (PR #11)
- [x] 11 feat/advisory-rag (PR #12)
- [x] 12 feat/agents (PR #13)
- [x] 13 feat/api (PR #14)
- [x] 14 feat/dashboard (PR #15)
- [x] 15 feat/citizen-reports (PR #16)
- [x] 16 feat/prealert-drafts (PR #17)
- [x] 17 feat/live-weather (PR #18)
- [x] 18 feat/integration-e2e (PR #19)
- [x] 19 feat/demo-scenario (PR #20)
- [x] 20 perf/demo-polish (PR #21)
- [x] 21 feat/er-zoom (PR #22)
- [x] 22 docs/final (PR #23)
- [x] 23 fix/snapshot-size (PR #24)
- [x] 24 perf/tick-latency (PR #25)
- [ ] 25 perf/gpu-rendering (SKIPPED at the user's request, 2026-12-04)
- [x] 26 feat/gemini-kannada (PR #26)
- [ ] 27 test/live-llm-providers (SKIPPED at the user's request, 2026-12-04)
- [ ] 28 test/real-offline (DEFERRED at the user's request, 2026-12-04: "skip the real offline test for now")
- [ ] 29 chore/preflight-runbook (SKIPPED at the user's request, 2026-12-04)
- [x] 30 feat/driver-navigation (PR #27)
- [ ] 31 docs/verification-release

## Waiting on me
- Nothing. The Gemini key question of 2026-12-04 is answered: GEMINI_API_KEY is set in .env (name and non-empty checked only).

## Hardware (recorded 2026-12-04)
- GPU: NVIDIA GeForce RTX 3050 6GB Laptop GPU, driver 617.14, 6144 MiB (nvidia-smi). Also Intel UHD Graphics (driver 32.0.101.7026).
- On mains power at the time of the check. Used only for browser rendering in phase 2.

## Open problems for phase 2 (as given on 2026-12-04, to be re-measured)
- A first snapshot about 52 KB (before feature 20 it was 53 KB; feature 20 reduced it to 24 KB of JSON, 5 KB compressed). B ticks up to about 45 ms with the browser. C fps and no software-rendering fallback. D Kannada translation only for samples. E Gemini never run live. F offline only forced.

## Decisions and notes
- 2026-12-04: user asked to skip features 27 and 29. No smoke_llm.py or live tests, no make preflight or docs/DEMO_RUNBOOK.md. The planner note has never run against real Gemini; README says so. Feature 31's fresh-clone check uses make setup and make demo.
- 2026-12-04: user said "skip the real offline test for now". Feature 28 is deferred: no blocked-network Playwright tests, no external-request audit, no docs/OFFLINE_TEST.md yet. Problem F stays open (offline only forced by a flag); README and docs/VERIFICATION.md must say so.
- 2026-12-04: user said "skip feature 25". Not done: software-rendering warning, Low-power mode, renderer name in the overlay. Problem C is only partly closed: 142 fps measured on the RTX 3050 (feature 24 benchmark), nothing added for machines without GPU acceleration. State this in README and docs/VERIFICATION.md (feature 31); the runbook (29) must not mention a Low-power mode.
- Feature 22: checked from a fresh clone on 2026-12-04: setup, make dev and make demo all work with no key, and the demo ends with the same figures. Fixed two dashboard tab-switching bugs found while taking screenshots.
- Not verified: real OpenAI and Gemini calls (no key was needed or given); offline basemap fallback only by forcing it; make demo's automatic browser launch (redirected during checks).
- Feature 21: the ER view is agent-based code, no language model (PROJECT.md says "LLM agents"; numbers must come from code). Figures are published ones (D20 AIIMS/NITI Aayog by hospital category, D21 Dehradun study); no staffing is modelled; government hospitals under 300 beds show no figures because the published medians overfill them on a dry day.
- 2026-12-04: user chose the 5 Sept 2022 replay and allowed the demo script to approve twice.
- Feature 20: timings are 4 to 5 times worse on battery; measure on mains power. Tick mean 2 to 7 ms, rare ticks up to about 31 ms while a plan builds. Full snapshot exceeds 20 KB as JSON but not once compressed (docs/SIMULATION.md). Drafts moved to a left-hand tab. Demo now reports 5.2 minutes saved (plan delivery moved to 25 ticks).
- Feature 15: reports are placed by code (reports/gazetteer.py) using flood points, OSM road and landmark names including name:kn, hospitals and wards. Offline translation exists only for the samples. OSM name:kn tags contain some errors.
- Feature 9: demand assumptions were changed to make a few-hour storm visible (24 h stay, 75% typical occupancy, 0.7 rain uplift, 6 min gravity, 1.1 calls per 100k per hour). Sept 2022 replay now starts at 15:00 and covers 8 rain hours. Told the user.
- Plan benefit over 20 seeds (docs/SIMULATION.md): approved at first closure saves 4.3 min on average (worse in 3 runs); approved at first hidden surge 0.8 min. Feature 19 must choose the timing and never fake the figure.
- Engine API for features 12 and 13: step(seconds), snapshot(), propose_plan(), apply_plan(), close_road(), set_what_if(), impact().
- Features 0 to 5 were stacked while GitHub login was missing, then merged in order. Normal one-branch workflow from feature 6.
- 2026-12-04: user confirmed data/raw/hospitals_beds.csv unchanged.
- Flood thresholds in config/flood.yaml are our assumptions. With calibrated rain, 47 of 53 study-area points close at the Sept 2022 peak (41 for May 2025); about 16,000 residents (2011) lose 14.5 minute access in 2022.
- Access scores count edge-disjoint routes from beyond 1.5 km. St. John's and Manipal Old Airport Road score 1, which may reflect snapping to a single campus road; check on the map in feature 14.
- Seeding refuses to run until hospital_list_confirmed is true in config/simulation.yaml.
- Zone fleet works out to 6 ambulances (45 public x 14% population share).
- World load takes about 4.7 s against a 5 s startup target; cache it if it grows.
- Repository: https://github.com/Rudraksh-wq/City_twin.git (given by the user; used instead of creating Asmita-Banerjee/citycare-twin-blr).
- data/raw/hospitals_beds.csv is generated once from config/hospital_beds.yaml and never overwritten; edit the CSV.
- Rain calibration scales each series so its largest 24 h sum equals the reported total; Silk Board uses the city total.
- Python pinned to 3.12 via uv (.python-version); system Python is 3.15, likely lacking wheels for later ML packages.
- Vite reads the root .env (envDir ".."). Empty VITE_API_URL means same origin, so the dev proxy is used.
- data.py in the repo root is the user's original download script. It is left untracked (listed in .git/info/exclude on this machine). /cache/ is the OSMnx HTTP cache and is ignored.
- All data files are under 15 MB each and committed byte for byte (.gitattributes).

## Data inspection (2026-12-04)
- BBMPwards.geojson: ward boundaries (D8), 198 wards, CRS84. OpenCity answered scripts with a 403 bot check, so this is the spec's fallback: https://raw.githubusercontent.com/suvajit/opendata/master/BBMP/data/JSON/BBMPwards.geojson (fetched 2026-12-04, repo licence unspecified, sha256 d09f7a8b4922...). WARD_NO, WARD_NAME and POP_TOTAL match 821a58f6...csv for all 198 wards.
- 6b3c63b0...kml: flood_vulnerable_locations, 200 points (39 in study box).
- 00fb1229...kml: flood_prone_locations, 70 points (14 in box).
- 8e87a2fc...kml: lowlying_locations, 129 points (17 in box). Points, not polygons.
- 290b2963...csv: OpenCity BBMP hospitals (D4), 55 rows, only BBMP health centres and family welfare centres, no bed counts, no coordinates.
- 821a58f6...csv: ward-wise public goods (D10), 198 wards plus a total row, population 2011 = 8,443,675. Numbering matches the flood KML (Bellanduru 150, Koramangala 151, HSR Layout 174). Use this one.
- 92ec504c...csv: second ward population table, same city total, but a different ward numbering (150 is Hosakerehalli). Not a boundary map. Do not join by number.
- 3bfa8af5...csv: ward area and road length.
- hospitals_osm.geojson: 203 features, includes clinics and dental clinics; emergency=yes 35, no 12, untagged 156; beds tagged on 1.
- se_blr_drive.graphml: 16,826 nodes, 41,372 edges, EPSG:4326, maxspeed on 2,220 edges.
- rain_2022_09.json: 48 h, total 27.5 mm (reported: Bellandur 67.5, city 131.6). rain_2025_05.json: 48 h, total 33.3 mm (reported city 105.5). Reanalysis underestimates; calibration scaling must be shown and labelled Estimated.

## Environment
- How to run: `npm install`, `npm run setup`, `npm run dev` (or `make dev`; make installed via winget (ezwinports.make)). `make demo` not built yet.
- Tests: `npm run test`; lint: `npm run lint`; frontend build: `npm --prefix frontend run build`
- Env variables: no .env file yet; LLM_PROVIDER, OPENAI_API_KEY, GEMINI_API_KEY, DATA_GOV_IN_API_KEY, WEATHER_PROVIDER, WEATHER_API_KEY, FRONTEND_ORIGIN, VITE_API_URL, VITE_WS_URL are all unset (defaults apply)
- Data files in use: listed in config/datasets.yaml; rebuild with `uv run python -m citycare.data.build`

## Known issues and TODOs
- Ward GeoJSON licence is unspecified (noted in data/SOURCES.md).
- D12 to D14 figures come from the spec; their linked pages were not re-read.
- Fonts (IBM Plex) are named in theme.css but not bundled yet (feature 14).

## Log (newest first)
- 2026-12-04: stopped at the user's request ("just push it and end"); no v1.0.0 tag or release yet.
- 2026-12-04: merged 30 feat/driver-navigation (PR #27)
- 2026-12-04: merged 26 feat/gemini-kannada (PR #26)
- 2026-12-04: merged 24 perf/tick-latency (PR #25)
- 2026-12-04: merged 23 fix/snapshot-size (PR #24)
- 2026-12-04: merged 22 docs/final (PR #23)
- 2026-12-04: merged 21 feat/er-zoom (PR #22)
- 2026-12-04: merged 20 perf/demo-polish (PR #21)
- 2026-12-04: merged 19 feat/demo-scenario (PR #20)
- 2026-12-04: merged 18 feat/integration-e2e (PR #19)
- 2026-12-04: merged 17 feat/live-weather (PR #18)
- 2026-12-04: merged 16 feat/prealert-drafts (PR #17)
- 2026-12-04: merged 15 feat/citizen-reports (PR #16)
- 2026-12-04: merged 14 feat/dashboard (PR #15)
- 2026-12-04: merged 13 feat/api (PR #14)
- 2026-12-04: merged 12 feat/agents (PR #13)
- 2026-12-04: merged 11 feat/advisory-rag (PR #12)
- 2026-12-04: merged 10 feat/llm-normalizer (PR #11)
- 2026-12-04: merged 9 feat/live-simulation-engine (PR #10)
- 2026-12-04: merged 8 feat/ambulance-optimizer (PR #9)
- 2026-12-04: merged 7 feat/hidden-surge-detector (PR #8)
- 2026-12-04: merged 6 feat/load-forecaster (PR #7)
- 2026-12-04: merged features 0 to 5 (PRs #1 to #6); hospital list confirmed by the user
- 2026-12-04: feature 5 built.
- 2026-12-04: features 2, 3 and 4 built on stacked branches.
- 2026-12-04: feature 1 built on a stacked branch; fetched Silk Board and Varthur rain.
- 2026-12-04: installed gh and make with the user's approval; added ward boundaries; make test and make lint pass.
- 2026-12-04: scaffold implemented and committed; data inspected.
- 2026-12-04: fresh start; no PROGRESS.md found, remote repository empty.
