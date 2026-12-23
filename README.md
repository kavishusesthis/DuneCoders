# Arrakis Pulse – The Spice & Sand Protocol

**DUNESDAY Hackathon — Round 2: Development and Implementation**

> *"He who controls the data controls the spice, and one wrong vibration wakes the deep."*

## Overview

On the unforgiving sands of Arrakis, survival depends on balancing scarce resources, predicting environmental threats, and preventing sabotage. **Arrakis Pulse** is a Desert Survival and Resource Intelligence System designed to optimize spice extraction, predict sandworm activity, manage water reserves, and detect suspicious transactions.

## Key Focus Areas

- **Predictive Analytics** — Forecast water demand, sandworm activity, and environmental threats.
- **Resource Optimization** — Optimize scarce water reserve allocation across settlements and spice extraction rates.
- **Pathfinding Algorithms** — Plan safe traversal and harvesting routes across desert terrain.
- **Data Security & Integrity** — Detect suspicious transactions and prevent data sabotage.
- **Interactive Simulations** — Real-time simulation and visualization of desert survival and resource intelligence.

## What's Built So Far

### Water Management Pipeline (Completed)
- **Synthetic Water Dataset** (`src/analytics/water_dataset.py`) — Generates `10,000` records (`2,000` per settlement `S1`–`S5`) grounded in `data/raw/hero_grid.json` → `data/processed/water_management_dataset.csv` and `water_dataset_summary.json`.
- **Water Demand ML Model** (`src/analytics/water_model.py`) — Random Forest Regressor (`150` trees, `9.8 MB`) predicting daily settlement water demand (`Liters/day`) → `data/processed/water_demand_rf.joblib`.
  - Test performance: **R² = `0.9787`**, **MAE = `5,237 L/day`** (`5.4%` of mean demand).
  - Metrics & API contract: `data/processed/water_model_metrics.json` and `data/processed/water_input_contract.json` (14 model features, bounds, units, and example payloads).
- **Water Distribution Optimizer** (`src/optimization/water_optimizer.py`) — 2-tier fair allocation engine (covers urgent survival deficits first, then safety buffers) across `S1`–`S5`.
- **Simulation Scenarios & End-to-End Predictor** (`src/analytics/water_scenarios.py`) — Generates `500` target-free "what-if" scenarios (`100` per settlement) → `data/processed/water_simulation_scenarios.csv`, and connects demand prediction + allocation optimization in one call.

## Project Structure

```text
dunesday/
├── README.md
├── requirements.txt
├── pytest.ini
├── docs/
│   ├── architecture/                  # System design and architecture diagrams
│   └── presentation/                  # Round 2 PPT submission (5–6 slides)
├── data/
│   ├── raw/
│   │   └── hero_grid.json             # Arrakeen terrain grid & settlement anchors (S1–S5, BASE)
│   └── processed/
│       ├── water_management_dataset.csv
│       ├── water_dataset_summary.json
│       ├── water_demand_rf.joblib     # Trained Random Forest model (9.8 MB)
│       ├── water_model_metrics.json
│       ├── water_input_contract.json  # FastAPI-ready input schema & examples
│       └── water_simulation_scenarios.csv
├── src/
│   ├── analytics/
│   │   ├── water_dataset.py           # Dataset generator
│   │   ├── water_model.py             # Model training, evaluation & prediction
│   │   └── water_scenarios.py         # 500 scenario generator & end-to-end predictor
│   ├── optimization/
│   │   └── water_optimizer.py         # 2-tier water reserve allocator
│   ├── simulation/
│   │   ├── grid_generator.py          # Terrain grid generator
│   │   └── view_grid.py               # Grid visualizer
│   ├── pathfinding/                   # (Planned) Hazard-aware desert pathfinding
│   ├── security/                      # (Planned) Anomaly & transaction detection
│   ├── api/                           # (Planned) FastAPI backend service endpoints
│   └── frontend/                      # (Planned) Interactive UI & dashboard
└── tests/
    ├── unit/
    │   ├── test_water_dataset.py
    │   ├── test_water_model.py
    │   ├── test_water_optimizer.py
    │   └── test_water_scenarios.py
    └── integration/
        ├── test_end_to_end_pipeline.py
        └── test_challenger_probes.py
```

## Quick Start

```bash
# 1. Create and activate the virtual environment (if not already set up)
python3 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the automated test suite
pytest -v
```

## Submission Checklist (Round 2)

- [x] **Water Management Prototype**: Dataset, trained Random Forest ML model, optimizer, simulation scenarios, and automated tests.
- [ ] **Remaining Modules**: Pathfinding, security, FastAPI backend, and frontend UI integration.
- [ ] **PPT Submission (5–6 Slides)** *(excluding title and thank-you slides)*:
  - Problem Statement
  - Proposed Solution and its Key Features
  - Technology Stack Used
  - Challenges Faced During Development
  - Future Scope and Scalability
