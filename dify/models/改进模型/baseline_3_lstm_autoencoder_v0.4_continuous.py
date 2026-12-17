from __future__ import annotations

import argparse
import json
import os
import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, precision_recall_fscore_support
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, Dataset

MODEL_NAME = "B3_LSTM_AE_v0.4_continuous"


@dataclass
class B3Config:
    window_steps: int = 6
    batch_size: int = 64
    epochs: int = 80
    learning_rate: float = 1e-3
    hidden_dim: int = 64
    latent_dim: int = 32
    num_layers: int = 1
    dropout: float = 0.0
    val_ratio: float = 0.2
    test_start_ratio: float = 0.75
    warning_quantile: float = 0.95
    critical_quantile: float = 0.995
    random_state: int = 42
    output_dir: str = "b3_outputs"


FEATURE_COLS = ["water_temp", "salinity", "ph_value", "oyster_heart_rate", "conductivity", "tds", "heart_rate_quality"]
OPTIONAL_WEATHER_COLS = ["air_temp", "relative_humidity", "precipitation_1h", "wind_angle", "pressure"]
LABEL_COL = "risk_level_int"


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def generate_synthetic_oyster_dataset(n_steps: int = 1400, interval_minutes: int = 10, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    timestamps = pd.date_range(start="2026-01-01 00:00:00", periods=n_steps, freq=f"{interval_minutes}min")
    hour = timestamps.hour + timestamps.minute / 60.0
    circadian = np.sin(2 * np.pi * hour / 24.0)
    salinity = 25.0 + rng.normal(0, 0.25, n_steps)
    conductivity = salinity * 1.65 + rng.normal(0, 0.35, n_steps)
    df = pd.DataFrame({
        "timestamp": timestamps,
        "water_temp": 25.0 + 0.7 * circadian + rng.normal(0, 0.20, n_steps),
        "salinity": salinity,
        "ph_value": 8.05 + rng.normal(0, 0.03, n_steps),
        "oyster_heart_rate": 32.0 + 2.5 * circadian + rng.normal(0, 1.8, n_steps),
        "conductivity": conductivity,
        "tds": conductivity * 640 + rng.normal(0, 70, n_steps),
        "heart_rate_quality": np.clip(0.88 + rng.normal(0, 0.04, n_steps), 0, 1),
        "air_temp": 26.0 + 1.4 * circadian + rng.normal(0, 0.3, n_steps),
        "relative_humidity": 82.0 - 4.0 * circadian + rng.normal(0, 1.5, n_steps),
        "precipitation_1h": np.zeros(n_steps),
        "wind_angle": 120.0 + rng.normal(0, 12.0, n_steps),
        "pressure": 1008.0 + rng.normal(0, 1.2, n_steps),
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
            df.loc[idx, "precipitation_1h"] = 5.0 + 5.0 * progress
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

    for event in [
        (180, 60, "S1_simulated_rain", "event_s1_1"),
        (360, 60, "S2_pH_shift", "event_s2_1"),
        (540, 70, "S3_temperature_shift", "event_s3_1"),
        (720, 35, "S4_sensor_fault", "event_s4_1"),
        (900, 75, "S5_compound_shift", "event_s5_1"),
        (1120, 60, "S2_pH_shift", "event_s2_2"),
    ]:
        inject_event(*event)
    for col, low, high in [
        ("water_temp", 0, 40), ("salinity", 0, 45), ("ph_value", 6.0, 9.5),
        ("oyster_heart_rate", 0, 140), ("conductivity", 0, 100), ("tds", 0, 100000), ("heart_rate_quality", 0, 1),
    ]:
        df[col] = df[col].clip(low, high)
    return df


def build_windows(df: pd.DataFrame, feature_cols: List[str], window_steps: int, label_col: str = LABEL_COL) -> Tuple[np.ndarray, np.ndarray, pd.DataFrame]:
    df = df.copy()
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
        df = df.sort_values("timestamp").reset_index(drop=True)
    missing = [c for c in feature_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Missing feature columns: {missing}")
    if label_col not in df.columns:
        raise ValueError(f"Missing label column: {label_col}")
    values = df[feature_cols].apply(pd.to_numeric, errors="coerce").interpolate().ffill().bfill().values
    labels = df[label_col].astype(int).values
    X_windows, y_windows, meta_rows = [], [], []
    for i in range(window_steps - 1, len(df)):
        X_windows.append(values[i - window_steps + 1:i + 1])
        y_windows.append(labels[i])
        current = df.iloc[i]
        meta_rows.append({
            "row_index": int(i),
            "timestamp": current.get("timestamp", ""),
            "scenario_id": current.get("scenario_id", ""),
            "event_id": current.get("event_id", ""),
            "event_label": current.get("event_label", ""),
            "risk_type": current.get("risk_type", ""),
            "true_risk_level_int": int(labels[i]),
        })
    return np.asarray(X_windows, dtype=np.float32), np.asarray(y_windows, dtype=int), pd.DataFrame(meta_rows)


def split_for_lstm_ae(X: np.ndarray, y: np.ndarray, meta: pd.DataFrame, config: B3Config):
    n = len(X)
    test_start = int(n * config.test_start_ratio)
    train_val_idx = np.arange(0, test_start)
    test_idx = np.arange(test_start, n)
    normal_idx = train_val_idx[y[train_val_idx] == 0]
    if len(normal_idx) < 20:
        raise ValueError(f"Not enough normal windows for LSTM-AE training: {len(normal_idx)}")
    rng = np.random.default_rng(config.random_state)
    rng.shuffle(normal_idx)
    val_size = max(1, int(len(normal_idx) * config.val_ratio))
    val_idx = normal_idx[:val_size]
    train_idx = normal_idx[val_size:]
    return X[train_idx], X[val_idx], X[test_idx], y[test_idx], meta.iloc[test_idx].reset_index(drop=True), train_idx, val_idx, test_idx


class WindowDataset(Dataset):
    def __init__(self, X: np.ndarray):
        self.X = torch.tensor(X, dtype=torch.float32)
    def __len__(self):
        return len(self.X)
    def __getitem__(self, idx):
        return self.X[idx]


class LSTMAutoencoder(nn.Module):
    def __init__(self, n_features: int, hidden_dim: int = 64, latent_dim: int = 32, num_layers: int = 1, dropout: float = 0.0):
        super().__init__()
        self.encoder = nn.LSTM(input_size=n_features, hidden_size=hidden_dim, num_layers=num_layers, batch_first=True, dropout=dropout if num_layers > 1 else 0.0)
        self.to_latent = nn.Linear(hidden_dim, latent_dim)
        self.from_latent = nn.Linear(latent_dim, hidden_dim)
        self.decoder = nn.LSTM(input_size=hidden_dim, hidden_size=hidden_dim, num_layers=num_layers, batch_first=True, dropout=dropout if num_layers > 1 else 0.0)
        self.output_layer = nn.Linear(hidden_dim, n_features)
    def forward(self, x):
        batch_size, seq_len, _ = x.size()
        _, (h_n, _) = self.encoder(x)
        z = self.to_latent(h_n[-1])
        decoder_input = self.from_latent(z).unsqueeze(1).repeat(1, seq_len, 1)
        decoded, _ = self.decoder(decoder_input)
        return self.output_layer(decoded)


def fit_scaler(X_train: np.ndarray) -> StandardScaler:
    scaler = StandardScaler()
    n_samples, seq_len, n_features = X_train.shape
    scaler.fit(X_train.reshape(-1, n_features))
    return scaler


def transform_windows(X: np.ndarray, scaler: StandardScaler) -> np.ndarray:
    n_samples, seq_len, n_features = X.shape
    return scaler.transform(X.reshape(-1, n_features)).reshape(n_samples, seq_len, n_features).astype(np.float32)


def train_lstm_ae(X_train: np.ndarray, X_val: np.ndarray, config: B3Config, device: torch.device) -> LSTMAutoencoder:
    model = LSTMAutoencoder(X_train.shape[-1], config.hidden_dim, config.latent_dim, config.num_layers, config.dropout).to(device)
    train_loader = DataLoader(WindowDataset(X_train), batch_size=config.batch_size, shuffle=True)
    val_loader = DataLoader(WindowDataset(X_val), batch_size=config.batch_size, shuffle=False)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    criterion = nn.MSELoss()
    best_val_loss, best_state, bad_epochs = float("inf"), None, 0
    for epoch in range(1, config.epochs + 1):
        model.train()
        for batch in train_loader:
            batch = batch.to(device)
            optimizer.zero_grad()
            loss = criterion(model(batch), batch)
            loss.backward()
            optimizer.step()
        model.eval()
        val_losses = []
        with torch.no_grad():
            for batch in val_loader:
                batch = batch.to(device)
                val_losses.append(criterion(model(batch), batch).item())
        val_loss = float(np.mean(val_losses)) if val_losses else 0.0
        if val_loss < best_val_loss:
            best_val_loss, best_state, bad_epochs = val_loss, model.state_dict(), 0
        else:
            bad_epochs += 1
        if bad_epochs >= 10:
            break
    if best_state is not None:
        model.load_state_dict(best_state)
    return model


def compute_reconstruction_errors(model: LSTMAutoencoder, X: np.ndarray, device: torch.device, batch_size: int = 128) -> np.ndarray:
    loader = DataLoader(WindowDataset(X), batch_size=batch_size, shuffle=False)
    errors = []
    model.eval()
    with torch.no_grad():
        for batch in loader:
            batch = batch.to(device)
            recon = model(batch)
            errors.extend(torch.mean((recon - batch) ** 2, dim=(1, 2)).cpu().numpy().tolist())
    return np.asarray(errors, dtype=float)


def determine_thresholds(val_errors: np.ndarray, config: B3Config) -> Tuple[float, float]:
    warning_th = float(np.quantile(val_errors, config.warning_quantile))
    critical_th = float(np.quantile(val_errors, config.critical_quantile))
    if critical_th <= warning_th:
        critical_th = warning_th * 1.5
    return warning_th, critical_th


def predict_from_errors(errors: np.ndarray, warning_th: float, critical_th: float) -> np.ndarray:
    pred = np.zeros(len(errors), dtype=int)
    pred[errors > warning_th] = 1
    pred[errors > critical_th] = 2
    return pred


def risk_level_to_text(level: int) -> str:
    return {0: "normal", 1: "warning", 2: "critical"}.get(int(level), "unknown")


def evaluate_b3(y_true: np.ndarray, y_pred: np.ndarray) -> Dict:
    labels = sorted(list(set(y_true.tolist()) | set(y_pred.tolist())))
    precision_macro, recall_macro, f1_macro, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average="macro", zero_division=0)
    y_true_bin = (y_true > 0).astype(int)
    y_pred_bin = (y_pred > 0).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true_bin, y_pred_bin, labels=[0, 1]).ravel()
    abnormal_precision = tp / (tp + fp) if (tp + fp) else 0.0
    abnormal_recall = tp / (tp + fn) if (tp + fn) else 0.0
    abnormal_f1 = 2 * abnormal_precision * abnormal_recall / (abnormal_precision + abnormal_recall) if (abnormal_precision + abnormal_recall) else 0.0
    return {
        "model": MODEL_NAME,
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


def unified_output_from_prediction(pred_int: int, score: float, warning_th: float, critical_th: float) -> Dict:
    risk_level = risk_level_to_text(pred_int)
    risk_type = "temporal_anomaly" if pred_int > 0 else "none"
    confidence = min(1.0, float(score / critical_th)) if critical_th > 0 else 0.0
    simple_output = {
        "final_route": "LSTM_AE_FINAL",
        "risk_level": risk_level,
        "risk_type": "water_quality_shift" if risk_type == "temporal_anomaly" else "none",
        "confidence": confidence,
        "decision_summary": f"{MODEL_NAME}: reconstruction score={score:.6f}, warning_th={warning_th:.6f}, critical_th={critical_th:.6f}.",
        "recommended_action": "复核水温、盐度、pH、心率的连续变化。" if pred_int > 0 else "保持常规连续监测。",
    }
    return {**simple_output, "final_display_message": simple_output["decision_summary"], "simple_output_json": json.dumps(simple_output, ensure_ascii=False), "final_output_json": json.dumps({"model": MODEL_NAME, **simple_output}, ensure_ascii=False)}


def save_outputs(output_dir: str, model: LSTMAutoencoder, scaler: StandardScaler, metrics: Dict, predictions: pd.DataFrame, feature_cols: List[str], thresholds: Dict) -> None:
    os.makedirs(output_dir, exist_ok=True)
    with open(os.path.join(output_dir, "b3_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    with open(os.path.join(output_dir, "b3_thresholds.json"), "w", encoding="utf-8") as f:
        json.dump(thresholds, f, ensure_ascii=False, indent=2)
    with open(os.path.join(output_dir, "b3_feature_columns.json"), "w", encoding="utf-8") as f:
        json.dump(feature_cols, f, ensure_ascii=False, indent=2)
    predictions.to_csv(os.path.join(output_dir, "b3_predictions.csv"), index=False, encoding="utf-8-sig")
    torch.save(model.state_dict(), os.path.join(output_dir, "B3_LSTM_AE_model.pt"))
    joblib.dump(scaler, os.path.join(output_dir, "B3_scaler.joblib"))


def run_b3_pipeline(data_path: Optional[str], generate_synthetic: bool, output_dir: str, window_steps: int, epochs: int, use_weather: bool) -> None:
    config = B3Config(window_steps=window_steps, epochs=epochs, output_dir=output_dir)
    set_seed(config.random_state)
    os.makedirs(output_dir, exist_ok=True)
    if generate_synthetic:
        df = generate_synthetic_oyster_dataset()
        df.to_csv(os.path.join(output_dir, "synthetic_oyster_dataset.csv"), index=False, encoding="utf-8-sig")
    else:
        if not data_path:
            raise ValueError("Please provide --data_path or use --generate_synthetic.")
        df = pd.read_csv(data_path)
    feature_cols = FEATURE_COLS.copy()
    if use_weather:
        feature_cols.extend([col for col in OPTIONAL_WEATHER_COLS if col in df.columns])
    X, y, meta = build_windows(df, feature_cols, config.window_steps, LABEL_COL)
    X_train, X_val, X_test, y_test, meta_test, *_ = split_for_lstm_ae(X, y, meta, config)
    scaler = fit_scaler(X_train)
    X_train_s, X_val_s, X_test_s = transform_windows(X_train, scaler), transform_windows(X_val, scaler), transform_windows(X_test, scaler)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = train_lstm_ae(X_train_s, X_val_s, config, device)
    val_errors = compute_reconstruction_errors(model, X_val_s, device, config.batch_size)
    test_errors = compute_reconstruction_errors(model, X_test_s, device, config.batch_size)
    warning_th, critical_th = determine_thresholds(val_errors, config)
    y_pred = predict_from_errors(test_errors, warning_th, critical_th)
    metrics = evaluate_b3(y_test, y_pred)
    prediction_table = meta_test.copy()
    prediction_table["true_risk_level_int"] = y_test
    prediction_table["true_risk_level"] = [risk_level_to_text(v) for v in y_test]
    prediction_table["b3_anomaly_score"] = test_errors
    prediction_table["b3_pred_int"] = y_pred
    prediction_table["b3_pred_level"] = [risk_level_to_text(v) for v in y_pred]
    thresholds = {"warning_threshold": warning_th, "critical_threshold": critical_th, "threshold_source": "normal validation reconstruction errors"}
    save_outputs(output_dir, model, scaler, metrics, prediction_table, feature_cols, thresholds)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data_path", type=str, default=None)
    parser.add_argument("--generate_synthetic", action="store_true")
    parser.add_argument("--output_dir", type=str, default="b3_outputs")
    parser.add_argument("--window_steps", type=int, default=6)
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--use_weather", action="store_true")
    args = parser.parse_args()
    run_b3_pipeline(args.data_path, args.generate_synthetic, args.output_dir, args.window_steps, args.epochs, args.use_weather)
