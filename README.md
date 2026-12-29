# Arrakis Pulse – The Spice & Sand Protocol

## Overview

On the unforgiving sands of Arrakis, survival depends on balancing scarce resources, predicting environmental threats, and preventing sabotage. **Arrakis Pulse** is a Desert Survival and Resource Intelligence System designed to optimize spice extraction, predict sandworm activity, predict sandstorm activity, and manage water reserves.

## Core Idea

Desert operations face constantly changing weather, tight water reserves, spice quotas, and dynamic threats (sandstorms and sandworms). **Arrakis Pulse** unifies those signals into a single live simulation so operators can:
1. Forecast water demand and spice yield under different environmental scenarios.
2. Optimize water dispatch and spice extraction quotas with safety buffers.
3. Track real-time sandstorm intensity and sandworm movement across a 25-sensor network.
4. Plan safe convoy routes that dynamically detour around active hazards.

---

## Key Features & How It Works

### 1. Environmental Scenarios
Switch between live conditions at the top of the dashboard:
- **Nominal**, **Heatwave**, **Sandstorm**, **Dry conditions**, and **High efficiency**
- Live telemetry displays **Temperature**, **Wind** (speed and direction), **Moisture**, and **Storm intensity**, updating total **Water demand (kL)**, **Reserve left (kL)**, and **Spice yield (t)** dynamically.

### 2. Water Distribution Optimization (`Water` tab)
- Uses a trained ML model (`water_demand_rf.joblib`) to predict settlement water demand.
- Runs the water optimizer to dispatch reserves from **Arrakeen Command** so settlements meet or exceed their safety buffer (e.g., `2.0-day` safety buffer).
- Shows each settlement’s current days of supply and exact liters dispatched (*Habbanya Erg*, *The Great Flat*, *The Minor Erg*, *The Funeral Plain*, *Imperial Basin*).

