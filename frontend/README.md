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
| `POST /api/optimize/path` | A* routes |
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

Every two seconds the app calls `POST /api/sandworm/step`. The backend moves a simulated sandworm, makes the
25 sensor readings and runs the model on them. The map shows the position that the model works out, not the
true one. Spice zones with a higher predicted yield attract the sandworm more.

The settings are in `LIVE_WORM` in `src/api.js`. `buffer_cells` has to stay 0 for now: with 1 or more, the
starting point (12, 10) is inside a blocked area and the sandworm never moves. With 0 it keeps off the zones,
but it can sometimes pass close to Arrakeen Command. The backend has one sandworm, so with two open browser
tabs it moves twice as fast.

### Recorded runs

If the live sandworm is not available, the app sends recorded sensor readings (`src/data/sensorReadings.json`)
to `POST /api/predict/sandworm`, one moment at a time, and plays the answers one after another. The true
position is never sent.

There are twelve runs. A random one starts, and another follows when it ends. Add `?run=1` to
`?run=12` to the address to see a certain run instead of the live sandworm. For a recording, use
http://localhost:5173/?quality=high&run=1.

The runs were made with `src/analytics/generate_sandworm_dataset.py`, using its zone exclusion with
`--buffer-cells 4`. The `cells` of the zones were left out of the grid file for this, so the sandworm keeps
at least 4 cells away from the centre of each settlement, spice zone and the base. With the full zones, 90%
of the map is blocked and the sandworm only circles in small gaps. The runs are not part of the training data.

`POST /api/sandworm/tracker/reset` is called before each event. The backend has one shared tracker, so
two open browser tabs that load at the same time can disturb each other. Refresh the page if that happens.

If the backend does not answer at all, the app plays a saved run of the same model and says so on screen.

## Routes

The Route tab asks `POST /api/optimize/path` for a route with the current scenario and seed. With
"Avoid the sandworm" on, the latest answer from `/api/predict/sandworm` is sent along, so the route is
worked out again whenever the sandworm moves. Only one request runs at a time.

Without the endpoint, the tab says so and the rest of the app keeps working.

## Where things are

| File | What it does |
|---|---|
| `src/App.jsx` | Puts the page together and remembers the scenario, layers and selection |
| `src/api.js` | Calls the backend and prepares the data. Also holds the water, spice and storm settings |
| `src/useLiveWorm.js` | Moves the live sandworm every two seconds |
| `src/wormRuns.js` | Chooses which sandworm run to play |
| `src/useRoute.js` | Keeps the route up to date while the sandworm moves |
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
