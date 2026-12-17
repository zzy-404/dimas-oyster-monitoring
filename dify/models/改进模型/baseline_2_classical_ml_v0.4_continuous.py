from __future__ import annotations

import argparse
import json
import os
import warnings
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

MODEL_NAME = "B2_ClassicalML_v0.4_continuous"

try:
    from xgboost import XGBClassifier
    HAS_XGBOOST = True
except Exception:
    HAS_XGBOOST = False


@dataclass
class B2Config:
    window_steps: int = 6
    test_size: float = 0.25
    random_state: int = 42
    output_dir: str = "b2_outputs"


SENSOR_COLS = [
    "water_temp",
    "salinity",
    "ph_value",
    "oyster_heart_rate",
    "conductivity",
    "tds",
    "heart_rate_quality",
]

OPTIONAL_WEATHER_COLS = ["air_temp", "relative_humidity", "precipitation_1h", "wind_angle", "pressure"]
LABEL_COL = "risk_level_int"


def generate_synthetic_oyster_dataset(n_steps: int = 1200, interval_minutes: int = 10, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    timestamps = pd.date_range(start="2026-01-01 00:00:00", periods=n_steps, freq=f"{interval_minutes}min")
    hour = timestamps.hour + timestamps.minute / 60.0
    circadian = np.sin(2 * np.pi * hour / 24.0)
    salinity = 25.0 + rng.normal(0, 0.35, n_steps)
    conductivity = salinity * 1.65 + rng.normal(0, 0.4, n_steps)
    df = pd.DataFrame({
        "timestamp": timestamps,
        "water_temp": 25.0 + 0.8 * circadian + rng.normal(0, 0.25, n_steps),
        "salinity": salinity,
        "ph_value": 8.05 + rng.normal(0, 0.04, n_steps),
        "oyster_heart_rate": 32.0 + 3.0 * circadian + rng.normal(0, 2.0, n_steps),
        "conductivity": conductivity,
        "tds": conductivity * 640 + rng.normal(0, 80, n_steps),
        "heart_rate_quality": np.clip(0.88 + rng.normal(0, 0.04, n_steps), 0, 1),
        "air_temp": 26.0 + 1.5 * circadian + rng.normal(0, 0.4, n_steps),
        "relative_humidity": 82.0 - 5.0 * circadian + rng.normal(0, 2.0, n_steps),
        "precipitation_1h": np.zeros(n_steps),
        "wind_angle": 120.0 + rng.normal(0, 15.0, n_steps),
        "pressure": 1008.0 + rng.normal(0, 1.5, n_steps),
        "event_label": "none",
        "scenario_id": "S0_baseline",
        "event_id": "event_0",
        "risk_type": "none",
        "risk_level_int": 0,
    })

    def inject_event(start: int, length: int, scenario: str, event_id: str) -> None:
        end = min(start + length, n_steps)
        idx = np.arange(start, end)
        progress = np.linspace(0, 1, len(idx))
        df.loc[idx, "scenario_id"] = scenario
        df.loc[idx, "event_id"] = event_id
        if scenario == "S1_simulated_rain":
            df.loc[idx, "event_label"] = "simulated_rainstorm"
            df.loc[idx, "precipitation_1h"] = 4.0 + 6.0 * progress
            df.loc[idx, "salinity"] -= 8.0 * progress
            df.loc[idx, "conductivity"] -= 12.0 * progress
            df.loc[idx, "tds"] -= 7500.0 * progress
            df.loc[idx, "ph_value"] -= 0.25 * progress
            df.loc[idx, "oyster_heart_rate"] += 10.0 * progress
            df.loc[idx, "risk_type"] = "water_quality_shift"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.65, 2, 1)
        elif scenario == "S2_pH_shift":
            df.loc[idx, "ph_value"] -= 0.75 * progress
            df.loc[idx, "oyster_heart_rate"] += 16.0 * progress
            df.loc[idx, "risk_type"] = "water_quality_shift"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.70, 2, 1)
        elif scenario == "S3_temperature_shift":
            df.loc[idx, "water_temp"] += 6.0 * progress
            df.loc[idx, "oyster_heart_rate"] += 14.0 * progress
            df.loc[idx, "risk_type"] = "water_quality_shift"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.60, 2, 1)
        elif scenario == "S4_sensor_fault":
            df.loc[idx, "heart_rate_quality"] = np.where(np.arange(len(idx)) % 2 == 0, 0.15, 0.95)
            df.loc[idx, "oyster_heart_rate"] = np.where(np.arange(len(idx)) % 2 == 0, 0.0, 120.0)
            df.loc[idx, "risk_type"] = "sensor_fault"
            df.loc[idx, "risk_level_int"] = 1
        elif scenario == "S5_compound_shift":
            df.loc[idx, "water_temp"] += 5.0 * progress
            df.loc[idx, "salinity"] -= 5.0 * progress
            df.loc[idx, "conductivity"] -= 8.0 * progress
            df.loc[idx, "tds"] -= 5000.0 * progress
            df.loc[idx, "ph_value"] -= 0.45 * progress
            df.loc[idx, "oyster_heart_rate"] += 20.0 * progress
            df.loc[idx, "risk_type"] = "compound"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.55, 2, 1)

    events = [
        (120, 60, "S1_simulated_rain", "event_s1_1"),
        (280, 55, "S2_pH_shift", "event_s2_1"),
        (450, 65, "S3_temperature_shift", "event_s3_1"),
        (620, 30, "S4_sensor_fault", "event_s4_1"),
        (760, 70, "S5_compound_shift", "event_s5_1"),
        (950, 55, "S2_pH_shift", "event_s2_2"),
    ]
    for event in events:
        inject_event(*event)

    df["water_temp"] = df["water_temp"].clip(0, 40)
    df["salinity"] = df["salinity"].clip(0, 45)
    df["ph_value"] = df["ph_value"].clip(6.0, 9.5)
    df["oyster_heart_rate"] = df["oyster_heart_rate"].clip(0, 140)
    df["conductivity"] = df["conductivity"].clip(0, 100)
    df["tds"] = df["tds"].clip(0, 100000)
    df["heart_rate_quality"] = df["heart_rate_quality"].clip(0, 1)
    return df


