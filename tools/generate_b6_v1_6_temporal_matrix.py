from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

try:
    from tools.dimas_contract_v2 import evaluate_window
except ModuleNotFoundError:
    from dimas_contract_v2 import evaluate_window


ROOT = Path(__file__).resolve().parents[1]
V1_NORMAL_PATH = ROOT / "tests" / "fixtures" / "dimas_window_normal.json"
DEFAULT_NORMAL_V2_PATH = ROOT / "tests" / "fixtures" / "dimas_window_v2_normal.json"
DEFAULT_OUTPUT_DIR = ROOT / "tests" / "generated" / "b6_v1_6_temporal_matrix"


def build_complete_history() -> dict[str, Any]:
    window_ids = [
        f"tank01_20260720T{hour:02d}{minute:02d}00Z"
        for hour, minute in [(1, 0), (1, 10), (1, 20), (1, 30), (1, 40), (1, 50)]
    ]
    window_end_times = [
        "2026-07-20T01:10:00Z",
        "2026-07-20T01:20:00Z",
        "2026-07-20T01:30:00Z",
        "2026-07-20T01:40:00Z",
        "2026-07-20T01:50:00Z",
        "2026-07-20T02:00:00Z",
    ]
    water_series = {
        "temperature_c": [25.0, 25.0, 25.1, 25.0, 25.1, 25.1],
        "salinity_ppt": [25.0, 25.1, 25.0, 25.0, 24.9, 25.0],
        "ph": [8.05, 8.04, 8.06, 8.05, 8.04, 8.05],
        "dissolved_oxygen_mg_l": [6.9, 6.8, 6.9, 6.8, 6.8, 6.8],
    }
    water_quality = {
        name: {
            "window_means": values,
            "valid_window_count": 6,
            "slope_per_hour": 0.0,
            "temporal_pattern": "stable",
            "consecutive_shift_windows": 0,
        }
        for name, values in water_series.items()
    }
    baseline_bpms = [29.8, 29.1, 30.9, 28.0, 31.7, 29.5, 30.2, 32.7]
    individuals = []
    for index, baseline in enumerate(baseline_bpms, start=1):
        individuals.append(
            {
                "oyster_id": f"O{index:02d}",
                "bpm_means": [
                    baseline - 0.2,
                    baseline,
                    baseline + 0.1,
                    baseline - 0.1,
                    baseline + 0.2,
                    baseline,
                ],
                "valid_window_count": 6,
                "slope_bpm_per_hour": 0.0,
                "temporal_pattern": "stable",
                "consecutive_abnormal_windows": 0,
            }
        )
    return {
        "history_start": "2026-07-20T01:00:00Z",
        "history_end": "2026-07-20T02:00:00Z",
        "expected_window_count": 6,
        "valid_window_count": 6,
        "coverage_ratio": 1.0,
        "history_ready": True,
        "window_ids": window_ids,
        "window_end_times": window_end_times,
        "water_quality": water_quality,
        "heart_rate": {
            "group_median_bpms": [30.0, 30.1, 30.0, 30.2, 30.1, 30.0],
            "group_abnormal_ratios": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            "valid_oyster_counts": [8, 8, 8, 8, 8, 8],
            "temporal_pattern": "stable",
            "consecutive_abnormal_windows": 0,
            "individuals": individuals,
        },
        "data_quality": {
            "window_valid_flags": [True, True, True, True, True, True],
            "water_quality_valid_flags": [True, True, True, True, True, True],
            "heart_rate_valid_flags": [True, True, True, True, True, True],
            "aggregated_flags": [],
        },
    }


def build_normal_v2() -> dict[str, Any]:
    payload = json.loads(V1_NORMAL_PATH.read_text(encoding="utf-8"))
    payload["schema_version"] = "dimas.window.v2"
    payload["history_60m"] = build_complete_history()
    return payload


def _base(case_id: str) -> dict[str, Any]:
    payload = build_normal_v2()
    payload["window_id"] = f"B6TEMP_{case_id}"
    payload["run_id"] = "b6_v1_6_temporal_matrix"
    payload["data_source"] = "replay"
    return payload


