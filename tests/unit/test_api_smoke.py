from fastapi.testclient import TestClient

from src.api.main import app


def test_dual_model_load_and_endpoints():
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        body = health.json()
        assert body["grid_loaded"] is True
        assert body["water_model_loaded"] is True
        assert body["spice_model_loaded"] is True

        water_resp = client.post(
            "/api/predict/water",
            json={
                "settlement_id": "S1",
                "avg_elevation": 0.535,
                "favourable_terrain_pct": 0.8,
                "distance_from_base": 28.0179,
                "temperature": 39.5,
                "wind_speed": 22.0,
                "moisture": 0.21,
                "solar_irradiance": 710.0,
                "sandstorm_intensity": 0.25,
                "population": 1450,
                "water_stock": 120000.0,
                "daily_consumption": 95000.0,
                "recycling_efficiency": 0.78,
                "infrastructure_health": 0.84,
            },
        )
        assert water_resp.status_code == 200
        assert water_resp.json()["predicted_water_demand"] > 0

        spice_resp = client.post(
            "/api/predict/spice",
            json={
                "zone_id": "E1",
                "avg_elevation": 0.472,
                "elevation_variance": 0.0491,
                "area_cells": 129,
                "favourable_terrain_pct": 0.713,
                "spice_density": 0.3872,
                "deposit_depth": 6.89,
                "temperature": 24.77,
                "wind_speed": 3.37,
                "moisture": 6.56,
                "sandstorm_intensity": 0.4043,
                "equipment_efficiency": 0.722,
                "operating_hours": 13.43,
            },
        )
        assert spice_resp.status_code == 200
        assert spice_resp.json()["predicted_spice_yield"] > 0

        spice_opt = client.post(
            "/api/optimize/spice",
            json={
                "total_harvest_budget_tonnes": 100.0,
                "zone_states": [
                    {
                        "zone_id": "E1",
                        "predicted_spice_yield": 20.0,
                        "sandstorm_intensity": 0.2,
                        "equipment_efficiency": 0.85,
                        "operating_hours": 12.0,
                    }
                ],
            },
        )
        assert spice_opt.status_code == 200
        opt_body = spice_opt.json()
        assert opt_body["schema_version"] == "1.0.0"
        assert "unallocated_budget_tonnes" in opt_body["summary"]


def test_water_optimizer_simulations_and_read_routes():
    with TestClient(app) as client:
        # Read-only routes
        assert client.get("/api/grid").status_code == 200
        assert client.get("/api/zones").status_code == 200
        assert client.get("/api/zones/BASE").status_code == 200
        assert client.get("/api/zones/UNKNOWN").status_code == 404
        assert client.get("/api/contracts/water").status_code == 200
        assert client.get("/api/contracts/spice").status_code == 200
        assert client.get("/api/metrics/water").status_code == 200
        assert client.get("/api/metrics/spice").status_code == 200

        # Water optimizer
        water_opt = client.post(
            "/api/optimize/water",
            json={
                "total_available_reserves": 50000.0,
                "settlement_states": [
                    {
                        "settlement_id": "S1",
                        "predicted_demand": 40000.0,
                        "water_stock": 10000.0,
                    }
                ],
            },
        )
        assert water_opt.status_code == 200
        assert "summary" in water_opt.json()

        # End-to-end simulations (scenario CSV -> ML -> optimizer)
        sim_water = client.post(
            "/api/simulate/water",
            json={"settlement_id": "S1", "seed": 42},
        )
        assert sim_water.status_code == 200
        assert "optimization" in sim_water.json()

        sim_spice = client.post(
            "/api/simulate/spice",
            json={"zone_id": "E1", "seed": 42},
        )
        assert sim_spice.status_code == 200
        assert sim_spice.json()["predicted_spice_yield_tonnes_per_day"] > 0

        # Invalid payload validation (422 from Pydantic)
        bad_spice = client.post("/api/predict/spice", json={"zone_id": "INVALID"})
        assert bad_spice.status_code == 422