def slope_of_series(values: np.ndarray) -> float:
    values = np.asarray(values, dtype=float)
    if len(values) < 2 or np.all(np.isnan(values)):
        return 0.0
    x = np.arange(len(values))
    mask = ~np.isnan(values)
    if mask.sum() < 2:
        return 0.0
    try:
        return float(np.polyfit(x[mask], values[mask], 1)[0])
    except Exception:
        return 0.0


def build_sliding_window_features(df: pd.DataFrame, config: B2Config, label_col: str = LABEL_COL) -> Tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    df = df.copy()
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
        df = df.sort_values("timestamp").reset_index(drop=True)
    feature_cols = [col for col in SENSOR_COLS + OPTIONAL_WEATHER_COLS if col in df.columns]
    rows, labels, meta_rows = [], [], []
    for i in range(config.window_steps - 1, len(df)):
        window = df.iloc[i - config.window_steps + 1:i + 1]
        current = df.iloc[i]
        feat = {}
        for col in feature_cols:
            values = pd.to_numeric(window[col], errors="coerce").values.astype(float)
            feat[f"{col}_latest"] = float(values[-1]) if not np.isnan(values[-1]) else 0.0
            feat[f"{col}_mean"] = float(np.nanmean(values))
            feat[f"{col}_std"] = float(np.nanstd(values))
            feat[f"{col}_min"] = float(np.nanmin(values))
            feat[f"{col}_max"] = float(np.nanmax(values))
            feat[f"{col}_delta"] = float(values[-1] - values[0])
            feat[f"{col}_slope"] = slope_of_series(values)
        if "timestamp" in df.columns and pd.notna(current["timestamp"]):
            hour = current["timestamp"].hour + current["timestamp"].minute / 60.0
            feat["hour_sin"] = float(np.sin(2 * np.pi * hour / 24.0))
            feat["hour_cos"] = float(np.cos(2 * np.pi * hour / 24.0))
        rows.append(feat)
        labels.append(int(current[label_col]))
        meta_rows.append({
            "timestamp": current.get("timestamp", ""),
            "scenario_id": current.get("scenario_id", ""),
            "event_id": current.get("event_id", ""),
            "event_label": current.get("event_label", ""),
            "risk_type": current.get("risk_type", ""),
            "risk_level_int": int(current[label_col]),
        })
    return pd.DataFrame(rows).fillna(0), pd.Series(labels, name=label_col), pd.DataFrame(meta_rows)


def train_test_split_no_leakage(X: pd.DataFrame, y: pd.Series, meta: pd.DataFrame, config: B2Config):
    if "event_id" in meta.columns and meta["event_id"].nunique() > 1:
        groups = meta["event_id"].astype(str)
        splitter = GroupShuffleSplit(n_splits=1, test_size=config.test_size, random_state=config.random_state)
        train_idx, test_idx = next(splitter.split(X, y, groups=groups))
        return X.iloc[train_idx], X.iloc[test_idx], y.iloc[train_idx], y.iloc[test_idx], meta.iloc[train_idx], meta.iloc[test_idx]
    return train_test_split(X, y, meta, test_size=config.test_size, random_state=config.random_state, stratify=y if y.nunique() > 1 else None)


def train_models(X_train: pd.DataFrame, y_train: pd.Series, config: B2Config):
    models = {
        "RandomForest": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", RandomForestClassifier(n_estimators=300, min_samples_leaf=2, class_weight="balanced", random_state=config.random_state, n_jobs=-1)),
        ])
    }
    if HAS_XGBOOST:
        num_classes = int(y_train.nunique())
        objective = "binary:logistic" if num_classes <= 2 else "multi:softprob"
        params = dict(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.9, colsample_bytree=0.9, random_state=config.random_state, n_jobs=-1)
        if num_classes > 2:
            params["num_class"] = num_classes
        models["XGBoost"] = XGBClassifier(objective=objective, eval_metric="logloss" if num_classes <= 2 else "mlogloss", **params)
    trained = {}
    for name, model in models.items():
        model.fit(X_train, y_train)
        trained[name] = model
    return trained


