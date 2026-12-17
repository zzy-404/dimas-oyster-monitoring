import argparse
import json
import os
import random
from dataclasses import dataclass
from typing import List, Optional, Tuple, Dict

import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import (
    accuracy_score,
    precision_recall_fscore_support,
    confusion_matrix,
    classification_report,
)
from sklearn.preprocessing import StandardScaler
from torch.utils.data import Dataset, DataLoader


# =========================
# Configuration
# =========================

@dataclass
class B3Config:
    window_steps: int = 6          # 10 min interval × 6 = 1 hour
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


FEATURE_COLS = [
    "water_temp",
    "dissolved_oxygen",
    "salinity",
    "ph_value",
    "oyster_heart_rate",
]

OPTIONAL_WEATHER_COLS = [
    "air_temp",
    "relative_humidity",
    "precipitation_1h",
    "wind_angle",
    "pressure",
]

LABEL_COL = "risk_level_int"


# =========================
# Reproducibility
# =========================

def set_seed(seed: int):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


# =========================
# Synthetic dataset generator
# =========================

def generate_synthetic_oyster_dataset(
    n_steps: int = 1400,
    interval_minutes: int = 10,
    seed: int = 42,
) -> pd.DataFrame:
    """
    仅用于软件调试和预实验。
    正式论文主结果不应只依赖合成数据。
    """
    rng = np.random.default_rng(seed)

    timestamps = pd.date_range(
        start="2026-01-01 00:00:00",
        periods=n_steps,
        freq=f"{interval_minutes}min",
    )

    hour = timestamps.hour + timestamps.minute / 60.0
    circadian = np.sin(2 * np.pi * hour / 24.0)

    df = pd.DataFrame({
        "timestamp": timestamps,
        "water_temp": 25.0 + 0.7 * circadian + rng.normal(0, 0.20, n_steps),
        "dissolved_oxygen": 6.6 - 0.3 * circadian + rng.normal(0, 0.15, n_steps),
        "salinity": 25.0 + rng.normal(0, 0.25, n_steps),
        "ph_value": 8.05 + rng.normal(0, 0.03, n_steps),
        "oyster_heart_rate": 32.0 + 2.5 * circadian + rng.normal(0, 1.8, n_steps),
        "air_temp": 26.0 + 1.4 * circadian + rng.normal(0, 0.3, n_steps),
        "relative_humidity": 82.0 - 4.0 * circadian + rng.normal(0, 1.5, n_steps),
        "precipitation_1h": np.zeros(n_steps),
        "wind_angle": 120.0 + rng.normal(0, 12.0, n_steps),
        "pressure": 1008.0 + rng.normal(0, 1.2, n_steps),
        "scenario_id": "S0_baseline",
        "event_id": "event_0",
        "risk_type": "none",
        "risk_level_int": 0,
    })

    def inject_event(start: int, length: int, scenario: str, event_id: str):
        end = min(start + length, n_steps)
        idx = np.arange(start, end)
        progress = np.linspace(0, 1, len(idx))

        df.loc[idx, "scenario_id"] = scenario
        df.loc[idx, "event_id"] = event_id

        if scenario == "S1_weather_salinity_drop":
            df.loc[idx, "precipitation_1h"] = 5.0 + 5.0 * progress
            df.loc[idx, "salinity"] -= 8.0 * progress
            df.loc[idx, "oyster_heart_rate"] += 10.0 * progress
            df.loc[idx, "risk_type"] = "salinity_drop"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.65, 2, 1)

        elif scenario == "S2_localized_acidification":
            df.loc[idx, "precipitation_1h"] = 0.0
            df.loc[idx, "ph_value"] -= 0.75 * progress
            df.loc[idx, "oyster_heart_rate"] += 16.0 * progress
            df.loc[idx, "risk_type"] = "acidification"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.70, 2, 1)

        elif scenario == "S3_hypoxia":
            df.loc[idx, "dissolved_oxygen"] -= 4.2 * progress
            hr_response = np.where(
                progress < 0.7,
                18.0 * progress,
                12.0 - 8.0 * (progress - 0.7)
            )
            df.loc[idx, "oyster_heart_rate"] += hr_response
            df.loc[idx, "risk_type"] = "hypoxia"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.60, 2, 1)

        elif scenario == "S4_sensor_fault":
            # 传感器故障也是时间序列异常，但 B3 不能识别其原因。
            df.loc[idx, "dissolved_oxygen"] = np.where(
                np.arange(len(idx)) % 2 == 0,
                0.2,
                11.5
            )
            df.loc[idx, "risk_type"] = "sensor_fault"
            df.loc[idx, "risk_level_int"] = 1

        elif scenario == "S5_compound_stress":
            df.loc[idx, "water_temp"] += 5.0 * progress
            df.loc[idx, "dissolved_oxygen"] -= 3.4 * progress
            df.loc[idx, "salinity"] -= 5.0 * progress
            df.loc[idx, "oyster_heart_rate"] += 20.0 * progress
            df.loc[idx, "risk_type"] = "compound"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.55, 2, 1)

    events = [
        (180, 60, "S1_weather_salinity_drop", "event_s1_1"),
        (360, 60, "S2_localized_acidification", "event_s2_1"),
        (540, 70, "S3_hypoxia", "event_s3_1"),
        (720, 35, "S4_sensor_fault", "event_s4_1"),
        (900, 75, "S5_compound_stress", "event_s5_1"),
        (1120, 60, "S2_localized_acidification", "event_s2_2"),
    ]

    for event in events:
        inject_event(*event)

    df["dissolved_oxygen"] = df["dissolved_oxygen"].clip(0, 14)
    df["salinity"] = df["salinity"].clip(0, 45)
    df["ph_value"] = df["ph_value"].clip(6.0, 9.5)
    df["oyster_heart_rate"] = df["oyster_heart_rate"].clip(0, 120)

    return df


