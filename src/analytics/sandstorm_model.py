"""Train the independent Sandstorm Random Forest regressor."""
from pathlib import Path
import argparse, json, math
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/processed/sandstorm_dataset.csv"
MODEL = ROOT / "data/processed/sandstorm_model.joblib"
METRICS = ROOT / "data/processed/sandstorm_model_metrics.json"
CONTRACT = ROOT / "data/processed/sandstorm_input_contract.json"
FEATURES = ["zone_id", "temperature", "wind_speed", "moisture"]
NUMERIC = FEATURES[1:]
TARGET = "sandstorm_intensity"
ZONES = ["E1", "E2", "E3", "E4", "E5"]

def train(dataset=DATA, model_path=MODEL, metrics_path=METRICS, contract_path=CONTRACT):
    df = pd.read_csv(dataset)
    required = FEATURES + [TARGET]
    missing = [c for c in required if c not in df]
    if missing: raise ValueError(f"Missing columns: {missing}")
    if df[required].isna().any().any(): raise ValueError("Missing model values.")
    if not df[TARGET].between(0, 1).all(): raise ValueError("Target must be in [0,1].")
    X, y = df[FEATURES], df[TARGET].astype(float)
    xtr, xte, ytr, yte = train_test_split(X, y, test_size=.20, stratify=X.zone_id, random_state=42)
    prep = ColumnTransformer([
        ("zone", OneHotEncoder(handle_unknown="ignore"), ["zone_id"]),
        ("numeric", "passthrough", NUMERIC)
    ])
    pipe = Pipeline([
        ("preprocessor", prep),
        ("regressor", RandomForestRegressor(n_estimators=250, max_depth=16,
            min_samples_leaf=3, random_state=42, n_jobs=-1))
    ])
    pipe.fit(xtr, ytr)
    pred = pipe.predict(xte)
    mse = mean_squared_error(yte, pred)
    metrics = {
        "algorithm": "RandomForestRegressor",
        "target": TARGET,
        "rows": int(len(df)),
        "train_rows": int(len(xtr)),
        "test_rows": int(len(xte)),
        "mae": round(float(mean_absolute_error(yte, pred)), 5),
        "mse": round(float(mse), 6),
        "rmse": round(float(math.sqrt(mse)), 5),
        "r2": round(float(r2_score(yte, pred)), 5),
        "data_limitation": "Synthetic scenario labels from a documented illustrative environmental index; metrics do not establish real Arrakis forecasting accuracy."
    }
    for path in [model_path, metrics_path, contract_path]:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, model_path, compress=3)
    Path(metrics_path).write_text(json.dumps(metrics, indent=2))
    contract = {
        "contract_version": "1.0.0",
        "target": TARGET,
        "range": [0, 1],
        "features": FEATURES,
        "risk_thresholds": {"low": [0, .33], "medium": [.33, .66], "high": [.66, 1]},
        "example_payload": {"zone_id": "E1", "temperature": 30.0, "wind_speed": 8.0, "moisture": 20.0},
        "data_limitation": metrics["data_limitation"]
    }
    Path(contract_path).write_text(json.dumps(contract, indent=2))
    print(json.dumps(metrics, indent=2))
    return pipe

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", type=Path, default=DATA)
    p.add_argument("--model-out", type=Path, default=MODEL)
    p.add_argument("--metrics-out", type=Path, default=METRICS)
    p.add_argument("--contract-out", type=Path, default=CONTRACT)
    a = p.parse_args()
    train(a.dataset, a.model_out, a.metrics_out, a.contract_out)