def _set_persistent_heart_history(payload: dict[str, Any], pattern: str = "persistent_elevated") -> None:
    history_heart = payload["history_60m"]["heart_rate"]
    elevated = pattern == "persistent_elevated"
    history_heart.update(
        {
            "group_median_bpms": [30.0, 30.4, 31.5, 33.0, 35.2, 37.0]
            if elevated
            else [30.0, 29.8, 28.9, 27.4, 26.1, 24.8],
            "group_abnormal_ratios": [0.0, 0.0, 0.25, 0.375, 0.5, 0.5],
            "temporal_pattern": pattern,
            "consecutive_abnormal_windows": 4,
        }
    )
    delta = 7.0 if elevated else -6.0
    for item in history_heart["individuals"][:4]:
        baseline = float(item["bpm_means"][0])
        item.update(
            {
                "bpm_means": [
                    baseline,
                    baseline + delta * 0.2,
                    baseline + delta * 0.4,
                    baseline + delta * 0.6,
                    baseline + delta * 0.8,
                    baseline + delta,
                ],
                "slope_bpm_per_hour": delta,
                "temporal_pattern": pattern,
                "consecutive_abnormal_windows": 4,
            }
        )


def _set_current_subthreshold_heart(payload: dict[str, Any]) -> None:
    payload["heart_rate"].update(
        {
            "abnormal_oyster_count": 1,
            "abnormal_ratio": 0.125,
            "median_robust_z": 1.8,
            "group_direction": "elevated",
        }
    )
    first = payload["heart_rate"]["individuals"][0]
    baseline = float(first["baseline_bpm"])
    first.update(
        {
            "bpm_mean": baseline + 9.0,
            "bpm_min": baseline + 7.0,
            "bpm_max": baseline + 11.0,
            "bpm_std": 1.2,
            "deviation_pct": 30.2,
            "robust_z": 3.1,
            "direction": "elevated",
            "abnormal": True,
        }
    )


def _set_insufficient_history(payload: dict[str, Any]) -> None:
    history = payload["history_60m"]
    history.update(
        {
            "valid_window_count": 4,
            "coverage_ratio": 4 / 6,
            "history_ready": False,
        }
    )
    history["window_ids"][0:2] = [None, None]
    history["window_end_times"][0:2] = [None, None]
    for statistic in history["water_quality"].values():
        statistic["window_means"][0:2] = [None, None]
        statistic["valid_window_count"] = 4
        statistic["slope_per_hour"] = None
        statistic["temporal_pattern"] = "insufficient_history"
        statistic["consecutive_shift_windows"] = 0
    heart = history["heart_rate"]
    for field in ("group_median_bpms", "group_abnormal_ratios", "valid_oyster_counts"):
        heart[field][0:2] = [None, None]
    heart["temporal_pattern"] = "insufficient_history"
    heart["consecutive_abnormal_windows"] = 0
    for individual in heart["individuals"]:
        individual["bpm_means"][0:2] = [None, None]
        individual["valid_window_count"] = 4
        individual["slope_bpm_per_hour"] = None
        individual["temporal_pattern"] = "insufficient_history"
        individual["consecutive_abnormal_windows"] = 0
    quality = history["data_quality"]
    for field in (
        "window_valid_flags",
        "water_quality_valid_flags",
        "heart_rate_valid_flags",
    ):
        quality[field][0:2] = [None, None]
    quality["aggregated_flags"] = ["history_low_coverage"]