# =========================
# Window creation
# =========================

def build_windows(
    df: pd.DataFrame,
    feature_cols: List[str],
    window_steps: int,
    label_col: str = LABEL_COL,
) -> Tuple[np.ndarray, np.ndarray, pd.DataFrame]:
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

    X_windows = []
    y_windows = []
    meta_rows = []

    for i in range(window_steps - 1, len(df)):
        window = values[i - window_steps + 1:i + 1]
        # 当前时刻标签作为窗口标签
        y = labels[i]

        X_windows.append(window)
        y_windows.append(y)

        current = df.iloc[i]
        meta_rows.append({
            "row_index": int(i),
            "timestamp": current.get("timestamp", ""),
            "scenario_id": current.get("scenario_id", ""),
            "event_id": current.get("event_id", ""),
            "risk_type": current.get("risk_type", ""),
            "true_risk_level_int": int(y),
        })

    X = np.asarray(X_windows, dtype=np.float32)
    y = np.asarray(y_windows, dtype=int)
    meta = pd.DataFrame(meta_rows)

    return X, y, meta


def split_for_lstm_ae(
    X: np.ndarray,
    y: np.ndarray,
    meta: pd.DataFrame,
    config: B3Config,
):
    """
    半监督异常检测：
    - 训练集只用正常窗口 y=0
    - 验证阈值也只用正常窗口 y=0
    - 测试集包含正常与异常
    """
    n = len(X)
    test_start = int(n * config.test_start_ratio)

    train_val_idx = np.arange(0, test_start)
    test_idx = np.arange(test_start, n)

    normal_idx = train_val_idx[y[train_val_idx] == 0]

    if len(normal_idx) < 20:
        raise ValueError(
            f"Not enough normal windows for LSTM-AE training: {len(normal_idx)}. "
            "Please collect more S0 baseline data or use synthetic data for testing."
        )

    rng = np.random.default_rng(config.random_state)
    rng.shuffle(normal_idx)

    val_size = max(1, int(len(normal_idx) * config.val_ratio))
    val_idx = normal_idx[:val_size]
    train_idx = normal_idx[val_size:]

    return (
        X[train_idx],
        X[val_idx],
        X[test_idx],
        y[test_idx],
        meta.iloc[test_idx].reset_index(drop=True),
        train_idx,
        val_idx,
        test_idx,
    )


# =========================
# Dataset
# =========================

class WindowDataset(Dataset):
    def __init__(self, X: np.ndarray):
        self.X = torch.tensor(X, dtype=torch.float32)

    def __len__(self):
        return len(self.X)

    def __getitem__(self, idx):
        return self.X[idx]


# =========================
# LSTM Autoencoder
# =========================

