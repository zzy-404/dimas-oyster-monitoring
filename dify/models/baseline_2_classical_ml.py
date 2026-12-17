import argparse
import json
import os
import warnings
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional

import joblib
import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    precision_recall_fscore_support,
    confusion_matrix,
    classification_report,
)
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline

warnings.filterwarnings("ignore")

try:
    from xgboost import XGBClassifier
    HAS_XGBOOST = True
except Exception:
    HAS_XGBOOST = False


# =========================
# Configuration
# =========================

@dataclass
class B2Config:
    window_steps: int = 6          # 10 min interval × 6 = 1 hour window
    test_size: float = 0.25
    random_state: int = 42
    output_dir: str = "b2_outputs"


SENSOR_COLS = [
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
# Synthetic dataset generator
# =========================

def generate_synthetic_oyster_dataset(
    n_steps: int = 1200,
    interval_minutes: int = 10,
    seed: int = 42,
) -> pd.DataFrame:
    """
    用于软件调试和预实验的合成数据生成器。

    注意：
    1. 这不是替代真实实验数据；
    2. 正式论文中必须说明合成数据生成规则；
    3. 最终 SCI 实验应优先使用真实水槽传感器和牡蛎心率数据。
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
        "water_temp": 25.0 + 0.8 * circadian + rng.normal(0, 0.25, n_steps),
        "dissolved_oxygen": 6.5 - 0.3 * circadian + rng.normal(0, 0.20, n_steps),
        "salinity": 25.0 + rng.normal(0, 0.35, n_steps),
        "ph_value": 8.05 + rng.normal(0, 0.04, n_steps),
        "oyster_heart_rate": 32.0 + 3.0 * circadian + rng.normal(0, 2.0, n_steps),
        "air_temp": 26.0 + 1.5 * circadian + rng.normal(0, 0.4, n_steps),
        "relative_humidity": 82.0 - 5.0 * circadian + rng.normal(0, 2.0, n_steps),
        "precipitation_1h": np.zeros(n_steps),
        "wind_angle": 120.0 + rng.normal(0, 15.0, n_steps),
        "pressure": 1008.0 + rng.normal(0, 1.5, n_steps),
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
            # 模拟强降雨/淡水输入背景下的盐度下降
            df.loc[idx, "precipitation_1h"] = 4.0 + 6.0 * progress
            df.loc[idx, "salinity"] -= 8.0 * progress
            df.loc[idx, "oyster_heart_rate"] += 10.0 * progress
            df.loc[idx, "risk_type"] = "salinity_drop"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.65, 2, 1)

        elif scenario == "S2_localized_acidification":
            # 晴朗无雨，但 pH 下降，心率升高
            df.loc[idx, "precipitation_1h"] = 0.0
            df.loc[idx, "ph_value"] -= 0.75 * progress
            df.loc[idx, "oyster_heart_rate"] += 16.0 * progress
            df.loc[idx, "risk_type"] = "acidification"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.70, 2, 1)

        elif scenario == "S3_hypoxia":
            # DO 梯度下降，心率升高后可能下降
            df.loc[idx, "dissolved_oxygen"] -= 4.2 * progress
            hr_response = np.where(progress < 0.7, 18.0 * progress, 12.0 - 10.0 * (progress - 0.7))
            df.loc[idx, "oyster_heart_rate"] += hr_response
            df.loc[idx, "risk_type"] = "hypoxia"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.60, 2, 1)

        elif scenario == "S4_sensor_fault":
            # 传感器单点/短时异常：真实环境风险标签仍为 0
            fault_var = "dissolved_oxygen"
            df.loc[idx, fault_var] = np.where(
                np.arange(len(idx)) % 2 == 0,
                0.2,
                11.5
            )
            df.loc[idx, "risk_type"] = "sensor_fault"
            df.loc[idx, "risk_level_int"] = 0

        elif scenario == "S5_compound_stress":
            # 温度升高 + DO 下降 + 盐度波动 + 心率升高
            df.loc[idx, "water_temp"] += 5.0 * progress
            df.loc[idx, "dissolved_oxygen"] -= 3.4 * progress
            df.loc[idx, "salinity"] -= 5.0 * progress
            df.loc[idx, "oyster_heart_rate"] += 20.0 * progress
            df.loc[idx, "risk_type"] = "compound"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.55, 2, 1)

    # 注入多个事件，分散在时间序列中
    events = [
        (120, 60, "S1_weather_salinity_drop", "event_s1_1"),
        (280, 55, "S2_localized_acidification", "event_s2_1"),
        (450, 65, "S3_hypoxia", "event_s3_1"),
        (620, 30, "S4_sensor_fault", "event_s4_1"),
        (760, 70, "S5_compound_stress", "event_s5_1"),
        (950, 55, "S2_localized_acidification", "event_s2_2"),
    ]

    for event in events:
        inject_event(*event)

    # 防止不合理值
    df["dissolved_oxygen"] = df["dissolved_oxygen"].clip(0, 14)
    df["salinity"] = df["salinity"].clip(0, 45)
    df["ph_value"] = df["ph_value"].clip(6.0, 9.5)
    df["oyster_heart_rate"] = df["oyster_heart_rate"].clip(0, 120)

    return df


# =========================
# Feature engineering
# =========================

def slope_of_series(values: np.ndarray) -> float:
    values = np.asarray(values, dtype=float)
    if len(values) < 2 or np.all(np.isnan(values)):
        return 0.0

    x = np.arange(len(values))
    mask = ~np.isnan(values)

    if mask.sum() < 2:
        return 0.0

    x = x[mask]
    y = values[mask]

    try:
        return float(np.polyfit(x, y, 1)[0])
    except Exception:
        return 0.0


def build_sliding_window_features(
    df: pd.DataFrame,
    config: B2Config,
    label_col: str = LABEL_COL,
) -> Tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """
    只使用当前时刻及过去窗口数据，不使用未来数据，避免数据泄露。
    """
    df = df.copy()

    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
        df = df.sort_values("timestamp").reset_index(drop=True)

    feature_cols = []
    for col in SENSOR_COLS + OPTIONAL_WEATHER_COLS:
        if col in df.columns:
            feature_cols.append(col)

    rows = []
    labels = []
    meta_rows = []

    w = config.window_steps

    for i in range(w - 1, len(df)):
        window = df.iloc[i - w + 1:i + 1]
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

        # 加入时间周期特征，但不加入 scenario_id / event_id，避免标签泄露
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
            "risk_type": current.get("risk_type", ""),
            "risk_level_int": int(current[label_col]),
        })

    X = pd.DataFrame(rows).fillna(0)
    y = pd.Series(labels, name=label_col)
    meta = pd.DataFrame(meta_rows)

    return X, y, meta


# =========================
# Splitting
# =========================

def train_test_split_no_leakage(
    X: pd.DataFrame,
    y: pd.Series,
    meta: pd.DataFrame,
    config: B2Config,
):
    """
    优先按 event_id 分组切分，避免同一事件的相邻窗口同时出现在训练和测试中。
    如果没有 event_id，则退化为 stratified random split。
    """
    if "event_id" in meta.columns and meta["event_id"].nunique() > 1:
        groups = meta["event_id"].astype(str)

        splitter = GroupShuffleSplit(
            n_splits=1,
            test_size=config.test_size,
            random_state=config.random_state,
        )

        train_idx, test_idx = next(splitter.split(X, y, groups=groups))

        return (
            X.iloc[train_idx],
            X.iloc[test_idx],
            y.iloc[train_idx],
            y.iloc[test_idx],
            meta.iloc[train_idx],
            meta.iloc[test_idx],
        )

    return train_test_split(
        X,
        y,
        meta,
        test_size=config.test_size,
        random_state=config.random_state,
        stratify=y if y.nunique() > 1 else None,
    )


# =========================
# Model training
# =========================

def train_models(X_train: pd.DataFrame, y_train: pd.Series, config: B2Config):
    models = {}

    rf = RandomForestClassifier(
        n_estimators=300,
        max_depth=None,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=config.random_state,
        n_jobs=-1,
    )

    models["RandomForest"] = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", rf),
    ])

    if HAS_XGBOOST:
        num_classes = int(y_train.nunique())

        if num_classes <= 2:
            xgb = XGBClassifier(
                n_estimators=300,
                max_depth=4,
                learning_rate=0.05,
                subsample=0.9,
                colsample_bytree=0.9,
                objective="binary:logistic",
                eval_metric="logloss",
                random_state=config.random_state,
                n_jobs=-1,
            )
        else:
            xgb = XGBClassifier(
                n_estimators=300,
                max_depth=4,
                learning_rate=0.05,
                subsample=0.9,
                colsample_bytree=0.9,
                objective="multi:softprob",
                num_class=num_classes,
                eval_metric="mlogloss",
                random_state=config.random_state,
                n_jobs=-1,
            )

        models["XGBoost"] = xgb

    trained = {}

    for name, model in models.items():
        model.fit(X_train, y_train)
        trained[name] = model

    return trained


# =========================
# Evaluation
# =========================

def evaluate_predictions(
    name: str,
    y_true: pd.Series,
    y_pred: np.ndarray,
) -> Dict:
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)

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

    # 二分类视角：是否为非正常风险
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

    result = {
        "model": name,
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

    return result


def risk_level_to_text(level: int) -> str:
    mapping = {
        0: "normal",
        1: "warning",
        2: "critical",
    }
    return mapping.get(int(level), "unknown")


def save_outputs(
    output_dir: str,
    models: Dict,
    metrics: List[Dict],
    predictions: pd.DataFrame,
    X_columns: List[str],
):
    os.makedirs(output_dir, exist_ok=True)

    with open(os.path.join(output_dir, "b2_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    predictions.to_csv(
        os.path.join(output_dir, "b2_predictions.csv"),
        index=False,
        encoding="utf-8-sig",
    )

    with open(os.path.join(output_dir, "b2_feature_columns.json"), "w", encoding="utf-8") as f:
        json.dump(X_columns, f, ensure_ascii=False, indent=2)

    for name, model in models.items():
        joblib.dump(model, os.path.join(output_dir, f"{name}_model.joblib"))


# =========================
# Main
# =========================

def run_b2_pipeline(
    data_path: Optional[str],
    generate_synthetic: bool,
    output_dir: str,
    window_steps: int,
):
    config = B2Config(
        window_steps=window_steps,
        output_dir=output_dir,
    )

    os.makedirs(output_dir, exist_ok=True)

    if generate_synthetic:
        df = generate_synthetic_oyster_dataset()
        synthetic_path = os.path.join(output_dir, "synthetic_oyster_dataset.csv")
        df.to_csv(synthetic_path, index=False, encoding="utf-8-sig")
        print(f"[INFO] Synthetic dataset saved to: {synthetic_path}")
    else:
        if not data_path:
            raise ValueError("Please provide --data_path or use --generate_synthetic")
        df = pd.read_csv(data_path)

    if LABEL_COL not in df.columns:
        raise ValueError(f"Dataset must contain label column: {LABEL_COL}")

    X, y, meta = build_sliding_window_features(df, config=config, label_col=LABEL_COL)

    X_train, X_test, y_train, y_test, meta_train, meta_test = train_test_split_no_leakage(
        X, y, meta, config
    )

    print(f"[INFO] Total windows: {len(X)}")
    print(f"[INFO] Train windows: {len(X_train)} | Test windows: {len(X_test)}")
    print(f"[INFO] Feature dimension: {X.shape[1]}")
    print(f"[INFO] Label distribution: {dict(y.value_counts().sort_index())}")

    models = train_models(X_train, y_train, config=config)

    all_metrics = []
    prediction_table = meta_test.reset_index(drop=True).copy()

    for name, model in models.items():
        y_pred = model.predict(X_test)

        metric = evaluate_predictions(name, y_test, y_pred)
        all_metrics.append(metric)

        prediction_table[f"{name}_pred_int"] = y_pred
        prediction_table[f"{name}_pred_level"] = [
            risk_level_to_text(v) for v in y_pred
        ]

        print("\n" + "=" * 60)
        print(f"[{name}]")
        print(f"Accuracy: {metric['accuracy']:.4f}")
        print(f"F1 Macro: {metric['f1_macro']:.4f}")
        print(f"Abnormal Recall: {metric['abnormal_recall']:.4f}")
        print(f"Abnormal F1: {metric['abnormal_f1']:.4f}")
        print(f"False Alarm Rate: {metric['false_alarm_rate']:.4f}")
        print(f"Miss Rate: {metric['miss_rate']:.4f}")

    save_outputs(
        output_dir=output_dir,
        models=models,
        metrics=all_metrics,
        predictions=prediction_table,
        X_columns=list(X.columns),
    )

    print("\n[INFO] Outputs saved to:", output_dir)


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
        default="b2_outputs",
        help="Directory to save models, metrics, and predictions.",
    )

    parser.add_argument(
        "--window_steps",
        type=int,
        default=6,
        help="Sliding window length. If sampling interval is 10 min, 6 means 1 hour.",
    )

    args = parser.parse_args()

    run_b2_pipeline(
        data_path=args.data_path,
        generate_synthetic=args.generate_synthetic,
        output_dir=args.output_dir,
        window_steps=args.window_steps,
    )