def build_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    def add(case_id: str, title: str, payload: dict[str, Any]) -> None:
        cases.append({"case_id": case_id, "title": title, "payload": payload})

    add("T01_NORMAL_HISTORY", "当前与前一小时均稳定", _base("T01_NORMAL_HISTORY"))

    progressive_do = _base("T02_PROGRESSIVE_DO")
    progressive_do["history_60m"]["water_quality"]["dissolved_oxygen_mg_l"].update(
        {
            "window_means": [6.9, 6.6, 6.3, 6.0, 5.7, 5.4],
            "slope_per_hour": -1.5,
            "temporal_pattern": "progressive_fall",
            "consecutive_shift_windows": 4,
        }
    )
    progressive_do["water_quality"]["dissolved_oxygen_mg_l"].update(
        {
            "mean": 5.2,
            "min": 5.1,
            "max": 5.3,
            "std": 0.06,
            "slope_per_min": -0.01,
            "baseline_robust_z": -2.4,
            "change_flag": "stable",
        }
    )
    add("T02_PROGRESSIVE_DO", "前一小时溶解氧渐进下降", progressive_do)

    persistent_heart = _base("T03_PERSISTENT_HEART")
    _set_persistent_heart_history(persistent_heart)
    _set_current_subthreshold_heart(persistent_heart)
    add("T03_PERSISTENT_HEART", "前一小时群体心率持续升高", persistent_heart)

    combined = _base("T04_COMBINED_TEMP_HEART")
    combined["history_60m"]["water_quality"]["temperature_c"].update(
        {
            "window_means": [25.0, 25.4, 25.8, 26.2, 26.7, 27.1],
            "slope_per_hour": 2.1,
            "temporal_pattern": "progressive_rise",
            "consecutive_shift_windows": 3,
        }
    )
    combined["water_quality"]["temperature_c"].update(
        {
            "mean": 27.3,
            "min": 27.2,
            "max": 27.4,
            "std": 0.06,
            "slope_per_min": 0.01,
            "baseline_robust_z": 2.3,
            "change_flag": "stable",
        }
    )
    _set_persistent_heart_history(combined)
    _set_current_subthreshold_heart(combined)
    add("T04_COMBINED_TEMP_HEART", "前一小时升温伴群体心率持续升高", combined)

    transient = _base("T05_TRANSIENT_WATER")
    transient["history_60m"]["water_quality"]["salinity_ppt"].update(
        {
            "window_means": [25.0, 25.1, 22.8, 24.8, 25.0, 25.0],
            "slope_per_hour": 0.0,
            "temporal_pattern": "variable",
            "consecutive_shift_windows": 0,
        }
    )
    add("T05_TRANSIENT_WATER", "前一小时单次盐度波动后恢复", transient)

    recovering = _base("T06_RECOVERING_FORCED")
    recovering["force_full_analysis"] = True
    recovering["history_60m"]["heart_rate"].update(
        {
            "group_median_bpms": [37.0, 36.0, 34.5, 33.0, 31.5, 30.5],
            "group_abnormal_ratios": [0.5, 0.5, 0.375, 0.25, 0.125, 0.0],
            "temporal_pattern": "recovering",
            "consecutive_abnormal_windows": 0,
        }
    )
    add("T06_RECOVERING_FORCED", "心率恢复模式的定向复核", recovering)

    insufficient = _base("T07_INSUFFICIENT_HISTORY")
    _set_insufficient_history(insufficient)
    add("T07_INSUFFICIENT_HISTORY", "实验启动阶段历史覆盖不足", insufficient)
    return cases


def write_cases(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    normal_path: Path = DEFAULT_NORMAL_V2_PATH,
) -> list[dict[str, Any]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    normal_path.parent.mkdir(parents=True, exist_ok=True)
    normal_path.write_text(
        json.dumps(build_normal_v2(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    manifest = []
    for case in build_cases():
        path = output_dir / f"{case['case_id']}.json"
        path.write_text(
            json.dumps(case["payload"], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        decision = evaluate_window(case["payload"])
        manifest.append(
            {
                "case_id": case["case_id"],
                "title": case["title"],
                "filename": path.name,
                "expected_entry_route": decision["analysis_route"],
                "expected_full_analysis": decision["full_analysis_required"],
                "trigger_reasons": decision["trigger_reasons"],
            }
        )
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


if __name__ == "__main__":
    generated = write_cases()
    print(f"generated={len(generated)}")
    for item in generated:
        print(
            f"{item['case_id']}\t{item['expected_entry_route']}\t{item['title']}"
        )