class LSTMAutoencoder(nn.Module):
    def __init__(
        self,
        n_features: int,
        hidden_dim: int = 64,
        latent_dim: int = 32,
        num_layers: int = 1,
        dropout: float = 0.0,
    ):
        super().__init__()

        self.n_features = n_features
        self.hidden_dim = hidden_dim
        self.latent_dim = latent_dim
        self.num_layers = num_layers

        self.encoder = nn.LSTM(
            input_size=n_features,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )

        self.to_latent = nn.Linear(hidden_dim, latent_dim)
        self.from_latent = nn.Linear(latent_dim, hidden_dim)

        self.decoder = nn.LSTM(
            input_size=hidden_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )

        self.output_layer = nn.Linear(hidden_dim, n_features)

    def forward(self, x):
        # x: [batch, seq_len, n_features]
        batch_size, seq_len, _ = x.size()

        _, (h_n, _) = self.encoder(x)

        # 最后一层 hidden state
        h_last = h_n[-1]  # [batch, hidden_dim]

        z = self.to_latent(h_last)
        decoded_init = self.from_latent(z)

        # 将 latent 表示重复 seq_len 次作为 decoder 输入
        decoder_input = decoded_init.unsqueeze(1).repeat(1, seq_len, 1)

        decoded, _ = self.decoder(decoder_input)
        out = self.output_layer(decoded)

        return out


# =========================
# Training and inference
# =========================

def fit_scaler(X_train: np.ndarray) -> StandardScaler:
    scaler = StandardScaler()
    n_samples, seq_len, n_features = X_train.shape
    scaler.fit(X_train.reshape(-1, n_features))
    return scaler


def transform_windows(X: np.ndarray, scaler: StandardScaler) -> np.ndarray:
    n_samples, seq_len, n_features = X.shape
    X_scaled = scaler.transform(X.reshape(-1, n_features))
    return X_scaled.reshape(n_samples, seq_len, n_features).astype(np.float32)


def train_lstm_ae(
    X_train: np.ndarray,
    X_val: np.ndarray,
    config: B3Config,
    device: torch.device,
) -> LSTMAutoencoder:
    n_features = X_train.shape[-1]

    model = LSTMAutoencoder(
        n_features=n_features,
        hidden_dim=config.hidden_dim,
        latent_dim=config.latent_dim,
        num_layers=config.num_layers,
        dropout=config.dropout,
    ).to(device)

    train_loader = DataLoader(
        WindowDataset(X_train),
        batch_size=config.batch_size,
        shuffle=True,
    )

    val_loader = DataLoader(
        WindowDataset(X_val),
        batch_size=config.batch_size,
        shuffle=False,
    )

    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    criterion = nn.MSELoss()

    best_val_loss = float("inf")
    best_state = None
    patience = 10
    bad_epochs = 0

    for epoch in range(1, config.epochs + 1):
        model.train()
        train_losses = []

        for batch in train_loader:
            batch = batch.to(device)

            optimizer.zero_grad()
            recon = model(batch)
            loss = criterion(recon, batch)
            loss.backward()
            optimizer.step()

            train_losses.append(loss.item())

        model.eval()
        val_losses = []

        with torch.no_grad():
            for batch in val_loader:
                batch = batch.to(device)
                recon = model(batch)
                loss = criterion(recon, batch)
                val_losses.append(loss.item())

        train_loss = float(np.mean(train_losses)) if train_losses else 0.0
        val_loss = float(np.mean(val_losses)) if val_losses else 0.0

        print(f"Epoch {epoch:03d} | train_loss={train_loss:.6f} | val_loss={val_loss:.6f}")

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_state = model.state_dict()
            bad_epochs = 0
        else:
            bad_epochs += 1

        if bad_epochs >= patience:
            print(f"[INFO] Early stopping at epoch {epoch}.")
            break

    if best_state is not None:
        model.load_state_dict(best_state)

    return model


def compute_reconstruction_errors(
    model: LSTMAutoencoder,
    X: np.ndarray,
    device: torch.device,
    batch_size: int = 128,
) -> np.ndarray:
    loader = DataLoader(
        WindowDataset(X),
        batch_size=batch_size,
        shuffle=False,
    )

    errors = []

    model.eval()

    with torch.no_grad():
        for batch in loader:
            batch = batch.to(device)
            recon = model(batch)

            # 每个窗口的平均重构误差
            err = torch.mean((recon - batch) ** 2, dim=(1, 2))
            errors.extend(err.cpu().numpy().tolist())

    return np.asarray(errors, dtype=float)


def determine_thresholds(
    val_errors: np.ndarray,
    config: B3Config,
) -> Tuple[float, float]:
    if len(val_errors) == 0:
        raise ValueError("Validation errors are empty.")

    warning_th = float(np.quantile(val_errors, config.warning_quantile))
    critical_th = float(np.quantile(val_errors, config.critical_quantile))

    # 如果验证集太小导致两个阈值几乎一样，做一个最小间隔保护
    if critical_th <= warning_th:
        critical_th = warning_th * 1.5

    return warning_th, critical_th


def predict_from_errors(
    errors: np.ndarray,
    warning_th: float,
    critical_th: float,
) -> np.ndarray:
    pred = np.zeros(len(errors), dtype=int)
    pred[errors > warning_th] = 1
    pred[errors > critical_th] = 2
    return pred


