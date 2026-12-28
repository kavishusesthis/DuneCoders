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
| `POST /api/predict/sandworm`, `POST /api/sandworm/tracker/reset` | Sandworm detection, location, movement and alerts |

The water reserve (250,000 L), spice budget (15 t) and storm limit (0.7) are set at the top of `src/api.js`.

## Slow computer or recording a video

If the picture runs slowly, the app first lowers the sharpness and then turns the glow off. To keep all
effects on, for example when recording, open http://localhost:5173/?quality=high.

## What is real and what is styling

- Dust amount, haze, wind arrows and the storm map follow the backend's `sandstorm_intensity` and wind values.
- The backend gives storm values for ten places. The storm map estimates the cells between them.
- Lighting, sand colour, heat shimmer and ground cracks are a fixed look for each scenario (`src/scene/looks.js`).
- "Visibility" is our own wording for the storm level. It is not a separate prediction.
- Rocks, cliffs, the sky and the glow are decoration. They are not in the grid data.
- The screen shakes and turns red at the edges when the sandworm is within 5 cells of a spice zone.
- The desert around the 50 × 50 map is scenery. It has no data behind it.
- The heights in `hero_grid.json` are random for each cell, so the frontend smooths them for display.

- Wind directions say where the wind comes from. North is towards high `y`, as in the sensor names.
- The sandworm glides between estimated positions. The positions themselves come from the model and tracker.

## Sandworm

The app sends recorded sensor readings (`src/data/sensorReadings.json`) to `POST /api/predict/sandworm`,
one moment at a time, and plays the answers one after another. The readings come from seven simulated
events that were held out when the model was trained. The true sandworm position is never sent.

`POST /api/sandworm/tracker/reset` is called before each event. The backend has one shared tracker, so
two open browser tabs that load at the same time can disturb each other. Refresh the page if that happens.

If the endpoint does not answer, the app plays a saved run of the same model and says so on screen.
The sandworm does not depend on the chosen weather scenario.

## A* routes

The map can draw routes, but the backend does not send any yet. To switch them on, add this to the
`POST /api/environment/scenario` response:

```json
"routes": [
  { "id": "BASE-E3", "path": [[21, 23], [22, 22]], "blocked_cells": [[39, 26]] }
]
```

- Cells can be `[x, y]`, `{ "x", "y" }` or `{ "row", "col" }`. `x` is the column and `y` is the row.
- The first route is drawn as the chosen one, and any others as alternatives.

## Where things are

| File | What it does |
|---|---|
| `src/App.jsx` | Puts the page together and remembers the scenario, layers and selection |
| `src/api.js` | Calls the backend and prepares the data. Also holds the water, spice and storm settings |
| `src/data/` | Saved model runs shown without a backend |
| `src/scene/DesertScene.jsx` | Camera and all 3D parts |
| `src/scene/CameraControls.jsx` | Turning, moving and zooming the map, and gliding to what is clicked. Fits the map to the screen at the start |
| `src/scene/looks.js` | The list of scenarios and how each one looks |
| `src/scene/Atmosphere.jsx` | Sky, sun and haze |
| `src/scene/Dust.jsx` | Moving dust and dust clouds |
| `src/scene/Effects.jsx` | Glow, heatwave distortion and the shake when the sandworm is close |
| `src/scene/Sky.jsx` | Sunset sky |
| `src/scene/Scenery.jsx` | Rocks and cliffs |
| `src/scene/SettlementModel.jsx`, `SandwormBody.jsx` | Detailed 3D models |
| `src/scene/stormField.js`, `StormLayer.jsx` | Storm map values and wind arrows |
| `src/scene/Terrain.jsx` | Dunes, storm map colours and ground cracks |
| `src/scene/WaterLayer.jsx` | Settlements, water tank and flow lines |
| `src/scene/SpiceLayer.jsx` | Spice columns and harvesters |
| `src/scene/SensorLayer.jsx` | Sensors and vibration waves |
| `src/scene/SandwormLayer.jsx`, `RouteLayer.jsx` | Sandworm tracking and A* routes |
| `src/scene/Marker.jsx`, `Labels.jsx` | Clicking, and name tags that avoid each other |
| `src/scene/terrainMath.js` | Smooths the terrain and turns grid positions into 3D positions |
| `src/components/` | Scenario panel, side panel, details and threats |
| `src/styles.css` | All colours and layout |

`src/sim/`, `src/config.js` and `scripts/` are a separate sandworm simulation that the app does not use yet.
