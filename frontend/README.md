# Arrakis Pulse: frontend

A 3D desert map with water and spice dashboards, built with React and Three.js.

## Run it

You need [Node.js](https://nodejs.org) (LTS version). In a terminal opened in this folder:

```bash
npm install
npm run dev
```

Open the link it prints, usually http://localhost:5173.

## Connect the backend

1. Make a file called `.env` in this folder, containing:

   ```
   VITE_API_URL=http://localhost:8000
   ```

2. Restart `npm run dev`.

The badge at the top shows which data is on screen:

- **Sample model run**: no backend address is set, so it shows one saved run of the team's models
- **Live data**: loaded from the backend
- **Backend unreachable**: the address is set but loading failed, so the saved run is shown

## What the backend must provide

One endpoint, `GET /api/state`, returning the team's existing outputs unchanged:

| Key | Value |
|---|---|
| `grid` | The contents of `data/raw/hero_grid.json` |
| `water` | The result of `optimize_water_distribution()` |
| `spice` | The result of `optimize_spice_extraction()` |
| `routes` | Optional, for A*: `[{ "id": "R1", "path": [[21, 23], [22, 23]] }]`, as `[x, y]` grid cells |

A working example, run from the main project folder with `uvicorn FILE_NAME:app --port 8000`:

```python
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.analytics import spice_scenarios, water_scenarios
from src.optimization.spice_optimizer import optimize_spice_extraction

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)

GRID = json.loads(Path("data/raw/hero_grid.json").read_text(encoding="utf-8"))


@app.get("/api/state")
def state(seed: int = 42, water_reserve: float = 250000, spice_budget: float = 15):
    water = water_scenarios.run_scenario_prediction(
        "S1", seed=seed, total_available_reserves=water_reserve
    )["optimization"]

    zone_states = []
    for i, zone_id in enumerate(["E1", "E2", "E3", "E4", "E5"]):
        result = spice_scenarios.run_scenario_prediction(zone_id, seed=seed + i)
        zone_states.append({
            **result["selected_scenario"],
            "predicted_spice_yield": result["predicted_spice_yield_tonnes_per_day"],
        })
    spice = optimize_spice_extraction(zone_states, total_harvest_budget_tonnes=spice_budget)

    return {"grid": GRID, "water": water, "spice": spice, "routes": []}
```

The example needs two fixes in the spice code first:

- `optimize_spice_extraction` has to be in `src/optimization/spice_optimizer.py`. It is currently in `tests/unit/test_spice_optimizer.py`.
- `spice_yield_model.joblib` has to be retrained with scikit-learn 1.10.0, the version the water model was saved with.

The `water_reserve` and `spice_budget` defaults are placeholders for the team to decide.

The heights in `hero_grid.json` are random for each cell, so the frontend smooths them for display. This does not change the data used by the models or A*.

## Where things are

| File | What it does |
|---|---|
| `src/App.jsx` | Puts the page together and remembers what is selected |
| `src/api.js` | Loads data. Change field names here if the backend's differ |
| `src/data/mockData.js` | Loads the saved sample run |
| `src/data/sampleState.json` | One saved run of the team's models |
| `src/scene/DesertScene.jsx` | Camera, lights and all 3D parts, including routes |
| `src/scene/Terrain.jsx` | Dunes, rock and the coloured layer areas |
| `src/scene/WaterLayer.jsx` | Settlements, water tanks and flow lines |
| `src/scene/SpiceLayer.jsx` | Glowing spice columns |
| `src/scene/Marker.jsx` | Clicking, hovering and the selection ring |
| `src/scene/Labels.jsx` | Name tags on the map |
| `src/scene/terrainMath.js` | Smooths the terrain and turns grid positions into 3D positions |
| `src/components/Dashboard.jsx` | Side panel with totals and lists |
| `src/components/DetailPanel.jsx` | Details of the selected item |
| `src/components/helpers.js` | Units, status names and spice advice |
| `src/styles.css` | All colours and layout |
