"""Train the Sandworm Activity & Risk Level Random Forest classifier."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/processed/sandworm_dataset.csv"
MODEL = ROOT / "data/processed/sandworm_model.joblib"
METRICS = ROOT / "data/processed/sandworm_model_metrics.json"
CONTRACT = ROOT / "data/processed/sandworm_input_contract.json"

CATEGORICAL = ["zone_id"]
NUMERIC = [
    "x",
    "y",
    "background_noise",
    "vibration_reading",
    "signal_strength",
    "acoustic_reading",
]
FEATURES = CATEGORICAL + NUMERIC
GROUP_COL = "event_id"
TARGET = "risk_level"
CLASS_LABELS = ["No Activity", "Low Risk", "Medium Risk", "High Risk"]

# Explicitly excluded to prevent data leakage (ground-truth / synthetic metadata).
EXCLUDED_COLUMNS = [
    "event_id",
    "timestep",
    "time_s",
    "sensor_id",
    "row",
    "col",
    "arrival_time_s",
    "has_sandworm",
    "worm_row",
    "worm_col",
    "worm_distance_to_sensor",
    "worm_speed",
    "worm_direction_deg",
]


def train(
    dataset: Path | str = DATA,
    model_path: Path | str = MODEL,
    metrics_path: Path | str = METRICS,
    contract_path: Path | str = CONTRACT,
) -> Pipeline:
    df = pd.read_csv(dataset)
    required = FEATURES + [GROUP_COL, TARGET]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    if df[required].isna().any().any():
        bad_cols = df[required].columns[df[required].isna().any()].tolist()
        raise ValueError(f"Missing values in required model columns: {bad_cols}")

    unknown_labels = sorted(set(df[TARGET].unique()) - set(CLASS_LABELS))
    if unknown_labels:
        raise ValueError(f"Unexpected target labels: {unknown_labels}")

    X = df[FEATURES].copy()
    X["zone_id"] = X["zone_id"].astype(str)
    for col in NUMERIC:
        X[col] = pd.to_numeric(X[col], errors="raise").astype(float)
    y = df[TARGET].astype(str)
    groups = df[GROUP_COL].astype(str)

    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    train_idx, test_idx = next(splitter.split(X, y, groups))
    xtr, xte = X.iloc[train_idx], X.iloc[test_idx]
    ytr, yte = y.iloc[train_idx], y.iloc[test_idx]
    train_events = sorted(groups.iloc[train_idx].unique().tolist())
    test_events = sorted(groups.iloc[test_idx].unique().tolist())

    overlap = set(train_events) & set(test_events)
    if overlap:
        raise RuntimeError(f"Group leakage detected across events: {sorted(overlap)}")

    prep = ColumnTransformer(
        [
            ("zone", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
            ("numeric", "passthrough", NUMERIC),
        ]
    )
    pipe = Pipeline(
        [
            ("preprocessor", prep),
            (
                "classifier",
                RandomForestClassifier(
                    n_estimators=250,
                    max_depth=16,
                    min_samples_leaf=3,
                    class_weight="balanced",
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    pipe.fit(xtr, ytr)
    pred = pipe.predict(xte)

    acc = float(accuracy_score(yte, pred))
    p_macro, r_macro, f1_macro, _ = precision_recall_fscore_support(
        yte, pred, labels=CLASS_LABELS, average="macro", zero_division=0
    )
    p_weight, r_weight, f1_weight, _ = precision_recall_fscore_support(
        yte, pred, labels=CLASS_LABELS, average="weighted", zero_division=0
    )
    p_cls, r_cls, f1_cls, sup_cls = precision_recall_fscore_support(
        yte, pred, labels=CLASS_LABELS, average=None, zero_division=0
    )
    cm = confusion_matrix(yte, pred, labels=CLASS_LABELS)

    per_class = {}
    for idx, label in enumerate(CLASS_LABELS):
        per_class[label] = {
            "precision": round(float(p_cls[idx]), 5),
            "recall": round(float(r_cls[idx]), 5),
            "f1_score": round(float(f1_cls[idx]), 5),
            "support": int(sup_cls[idx]),
        }

    metrics = {
        "algorithm": "RandomForestClassifier",
        "target": TARGET,
        "class_labels": CLASS_LABELS,
        "split_strategy": f"GroupShuffleSplit by {GROUP_COL} (80/20, random_state=42)",
        "rows": int(len(df)),
        "train_rows": int(len(xtr)),
        "test_rows": int(len(xte)),
        "train_events_count": len(train_events),
        "test_events_count": len(test_events),
        "event_overlap_count": len(overlap),
        "accuracy": round(acc, 5),
        "precision_macro": round(float(p_macro), 5),
        "recall_macro": round(float(r_macro), 5),
        "f1_macro": round(float(f1_macro), 5),
        "precision_weighted": round(float(p_weight), 5),
        "recall_weighted": round(float(r_weight), 5),
        "f1_weighted": round(float(f1_weight), 5),
        "per_class": per_class,
        "confusion_matrix": {
            "labels": CLASS_LABELS,
            "matrix": [[int(v) for v in row] for row in cm],
        },
        "features": FEATURES,
        "excluded_columns": EXCLUDED_COLUMNS,
        "data_limitation": (
            "Trained on synthetic Arrakis seismic sensor data generated from a "
            "documented attenuation physics model; metrics validate pipeline "
            "behavior rather than real-world field accuracy."
        ),
    }

    for path in (model_path, metrics_path, contract_path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)

    joblib.dump(pipe, model_path, compress=3)
    Path(metrics_path).write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    contract = {
        "contract_version": "1.0.0",
        "model_type": "RandomForestClassifier",
        "target": TARGET,
        "class_labels": CLASS_LABELS,
        "granularity": "per_sensor_reading",
        "features": FEATURES,
        "categorical_features": CATEGORICAL,
        "numeric_features": NUMERIC,
        "excluded_leakage_columns": EXCLUDED_COLUMNS,
        "group_split_column": GROUP_COL,
        "example_payload": {
            "zone_id": "E1",
            "x": 30,
            "y": 44,
            "background_noise": 2.2,
            "vibration_reading": 21.5,
            "signal_strength": 19.3,
            "acoustic_reading": 15.8,
        },
        "output_contract": {
            "activity_detected": "bool",
            "activity_probability": "float in [0, 1]",
            "risk_level": "one of CLASS_LABELS",
            "class_probabilities": "dict[label, float]",
            "estimated_location": "dict(row, col, x, y, residual_error) or null",
            "movement": "dict(speed, direction_deg, direction_label, velocity_x, velocity_y, displacement, trail)",
            "predicted_next_location": "dict(row, col, x, y, delta_t) or null",
            "affected_grid_cells": "list",
            "extraction_zone_risks": "list",
            "safety_alerts": "list[str]",
            "sensors": "list[dict]",
        },
        "data_limitation": metrics["data_limitation"],
    }
    Path(contract_path).write_text(json.dumps(contract, indent=2), encoding="utf-8")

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
