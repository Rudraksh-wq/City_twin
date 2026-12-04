# CityCare Twin BLR

A digital twin of Bengaluru's emergency healthcare network during floods.

When rain floods an underpass, ambulances take longer routes, some wards lose emergency access and
hospitals far from the water can fill with rerouted patients. This project aims to make that visible
early enough to act. Study area: South-East Bengaluru (Koramangala, HSR Layout, Bellandur,
Silk Board).

Status: under construction. See [PROGRESS.md](PROGRESS.md) for what works today and
[docs/PROJECT.md](docs/PROJECT.md) for the full specification.

## Setup

Requires [uv](https://docs.astral.sh/uv/), Node.js 22 or newer and, for the pre-commit secret scan,
network access on first run.

```sh
npm install
npm run setup
npm run dev        # or: make dev
```

The backend runs on http://localhost:8000 and the dashboard on http://localhost:5173.
No API key is needed; copy `.env.example` to `.env` only if you want to use a real provider.

## Demo

```sh
make demo          # or: npm run demo
```

Starts both servers, opens the browser and replays 5 Sept 2022 in about 90 seconds with the mock
model. A script acts as the coordinator: it approves the first plan, files a Kannada report from
Bellandur, verifies it, then approves again after the hidden-surge warning. Add `--offline`
(`uv run python scripts/run_demo.py --offline`) to draw the map without online tiles.
`uv run python scripts/demo_report.py` prints the same run as text. Plug a laptop in first: on
battery the demo can run several times slower. Measured figures are in `docs/SIMULATION.md`.

## Emergency room view

Click a hospital in the list or on the map to simulate its emergency room for the next four hours,
compared with a dry day. It uses published Indian figures for that kind of hospital, not
measurements of the hospital itself. Details in `docs/SIMULATION.md`.

## Tests

```sh
npm run test
npm run lint
npm --prefix frontend run e2e    # end to end; first: npx --prefix frontend playwright install chromium
```

## Data

Sources, licences and the Real / Estimated / Simulated labels are listed in [data/SOURCES.md](data/SOURCES.md).
Map data (c) OpenStreetMap contributors, ODbL.

## Dashboard

`make dev` starts the API on port 8000 and the dashboard on http://localhost:5173. Add
`?basemap=offline` to draw the map from cached roads only.

![Dashboard during the replay](docs/screenshots/dashboard.png)

## Drafts

After a plan is approved the dashboard prepares hospital pre-alert and traffic-police corridor
drafts to copy or download. Nothing is sent. Signal holds and real delivery need an operational
partner, and Bengaluru already has work of that kind that this project does not connect to.