# =========================
# Evaluation
# =========================

def risk_level_to_text(level: int) -> str:
    return {
        0: "normal",
        1: "warning",
        2: "critical",
    }.get(int(level), "unknown")


def evaluate_b3(
    y_true: np.ndarray,
    y_pred: np.ndarray,
) -> Dict:
    labels = sorted(list(set(y_true.tolist()) | set(y_pred.tolist())))

    precision_macro, recall_macro, f1_macro, _ = precision_recall_fscore_support(
        y_true,
        y_pred,
        labels=labels,
        average="macro",
        zero_division=0,
    )

    precision_weighted, recall_weighted, f1_weighted, _ = precision_recall_fscore_support(
        y_true,
        y_pred,
        labels=labels,
        average="weighted",
        zero_division=0,
    )

    # 二分类视角：正常 vs 异常
    y_true_bin = (y_true > 0).astype(int)
    y_pred_bin = (y_pred > 0).astype(int)

    tn, fp, fn, tp = confusion_matrix(
        y_true_bin,
        y_pred_bin,
        labels=[0, 1],
    ).ravel()

    abnormal_precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    abnormal_recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    abnormal_f1 = (
        2 * abnormal_precision * abnormal_recall / (abnormal_precision + abnormal_recall)
        if (abnormal_precision + abnormal_recall) > 0
        else 0.0
    )

    false_alarm_rate = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    miss_rate = fn / (tp + fn) if (tp + fn) > 0 else 0.0

    return {
        "model": "B3_LSTM_AE",
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision_macro": float(precision_macro),
        "recall_macro": float(recall_macro),
        "f1_macro": float(f1_macro),
        "precision_weighted": float(precision_weighted),
        "recall_weighted": float(recall_weighted),
        "f1_weighted": float(f1_weighted),
        "abnormal_precision": float(abnormal_precision),
        "abnormal_recall": float(abnormal_recall),
        "abnormal_f1": float(abnormal_f1),
        "false_alarm_rate": float(false_alarm_rate),
        "miss_rate": float(miss_rate),
        "confusion_matrix_multiclass": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        "classification_report": classification_report(
            y_true,
            y_pred,
            labels=labels,
            zero_division=0,
            output_dict=True,
        ),
    }


