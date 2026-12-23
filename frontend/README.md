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

- **Demo data**: no backend address is set
- **Live data**: loaded from the backend
- **Backend unreachable**: the address is set but loading failed, so demo data is shown

## What the backend must provide

One endpoint, `GET /api/state`, returning:

```json
{
  "grid_size": 50,
  "cells": [{ "x": 0, "y": 0, "elevation": 0.4, "terrain": "dune" }],
  "settlements": [{ "id": "S1", "name": "North Ridge", "x": 23, "y": 8, "population": 5200,
                    "water_demand": 520, "water_allocated": 430, "facility_id": "W1" }],
  "facilities": [{ "id": "W1", "name": "Ridge Reservoir", "x": 21, "y": 15,
                   "reserve": 1150, "capacity": 1800 }],
  "spice_zones": [{ "id": "Z1", "x": 36, "y": 7, "predicted_yield": 140, "risk": 0.4, "priority": 1 }],
  "routes": [{ "id": "R1", "from": "S1", "to": "Z1", "path": [[23, 8], [24, 8]] }]
}
```

- `cells` needs all 2,500 grid cells. `elevation` and `risk` go from 0 to 1.
- IDs must be unique across settlements, facilities and zones.
- `routes` can be left out until A* is done. The Routes switch appears once there is a route.
- Settlements and zones can include a `recommendation` text. Without it, the frontend writes a simple one.

FastAPI blocks other origins by default, so the backend also needs:

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
```

## Where things are

| File | What it does |
|---|---|
| `src/App.jsx` | Puts the page together and remembers what is selected |
| `src/api.js` | Loads data. Change field names here if the backend's differ |
| `src/data/mockData.js` | Demo data |
| `src/scene/DesertScene.jsx` | Camera, lights and all 3D parts, including routes |
| `src/scene/Terrain.jsx` | Dunes, rock and the coloured layer areas |
| `src/scene/WaterLayer.jsx` | Settlements, water tanks and flow lines |
| `src/scene/SpiceLayer.jsx` | Glowing spice columns |
| `src/scene/Marker.jsx` | Clicking, hovering and the selection ring |
| `src/scene/Labels.jsx` | Name tags on the map |
| `src/scene/terrainMath.js` | Turns grid positions into 3D positions |
| `src/components/Dashboard.jsx` | Side panel with totals and lists |
| `src/components/DetailPanel.jsx` | Details of the selected item |
| `src/components/helpers.js` | Risk levels and recommendation text |
| `src/styles.css` | All colours and layout |