def evaluate_predictions(name: str, y_true: pd.Series, y_pred: np.ndarray) -> Dict:
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    labels = sorted(list(set(y_true.tolist()) | set(y_pred.tolist())))
    precision_macro, recall_macro, f1_macro, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average="macro", zero_division=0)
    y_true_bin = (y_true > 0).astype(int)
    y_pred_bin = (y_pred > 0).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true_bin, y_pred_bin, labels=[0, 1]).ravel()
    abnormal_precision = tp / (tp + fp) if (tp + fp) else 0.0
    abnormal_recall = tp / (tp + fn) if (tp + fn) else 0.0
    abnormal_f1 = 2 * abnormal_precision * abnormal_recall / (abnormal_precision + abnormal_recall) if (abnormal_precision + abnormal_recall) else 0.0
    return {
        "model": name,
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision_macro": float(precision_macro),
        "recall_macro": float(recall_macro),
        "f1_macro": float(f1_macro),
        "abnormal_precision": float(abnormal_precision),
        "abnormal_recall": float(abnormal_recall),
        "abnormal_f1": float(abnormal_f1),
        "false_alarm_rate": float(fp / (fp + tn)) if (fp + tn) else 0.0,
        "miss_rate": float(fn / (tp + fn)) if (tp + fn) else 0.0,
        "confusion_matrix_multiclass": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        "classification_report": classification_report(y_true, y_pred, labels=labels, zero_division=0, output_dict=True),
    }


def risk_level_to_text(level: int) -> str:
    return {0: "normal", 1: "warning", 2: "critical"}.get(int(level), "unknown")


def unified_output_from_prediction(pred_int: int, risk_type: str, confidence: float, model_name: str = MODEL_NAME) -> Dict:
    risk_level = risk_level_to_text(pred_int)
    risk_type = risk_type if pred_int > 0 else "none"
    simple_output = {
        "final_route": "CLASSICAL_ML_FINAL",
        "risk_level": risk_level,
        "risk_type": risk_type,
        "confidence": float(confidence),
        "decision_summary": f"{model_name}: predicted {risk_level}/{risk_type}.",
        "recommended_action": "根据模型输出复核水温、盐度、pH、心率和事件记录。" if pred_int > 0 else "保持常规连续监测。",
    }
    return {**simple_output, "final_display_message": simple_output["decision_summary"], "simple_output_json": json.dumps(simple_output, ensure_ascii=False), "final_output_json": json.dumps({"model": model_name, **simple_output}, ensure_ascii=False)}


def save_outputs(output_dir: str, models: Dict, metrics: List[Dict], predictions: pd.DataFrame, x_columns: List[str]) -> None:
    os.makedirs(output_dir, exist_ok=True)
    with open(os.path.join(output_dir, "b2_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    predictions.to_csv(os.path.join(output_dir, "b2_predictions.csv"), index=False, encoding="utf-8-sig")
    with open(os.path.join(output_dir, "b2_feature_columns.json"), "w", encoding="utf-8") as f:
        json.dump(x_columns, f, ensure_ascii=False, indent=2)
    for name, model in models.items():
        joblib.dump(model, os.path.join(output_dir, f"{name}_model.joblib"))


def run_b2_pipeline(data_path: Optional[str], generate_synthetic: bool, output_dir: str, window_steps: int) -> None:
    config = B2Config(window_steps=window_steps, output_dir=output_dir)
    os.makedirs(output_dir, exist_ok=True)
    if generate_synthetic:
        df = generate_synthetic_oyster_dataset()
        df.to_csv(os.path.join(output_dir, "synthetic_oyster_dataset.csv"), index=False, encoding="utf-8-sig")
    else:
        if not data_path:
            raise ValueError("Please provide --data_path or use --generate_synthetic")
        df = pd.read_csv(data_path)
    if LABEL_COL not in df.columns:
        raise ValueError(f"Dataset must contain label column: {LABEL_COL}")
    X, y, meta = build_sliding_window_features(df, config=config, label_col=LABEL_COL)
    X_train, X_test, y_train, y_test, meta_train, meta_test = train_test_split_no_leakage(X, y, meta, config)
    models = train_models(X_train, y_train, config=config)
    metrics = []
    prediction_table = meta_test.reset_index(drop=True).copy()
    for name, model in models.items():
        y_pred = model.predict(X_test)
        metric = evaluate_predictions(name, y_test, y_pred)
        metrics.append(metric)
        prediction_table[f"{name}_pred_int"] = y_pred
        prediction_table[f"{name}_pred_level"] = [risk_level_to_text(v) for v in y_pred]
    save_outputs(output_dir, models, metrics, prediction_table, list(X.columns))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data_path", type=str, default=None)
    parser.add_argument("--generate_synthetic", action="store_true")
    parser.add_argument("--output_dir", type=str, default="b2_outputs")
    parser.add_argument("--window_steps", type=int, default=6)
    args = parser.parse_args()
    run_b2_pipeline(args.data_path, args.generate_synthetic, args.output_dir, args.window_steps)