### 3. Spice Yield & Quota Optimization (`Spice` tab)
- Predicts harvestable spice yield per zone (`spice_yield_model.joblib`) across extraction sites (*#1 Habbanya Ridge*, *#2 Plastic Basin*, *#3 Hagga Basin*, *#4 Broken Land*, *#5 Cielago Depression*).
- Computes extraction quotas while enforcing yield caps and reserve buffers.

### 4. Threat Monitoring & Alerts (`Threats` tab)
- **Sandstorms:** Tracks overall threat level (*Low / Medium / High*), visibility, average intensity, and per-zone storm probability (`sandstorm_model.joblib`).
- **Sandworms:** Monitors seismic sensor hits across 25 sensors (`VS01–VS25`) to estimate current location, heading, speed (`cells/s`), predicted next position, and distance to settlements/zones—triggering **CAUTION** and **HIGH RISK** alerts when a worm closes in (`sandworm_model.joblib` + least-squares multilateration).

### 5. Hazard-Aware Route Planning (`Route` tab)
- Uses **A\*** pathfinding over the `50×50` logical grid to route between any origin and destination (e.g., *Arrakeen Command* → *Habbanya Ridge*).
- Supports three routing profiles (**Fastest**, **Balanced**, **Safest**) and toggleable constraints (**Avoid the sandworm**, **Avoid strong storms**).
- Displays route length, shortest-route baseline, detour percentage, travel cost, strongest storm on route, and closest sandworm distance.

### 6. Interactive 3D Map
- Built with **React**, **Vite**, and **Three.js / React Three Fiber**.
- Layer toggles at the bottom let operators show/hide **Water**, **Spice**, **Storm map**, **Sensors**, **Sandworm**, and **Route**.
- Supports smooth orbit/pan/zoom controls and a **Whole map** reset button.

---

## Setup on a New Device

### Prerequisites
Install these first:
- **Git** — [git-scm.com](https://git-scm.com)
- **Python 3.10+** — [python.org](https://www.python.org/downloads/) *(On Windows, check **"Add Python to PATH"** during install.)*
- **Node.js (LTS)** — [nodejs.org](https://nodejs.org) *(includes `npm`)*

### 1. Clone the Repository
```bash
git clone https://github.com/kavishusesthis/DuneCoders.git
cd DuneCoders
```

### 2. Set Up the Python Backend

#### Windows (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
> If PowerShell blocks `Activate.ps1`, run this once and try again:
> ```powershell
> Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
> ```

#### Windows (Command Prompt / CMD)
```cmd
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
```

#### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

*(Optional — only needed if you want to open the 2D matplotlib grid viewer or use `scipy` least-squares directly: `pip install matplotlib scipy`.)*

### 3. Set Up the Frontend
Open a terminal in the `frontend` folder:
```bash
cd frontend
npm install
```
*(Same command on Windows, macOS, and Linux.)*

---

## Running the Full App

You need **two terminals** running at the same time.

### Terminal 1 — Start the Backend (FastAPI)
From the project root (`DuneCoders`):

**Windows (PowerShell):**
```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn src.api.main:app --reload --port 8000
```

**Windows (CMD):**
```cmd
.venv\Scripts\activate.bat
python -m uvicorn src.api.main:app --reload --port 8000
```

**macOS / Linux:**
```bash
source .venv/bin/activate
python3 -m uvicorn src.api.main:app --reload --port 8000
```

Verify the backend is running:
- Health check: `http://127.0.0.1:8000/api/health`
- Interactive API docs (Swagger): `http://127.0.0.1:8000/docs`

### Terminal 2 — Start the Frontend (React + Three.js)
From the project root:
```bash
cd frontend
npm run dev
```

Open the URL printed in the terminal (usually **`http://localhost:5173`**).

> **Tip:** Next time you run the project, you do **not** need to run `venv`, `pip install`, or `npm install` again—just activate `.venv`, start `uvicorn`, and run `npm run dev`.

---

## App Modes & URL Options

Look at the badge at the top of the dashboard:
- **Live data:** Connected to FastAPI. Use **New conditions** to refresh values inside the same scenario.
- **Backend not connected:** Runs offline using saved fallback data. Click **Try again** once the backend is running.

You can switch display and sandworm modes using URL query parameters:

| URL | Mode |
|---|---|
| `http://localhost:5173` | **Default live mode** — calls `POST /api/sandworm/step` every 2 seconds. |
| `http://localhost:5173/?quality=high` | **High quality mode** — keeps full sharpness and glow effects on (best for recordings/demos). |
| `http://localhost:5173/?run=1` (up to `?run=12`) | **Recorded run mode** — replays saved sensor readings through `POST /api/predict/sandworm`. |
| `http://localhost:5173/?quality=high&run=1` | **Combined** — high quality visuals with recorded run #1. |

> **Frontend build/preview commands** (run inside `frontend/`):
> - `npm run build` — create production bundle
> - `npm run preview` — preview the built app locally
> - `npm run lint` — run `oxlint` checks

---

## Running Tests & Tools

Activate `.venv` first, then run from the project root:

```bash
# Run all automated tests
pytest

# Open the 2D 50x50 grid map with all 25 vibration sensors
python src/simulation/view_grid.py
```
*(Use `python3` instead of `python` on macOS/Linux if needed.)*

---

## Data Sources & Retraining Models

Pre-trained models (`.joblib`) and processed datasets (`.csv`) are already committed in `data/processed/`, so you **do not** need to retrain to run the app.

Where our data comes from:
- **Real climate baseline:** `data/raw/climate_data.csv` — daily temperature, wind speed, and humidity from the **NASA POWER API** (`2020–2024`) for the Sahara, Arabian Desert, and Mojave.
- **Shared map & sensors:** `data/raw/hero_grid.json` (50×50 grid, zones `BASE`, `S1–S5`, `E1–E5`) and `data/raw/sandworm_sensors.json` (25 vibration sensors `VS01–VS25`).
- **Simulated targets:** Weather/water baselines use real Earth desert and WHO data; spice yields, sandstorm severity, and sandworm vibrations are synthetic simulations.

To regenerate datasets or retrain models (with `.venv` activated):

```bash
# Optional: re-download NASA POWER desert climate data
python src/analytics/download_climate_data.py

# Sandstorm dataset & model
python src/analytics/generate_sandstorm_dataset.py
python src/analytics/sandstorm_model.py

# Spice extraction dataset & model
python src/analytics/generate_spice_dataset.py
python src/analytics/spice_model.py

# Water demand dataset & model
python src/analytics/water_dataset.py
python src/analytics/water_model.py

# Sandworm vibration dataset & classifier
python src/analytics/generate_sandworm_dataset.py
python src/analytics/sandworm_model.py
```

---

## Main API Endpoints

| Group | Endpoint | Purpose |
|---|---|---|
| Status | `GET /api/health` | Check backend and loaded models |
| Map | `GET /api/grid`, `GET /api/zones`, `GET /api/zones/{zone_id}`, `GET /api/sensors` | Grid terrain, zones, and 25 vibration sensors |
| Predictions | `POST /api/predict/water`, `/api/predict/spice`, `/api/predict/sandstorm`, `/api/predict/sandworm` | Direct ML model predictions |
| Live Sandworm | `POST /api/sandworm/step`, `POST /api/sandworm/tracker/reset` | Advance or reset the shared live sandworm tracker |
| Optimization | `POST /api/optimize/water`, `/api/optimize/spice`, `/api/optimize/path` | Water dispatch, spice quotas, and A* pathfinding |
| Scenarios | `GET /api/scenarios/water`, `/api/scenarios/spice`, `POST /api/simulate/water`, `/api/simulate/spice`, `POST /api/environment/scenario` | Run combined or per-system simulations |
| Metadata | `GET /api/contracts/*`, `GET /api/metrics/*`, `GET /api/config/sandworm-physics`, `GET /api/dataset/summary` | Input contracts, model metrics, and physics config |

---

## Project Structure

```text
DuneCoders/
├── data/
│   ├── raw/                  # hero_grid.json, sandworm_sensors.json, climate_data.csv
│   └── processed/            # Generated datasets (.csv), trained models (.joblib), metrics & contracts (.json)
├── frontend/                 # React + Vite + Three.js 3D dashboard
│   └── src/
│       ├── components/       # UI panels (Dashboard, RoutePanel, ThreatPanel, ScenarioPanel)
│       └── scene/            # 3D terrain, sandworm, storm, dust, sensors, routes
├── src/
│   ├── analytics/            # Dataset generators, ML training scripts, sandworm tracking & prediction
│   ├── api/                  # FastAPI backend (main.py, schemas.py, services.py)
│   ├── optimization/         # Water & spice optimizers
│   ├── pathfinding/          # A* hazard-aware router (astar.py)
│   └── simulation/           # Grid viewer (view_grid.py)
├── tests/                    # Pytest test suite
├── requirements.txt          # Python dependencies
└── README.md
```

---

## Troubleshooting

- **`python` not found (macOS/Linux):** Use `python3` instead.
- **PowerShell script blocked (Windows):** Run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`, or use Command Prompt (`cmd`) with `.venv\Scripts\activate.bat`.
- **Port `8000` already in use:** Stop the other terminal running `uvicorn`, or run with `--port 8001` *(and update the backend URL in `frontend/src/api.js` if needed)*.
- **Two open browser tabs act strangely:** The backend shares one live sandworm tracker. Keep one tab open for smooth tracking, or refresh if tabs interfere.
- **Slow 3D graphics:** Leave the default URL (`http://localhost:5173`) — the app automatically lowers sharpness and glow if FPS drops.
