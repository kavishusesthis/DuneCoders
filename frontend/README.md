# Arrakis Pulse: frontend

A 3D desert map with water and spice dashboards, built with React and Three.js.

## Run it

You need [Node.js](https://nodejs.org) (LTS version). In a terminal opened in this folder:

```bash
npm install
npm run dev
```

Open the link it prints, usually http://localhost:5173.

## Run it with the backend

Open a second terminal in the main project folder (the one with `requirements.txt`). The first time:

```bash
python -m venv .venv
.venv\Scripts\activate          # on Mac or Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Then start the backend, and refresh the page:

```bash
python -m uvicorn src.api.main:app --port 8000
```

Next time, only the `activate` and `uvicorn` lines are needed.

The badge at the top shows which data is on screen:

- **Live data**: from the backend. **New conditions** keeps the scenario but loads different values.
- **Backend not connected**: shows one saved run for each scenario. **Try again** reconnects.

## Backend endpoints used

| Endpoint | Used for |
|---|---|
| `GET /api/grid` | Terrain, names and positions |
| `GET /api/sensors` | Vibration sensor positions |
| `POST /api/environment/scenario` | Weather, storm intensity, predictions and both optimizers |

The water reserve (250,000 L), spice budget (15 t) and storm limit (0.7) are set at the top of `src/api.js`.

## What is real and what is styling

- Dust amount, haze, wind arrows and the storm map follow the backend's `sandstorm_intensity` and wind values.
- The backend gives storm values for ten places. The storm map estimates the cells between them.
- Lighting, sand colour, heat shimmer and ground cracks are a fixed look for each scenario (`src/scene/looks.js`).
- "Visibility" is our own wording for the storm level. It is not a separate prediction.
- The heights in `hero_grid.json` are random for each cell, so the frontend smooths them for display.

## Sandworm and A* routes

The visuals are ready, but the backend does not send this data yet. **Threats > Show example** displays
hand-made values from `src/data/exampleThreat.js`, clearly marked as an example.

To switch on the real thing, add these two keys to the `POST /api/environment/scenario` response.
Nothing in the frontend needs to change.

```json
{
  "sandworm": {
    "probability": 0.82,
    "risk_level": "High",
    "position": { "row": 26, "col": 39 },
    "trail": [{ "row": 28, "col": 35 }, { "row": 27, "col": 37 }],
    "predicted_next": { "row": 25, "col": 42 },
    "speed_cells_per_min": 2.1,
    "danger_radius": 6,
    "sensor_readings": { "VS09": 0.86, "VS18": 0.52 },
    "alerts": ["Hagga Basin: sandworm nearby. Stop extraction."]
  },
  "routes": [
    { "id": "BASE-E3", "path": [[21, 23], [22, 22]], "blocked_cells": [[39, 26]] }
  ]
}
```

- Cells can be `{ "row", "col" }`, `{ "x", "y" }` or `[x, y]`. `x` is the column and `y` is the row.
- `trail` goes from oldest to newest. `sensor_readings` go from 0 to 1.
- Leave out `sandworm`, or its `position`, when there is no activity.
- The first route is drawn as the chosen one, and any others as alternatives.
- If spice allocations include `operating_hours`, the zone details show it.

## Where things are

| File | What it does |
|---|---|
| `src/App.jsx` | Puts the page together and remembers the scenario, layers and selection |
| `src/api.js` | Calls the backend and prepares the data. Also holds the water, spice and storm settings |
| `src/data/mockData.js`, `sampleState.json` | Saved runs shown without a backend |
| `src/data/exampleThreat.js` | Example sandworm and route |
| `src/scene/DesertScene.jsx` | Camera and all 3D parts |
| `src/scene/looks.js` | The list of scenarios and how each one looks |
| `src/scene/Atmosphere.jsx` | Sky, sun and haze |
| `src/scene/Dust.jsx` | Moving dust and dust clouds |
| `src/scene/HeatShimmer.jsx` | Heatwave distortion |
| `src/scene/stormField.js`, `StormLayer.jsx` | Storm map values and wind arrows |
| `src/scene/Terrain.jsx` | Dunes, storm map colours and ground cracks |
| `src/scene/WaterLayer.jsx` | Settlements, water tank and flow lines |
| `src/scene/SpiceLayer.jsx` | Spice columns and harvesters |
| `src/scene/SensorLayer.jsx` | Sensors and vibration waves |
| `src/scene/SandwormLayer.jsx`, `RouteLayer.jsx` | Sandworm tracking and A* routes |
| `src/scene/Marker.jsx`, `Labels.jsx` | Clicking, and name tags on the map |
| `src/scene/terrainMath.js` | Smooths the terrain and turns grid positions into 3D positions |
| `src/components/` | Scenario panel, side panel, details and threats |
| `src/styles.css` | All colours and layout |

`src/sim/`, `src/config.js` and `scripts/` are a separate sandworm simulation that the app does not use yet.