def save_outputs(
    output_dir: str,
    model: LSTMAutoencoder,
    scaler: StandardScaler,
    metrics: Dict,
    predictions: pd.DataFrame,
    feature_cols: List[str],
    thresholds: Dict,
):
    os.makedirs(output_dir, exist_ok=True)

    with open(os.path.join(output_dir, "b3_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    with open(os.path.join(output_dir, "b3_thresholds.json"), "w", encoding="utf-8") as f:
        json.dump(thresholds, f, ensure_ascii=False, indent=2)

    with open(os.path.join(output_dir, "b3_feature_columns.json"), "w", encoding="utf-8") as f:
        json.dump(feature_cols, f, ensure_ascii=False, indent=2)

    predictions.to_csv(
        os.path.join(output_dir, "b3_predictions.csv"),
        index=False,
        encoding="utf-8-sig",
    )

    torch.save(
        model.state_dict(),
        os.path.join(output_dir, "B3_LSTM_AE_model.pt"),
    )

    joblib.dump(
        scaler,
        os.path.join(output_dir, "B3_scaler.joblib"),
    )


# =========================
# Main pipeline
# =========================

def run_b3_pipeline(
    data_path: Optional[str],
    generate_synthetic: bool,
    output_dir: str,
    window_steps: int,
    epochs: int,
    use_weather: bool,
):
    config = B3Config(
        window_steps=window_steps,
        epochs=epochs,
        output_dir=output_dir,
    )

    set_seed(config.random_state)
    os.makedirs(output_dir, exist_ok=True)

    if generate_synthetic:
        df = generate_synthetic_oyster_dataset()
        synthetic_path = os.path.join(output_dir, "synthetic_oyster_dataset.csv")
        df.to_csv(synthetic_path, index=False, encoding="utf-8-sig")
        print(f"[INFO] Synthetic dataset saved to: {synthetic_path}")
    else:
        if not data_path:
            raise ValueError("Please provide --data_path or use --generate_synthetic.")
        df = pd.read_csv(data_path)

    if LABEL_COL not in df.columns:
        raise ValueError(f"Dataset must contain label column: {LABEL_COL}")

    feature_cols = FEATURE_COLS.copy()

    if use_weather:
        for col in OPTIONAL_WEATHER_COLS:
            if col in df.columns:
                feature_cols.append(col)

    X, y, meta = build_windows(
        df=df,
        feature_cols=feature_cols,
        window_steps=config.window_steps,
        label_col=LABEL_COL,
    )

    X_train, X_val, X_test, y_test, meta_test, train_idx, val_idx, test_idx = split_for_lstm_ae(
        X, y, meta, config=config
    )

    print(f"[INFO] Total windows: {len(X)}")
    print(f"[INFO] Train normal windows: {len(X_train)}")
    print(f"[INFO] Val normal windows: {len(X_val)}")
    print(f"[INFO] Test windows: {len(X_test)}")
    print(f"[INFO] Feature columns: {feature_cols}")
    print(f"[INFO] Test label distribution: {dict(pd.Series(y_test).value_counts().sort_index())}")

    scaler = fit_scaler(X_train)

    X_train_s = transform_windows(X_train, scaler)
    X_val_s = transform_windows(X_val, scaler)
    X_test_s = transform_windows(X_test, scaler)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[INFO] Device: {device}")

    model = train_lstm_ae(
        X_train=X_train_s,
        X_val=X_val_s,
        config=config,
        device=device,
    )

    val_errors = compute_reconstruction_errors(
        model=model,
        X=X_val_s,
        device=device,
        batch_size=config.batch_size,
    )

    test_errors = compute_reconstruction_errors(
        model=model,
        X=X_test_s,
        device=device,
        batch_size=config.batch_size,
    )

    warning_th, critical_th = determine_thresholds(
        val_errors=val_errors,
        config=config,
    )

    y_pred = predict_from_errors(
        errors=test_errors,
        warning_th=warning_th,
        critical_th=critical_th,
    )

    metrics = evaluate_b3(
        y_true=y_test,
        y_pred=y_pred,
    )

    thresholds = {
        "warning_threshold": warning_th,
        "critical_threshold": critical_th,
        "warning_quantile": config.warning_quantile,
        "critical_quantile": config.critical_quantile,
        "threshold_source": "normal validation reconstruction errors",
    }

    prediction_table = meta_test.copy()
    prediction_table["true_risk_level_int"] = y_test
    prediction_table["true_risk_level"] = [risk_level_to_text(v) for v in y_test]
    prediction_table["b3_anomaly_score"] = test_errors
    prediction_table["b3_pred_int"] = y_pred
    prediction_table["b3_pred_level"] = [risk_level_to_text(v) for v in y_pred]
    prediction_table["b3_pred_risk_type"] = np.where(
        y_pred > 0,
        "temporal_anomaly",
        "none"
    )

    print("\n" + "=" * 60)
    print("[B3 LSTM-AE Results]")
    print(f"Warning threshold:  {warning_th:.8f}")
    print(f"Critical threshold: {critical_th:.8f}")
    print(f"Accuracy:           {metrics['accuracy']:.4f}")
    print(f"F1 Macro:           {metrics['f1_macro']:.4f}")
    print(f"Abnormal Recall:    {metrics['abnormal_recall']:.4f}")
    print(f"Abnormal F1:        {metrics['abnormal_f1']:.4f}")
    print(f"False Alarm Rate:   {metrics['false_alarm_rate']:.4f}")
    print(f"Miss Rate:          {metrics['miss_rate']:.4f}")

    save_outputs(
        output_dir=output_dir,
        model=model,
        scaler=scaler,
        metrics=metrics,
        predictions=prediction_table,
        feature_cols=feature_cols,
        thresholds=thresholds,
    )

    print(f"\n[INFO] Outputs saved to: {output_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--data_path",
        type=str,
        default=None,
        help="Path to real or prepared oyster CSV dataset.",
    )

    parser.add_argument(
        "--generate_synthetic",
        action="store_true",
        help="Generate a synthetic dataset for workflow testing.",
    )

    parser.add_argument(
        "--output_dir",
        type=str,
        default="b3_outputs",
        help="Directory to save B3 outputs.",
    )

    parser.add_argument(
        "--window_steps",
        type=int,
        default=6,
        help="Sliding window length. If sampling interval is 10 min, 6 means 1 hour.",
    )

    parser.add_argument(
        "--epochs",
        type=int,
        default=80,
        help="Maximum training epochs.",
    )

    parser.add_argument(
        "--use_weather",
        action="store_true",
        help="Include available weather variables as input features.",
    )

    args = parser.parse_args()

    run_b3_pipeline(
        data_path=args.data_path,
        generate_synthetic=args.generate_synthetic,
        output_dir=args.output_dir,
        window_steps=args.window_steps,
        epochs=args.epochs,
        use_weather=args.use_weather,
    )