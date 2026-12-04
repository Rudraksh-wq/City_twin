# Progress

Last updated: 2026-12-04 by Claude Code (Sonnet 5.5)

## Status
- Current feature: 5 feat/access-redundancy (done on its branch)
- Branch state: stacked and pushed, none merged: chore/scaffold <- feat/data-ingestion <- feat/twin-state <- feat/knowledge-graph <- feat/flood-simulation <- feat/access-redundancy. No pull requests (gh installed, not logged in)
- Last completed step: features 0 to 5 implemented; 53 backend tests, 2 frontend tests and ruff pass
- **Next step: if `gh auth status` succeeds, merge the stack in order (PR for chore/scaffold, merge; `git rebase --onto main <previous branch> <next branch>`, push --force-with-lease, PR, merge; and so on). Then start feature 6 feat/load-forecaster (synthetic generator with fixed seed, XGBoost, saved model, docs/MODEL.md stating the data is synthetic).**

## Feature checklist
- [ ] 0 chore/scaffold
- [ ] 1 feat/data-ingestion
- [ ] 2 feat/twin-state
- [ ] 3 feat/knowledge-graph
- [ ] 4 feat/flood-simulation
- [ ] 5 feat/access-redundancy
- [ ] 6 feat/load-forecaster
- [ ] 7 feat/hidden-surge-detector
- [ ] 8 feat/ambulance-optimizer
- [ ] 9 feat/live-simulation-engine
- [ ] 10 feat/llm-normalizer
- [ ] 11 feat/advisory-rag
- [ ] 12 feat/agents
- [ ] 13 feat/api
- [ ] 14 feat/dashboard
- [ ] 15 feat/citizen-reports
- [ ] 16 feat/prealert-drafts
- [ ] 17 feat/live-weather
- [ ] 18 feat/integration-e2e
- [ ] 19 feat/demo-scenario
- [ ] 20 perf/demo-polish
- [ ] 21 feat/er-zoom
- [ ] 22 docs/final

## Waiting on me
- Run `gh auth login` (checked 2026-12-04: still not logged in).
- Confirm or edit data/raw/hospitals_beds.csv (needed before feature 2 seeding). 22 rows; see notes column for conflicting sources.
- Later (feature 19): which event to replay (default Sept 2022).

## Decisions and notes
- Features were stacked while GitHub login was missing, a deviation from the one-branch-at-a-time workflow.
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
- CI has not run yet.
- Ward GeoJSON licence is unspecified (noted in data/SOURCES.md).
- D12 to D14 figures come from the spec; their linked pages were not re-read.
- Fonts (IBM Plex) are named in theme.css but not bundled yet (feature 14).

## Log (newest first)
- 2026-12-04: feature 5 built.
- 2026-12-04: features 2, 3 and 4 built on stacked branches.
- 2026-12-04: feature 1 built on a stacked branch; fetched Silk Board and Varthur rain.
- 2026-12-04: installed gh and make with the user's approval; added ward boundaries; make test and make lint pass.
- 2026-12-04: scaffold implemented and committed; data inspected.
- 2026-12-04: fresh start; no PROGRESS.md found, remote repository empty.
