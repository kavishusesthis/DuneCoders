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

- **Live data**: from the backend. **New scenario** loads different weather and supply conditions.
- **Backend not connected**: shows one saved run of the team's models. **Try again** reconnects.

## Backend endpoints used

| Endpoint | Used for |
|---|---|
| `GET /api/grid` | Terrain, names and positions |
| `POST /api/simulate/water` | Demand prediction and water distribution for all settlements |
| `POST /api/simulate/spice` | Yield prediction, once for each zone |
| `POST /api/optimize/spice` | Spice quotas for all zones |

The water reserve (250,000 L) and spice budget (15 t) are set at the top of `src/api.js`.

A* routes are ready to draw but no endpoint provides them yet. The map expects
`routes: [{ "id": "R1", "path": [[21, 23], [22, 23]] }]`, as `[x, y]` grid cells.

The heights in `hero_grid.json` are random for each cell, so the frontend smooths them for display.
This does not change the data used by the models.

## Where things are

| File | What it does |
|---|---|
| `src/App.jsx` | Puts the page together and remembers what is selected |
| `src/api.js` | Calls the backend and prepares the data. Also holds the water and spice settings |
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
