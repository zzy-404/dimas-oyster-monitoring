from __future__ import annotations

import copy
import json
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from tools.dimas_contract_v2 import CORE_WATER_FIELDS, evaluate_window
    from tools.generate_b6_v1_6_temporal_matrix import build_normal_v2
except ModuleNotFoundError:
    from dimas_contract_v2 import CORE_WATER_FIELDS, evaluate_window
    from generate_b6_v1_6_temporal_matrix import build_normal_v2


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = ROOT / "tests" / "generated" / "b6_v1_6_continuous_suite"
START_TIME = datetime(2026, 7, 21, 0, 0, tzinfo=timezone.utc)
WINDOW_COUNT = 28


EXPECTED_ROUTES = {
    0: "BASELINE_BUILDING",
    1: "BASELINE_BUILDING",
    2: "BASELINE_BUILDING",
    3: "FAST_PATH_NORMAL",
    4: "FAST_PATH_NORMAL",
    5: "FAST_PATH_NORMAL",
    6: "FAST_PATH_NORMAL",
    7: "FAST_PATH_NORMAL",
    8: "FULL_ANALYSIS_WATER",
    9: "FULL_ANALYSIS_WATER",
    10: "FULL_ANALYSIS_WATER",
    11: "FULL_ANALYSIS_WATER",
    12: "FAST_PATH_NORMAL",
    13: "FAST_PATH_NORMAL",
    14: "FULL_ANALYSIS_PHYSIO",
    15: "FULL_ANALYSIS_PHYSIO",
    16: "FULL_ANALYSIS_COMBINED",
    17: "FULL_ANALYSIS_COMBINED",
    18: "FULL_ANALYSIS_COMBINED",
    19: "FULL_ANALYSIS_COMBINED",
    20: "FAST_PATH_NORMAL",
    21: "FAST_PATH_NORMAL",
    22: "FAST_PATH_NORMAL",
    23: "FULL_ANALYSIS_SENSOR",
    24: "FULL_ANALYSIS_FORCED",
    25: "FULL_ANALYSIS_EVENT",
    26: "FAST_PATH_NORMAL",
    27: "FAST_PATH_NORMAL",
}


EXPECTED_TRIGGER_REASONS = {
    0: ["heart_rate:baseline_not_ready"],
    1: ["heart_rate:baseline_not_ready"],
    2: ["heart_rate:baseline_not_ready"],
    3: [],
    4: [],
    5: [],
    6: [],
    7: [],
    8: ["history_60m:dissolved_oxygen_mg_l:progressive_fall"],
    9: [
        "dissolved_oxygen_mg_l:baseline_robust_z",
        "history_60m:dissolved_oxygen_mg_l:progressive_fall",
    ],
    10: [
        "dissolved_oxygen_mg_l:baseline_robust_z",
        "history_60m:dissolved_oxygen_mg_l:progressive_fall",
    ],
    11: ["history_60m:dissolved_oxygen_mg_l:progressive_fall"],
    12: [],
    13: [],
    14: ["heart_rate:abnormal_ratio"],
    15: ["heart_rate:abnormal_ratio"],
    16: [
        "history_60m:temperature_c:progressive_rise",
        "history_60m:dissolved_oxygen_mg_l:progressive_rise",
        "heart_rate:abnormal_ratio",
        "history_60m:heart_rate:persistent_elevated",
    ],
    17: [
        "temperature_c:baseline_robust_z",
        "history_60m:temperature_c:progressive_rise",
        "history_60m:dissolved_oxygen_mg_l:progressive_rise",
        "heart_rate:abnormal_ratio",
        "history_60m:heart_rate:persistent_elevated",
    ],
    18: [
        "temperature_c:baseline_robust_z",
        "history_60m:temperature_c:progressive_rise",
        "heart_rate:abnormal_ratio",
        "history_60m:heart_rate:persistent_elevated",
    ],
    19: [
        "history_60m:temperature_c:progressive_rise",
        "history_60m:heart_rate:persistent_elevated",
    ],
    20: [],
    21: [],
    22: [],
    23: [
        "data_quality:water_channel_missing",
        "data_quality:water_quality_invalid",
        "dissolved_oxygen_mg_l:quality_poor",
    ],
    24: [
        "control:force_full_analysis",
        "history_60m:temperature_c:progressive_fall",
    ],
    25: ["context:visible_event"],
    26: [],
    27: [],
}


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _phase(index: int) -> dict[str, Any]:
    do_values = {
        **{item: 6.8 for item in range(0, 5)},
        5: 6.8,
        6: 6.4,
        7: 6.0,
        8: 5.6,
        9: 5.2,
        10: 4.8,
        11: 5.5,
        12: 6.2,
        13: 6.8,
    }
    do_value = do_values.get(index, 6.8)

    temperature_values = {index: 25.0 for index in range(WINDOW_COUNT)}
    temperature_values.update(
        {
            14: 25.4,
            15: 25.8,
            16: 26.2,
            17: 26.6,
            18: 27.0,
            19: 25.2,
        }
    )

    heart_ratios = {index: 0.0 for index in range(WINDOW_COUNT)}
    heart_ratios.update(
        {
            14: 0.25,
            15: 0.375,
            16: 0.5,
            17: 0.5,
            18: 0.5,
            19: 0.125,
        }
    )

    sensor_quality = index == 23
    event_visible = index == 25
    return {
        "temperature_c": temperature_values[index],
        "salinity_ppt": 25.0,
        "ph": 8.05,
        "dissolved_oxygen_mg_l": do_value,
        "heart_ratio": heart_ratios[index],
        "baseline_ready": index >= 3,
        "window_valid": True,
        "water_quality_valid": not sensor_quality,
        "heart_rate_valid": True,
        "sensor_quality": sensor_quality,
        "force_full_analysis": index == 24,
        "event_visible": event_visible,
    }


def _water_pattern(values: list[float | None], field: str) -> tuple[str, int]:
    valid = [float(value) for value in values if value is not None]
    if len(valid) < 5:
        return "insufficient_history", 0
    tolerance = {
        "temperature_c": 0.1,
        "salinity_ppt": 0.1,
        "ph": 0.02,
        "dissolved_oxygen_mg_l": 0.1,
    }[field]
    differences = [right - left for left, right in zip(valid, valid[1:])]
    signs = [1 if item > tolerance else -1 if item < -tolerance else 0 for item in differences]
    nonzero = [item for item in signs if item]
    if not nonzero:
        return "stable", 0
    if len(nonzero) >= 2 and all(item == 1 for item in nonzero):
        return "progressive_rise", len(nonzero)
    if len(nonzero) >= 2 and all(item == -1 for item in nonzero):
        return "progressive_fall", len(nonzero)
    return "variable", 0


def _heart_pattern(values: list[float | None]) -> tuple[str, int]:
    valid = [float(value) for value in values if value is not None]
    if len(valid) < 5:
        return "insufficient_history", 0
    if all(value <= 0.05 for value in valid):
        return "stable", 0
    trailing_elevated = 0
    for value in reversed(valid):
        if value >= 0.25:
            trailing_elevated += 1
        else:
            break
    if trailing_elevated >= 2 and all(
        right >= left for left, right in zip(valid[-trailing_elevated - 1 :], valid[-trailing_elevated:])
    ):
        return "persistent_elevated", trailing_elevated
    if valid[0] >= 0.25 and valid[-1] <= 0.05 and all(
        right <= left for left, right in zip(valid, valid[1:])
    ):
        return "recovering", 0
    return "mixed", 0


def _state_window_id(index: int, start: datetime) -> str:
    return f"CONT_B6_{index:02d}_{start.strftime('%Y%m%dT%H%M%SZ')}"


def _build_current_payload(index: int, state: dict[str, Any], window_id: str, start: datetime) -> dict[str, Any]:
    payload = copy.deepcopy(build_normal_v2())
    payload["window_id"] = window_id
    payload["run_id"] = "b6_v1_6_continuous_suite"
    payload["data_source"] = "replay"
    payload["force_full_analysis"] = bool(state["force_full_analysis"])
    payload["generated_at"] = _iso(start + timedelta(minutes=10, seconds=5))
    payload["window"] = {
        "window_start": _iso(start),
        "window_end": _iso(start + timedelta(minutes=10)),
        "duration_seconds": 600,
        "boundary": "left_closed_right_open",
    }

    baseline_values = {
        "temperature_c": 25.0,
        "salinity_ppt": 25.0,
        "ph": 8.05,
        "dissolved_oxygen_mg_l": 6.8,
    }
    baseline_scales = {
        "temperature_c": 0.5,
        "salinity_ppt": 1.0,
        "ph": 0.1,
        "dissolved_oxygen_mg_l": 0.5,
    }
    for name in CORE_WATER_FIELDS:
        value = float(state[name])
        statistic = payload["water_quality"][name]
        statistic.update(
            {
                "mean": value,
                "min": value - 0.05,
                "max": value + 0.05,
                "std": 0.04,
                "slope_per_min": 0.0,
                "valid_count": 10,
                "expected_count": 10,
                "missing_rate": 0.0,
                "quality_flag": "poor" if state["sensor_quality"] and name == "dissolved_oxygen_mg_l" else "good",
                "baseline_robust_z": round(
                    (value - baseline_values[name]) / baseline_scales[name],
                    3,
                ),
                "change_flag": "unknown" if state["sensor_quality"] and name == "dissolved_oxygen_mg_l" else "stable",
            }
        )
        if name == "ph":
            statistic["min"] = value - 0.01
            statistic["max"] = value + 0.01
        if name == "salinity_ppt":
            statistic["min"] = value - 0.1
            statistic["max"] = value + 0.1
    ratio = float(state["heart_ratio"])
    abnormal_count = int(round(ratio * 8))
    normalized_ratio = abnormal_count / 8
    payload["heart_rate"].update(
        {
            "valid_oyster_count": 8,
            "abnormal_oyster_count": abnormal_count,
            "abnormal_ratio": normalized_ratio,
            "median_robust_z": 3.1 if normalized_ratio >= 0.5 else 1.2 if normalized_ratio > 0 else 0.2,
            "group_direction": "elevated" if normalized_ratio > 0 else "stable",
            "baseline_ready": bool(state["baseline_ready"]),
        }
    )
    for index_in_list, individual in enumerate(payload["heart_rate"]["individuals"]):
        baseline = float(individual["baseline_bpm"])
        is_abnormal = index_in_list < abnormal_count
        shift = 8.0 if is_abnormal else 0.0
        individual.update(
            {
                "bpm_mean": baseline + shift,
                "bpm_min": baseline + shift - 1.0,
                "bpm_max": baseline + shift + 1.0,
                "bpm_std": 1.1,
                "valid_minutes": 10,
                "expected_minutes": 10,
                "missing_rate": 0.0,
                "signal_quality": 0.92,
                "quality_flag": "good",
                "deviation_pct": (shift / baseline) * 100,
                "robust_z": 3.1 if is_abnormal else 0.2,
                "direction": "elevated" if is_abnormal else "stable",
                "abnormal": is_abnormal,
            }
        )

    payload["data_quality"].update(
        {
            "window_valid": bool(state["window_valid"]),
            "water_quality_valid": bool(state["water_quality_valid"]),
            "heart_rate_valid": bool(state["heart_rate_valid"]),
            "flags": ["water_channel_missing"] if state["sensor_quality"] else [],
        }
    )
    payload["event_context"] = {
        "present": bool(state["event_visible"]),
        "visible_to_agents": bool(state["event_visible"]),
        "event_id": f"CONT_EVENT_{index:02d}" if state["event_visible"] else None,
        "event_type": "feeding" if state["event_visible"] else "none",
        "phase": "during" if state["event_visible"] else "none",
        "event_start": _iso(start) if state["event_visible"] else None,
        "event_end": _iso(start + timedelta(minutes=10)) if state["event_visible"] else None,
        "note": "连续回放中的可见喂食事件" if state["event_visible"] else "",
    }
    return payload


def _build_history(
    states: list[dict[str, Any]],
    payloads: list[dict[str, Any]],
    current_index: int,
    current_start: datetime,
) -> dict[str, Any]:
    selected_states = states[max(0, current_index - 6) : current_index]
    selected_payloads = payloads[max(0, current_index - 6) : current_index]
    pad_count = 6 - len(selected_states)
    slots = [None] * pad_count + list(selected_states)
    slot_payloads = [None] * pad_count + list(selected_payloads)
    window_ids = [item["window_id"] if item is not None else None for item in slot_payloads]
    window_end_times = [
        item["window"]["window_end"] if item is not None else None
        for item in slot_payloads
    ]
    valid_count = sum(
        item is not None and item["window_valid"] for item in slots
    )
    history_ready = valid_count >= 5

    water_history: dict[str, Any] = {}
    for name in CORE_WATER_FIELDS:
        values = [
            item[name] if item is not None and item["window_valid"] and item["water_quality_valid"] else None
            for item in slots
        ]
        value_count = sum(item is not None for item in values)
        pattern, consecutive = _water_pattern(values, name)
        if not history_ready or value_count < 5:
            pattern = "insufficient_history"
            consecutive = 0
        valid_values = [float(item) for item in values if item is not None]
        slope = (valid_values[-1] - valid_values[0]) if len(valid_values) >= 2 else None
        water_history[name] = {
            "window_means": values,
            "valid_window_count": value_count,
            "slope_per_hour": slope,
            "temporal_pattern": pattern,
            "consecutive_shift_windows": consecutive,
        }

    group_medians = [
        item["heart_median"] if item is not None and item["window_valid"] and item["heart_rate_valid"] else None
        for item in slots
    ]
    group_ratios = [
        item["heart_ratio"] if item is not None and item["window_valid"] and item["heart_rate_valid"] else None
        for item in slots
    ]
    valid_oyster_counts = [
        8 if item is not None and item["window_valid"] and item["heart_rate_valid"] else None
        for item in slots
    ]
    heart_pattern, heart_consecutive = _heart_pattern(group_ratios)
    if not history_ready or sum(item is not None for item in group_ratios) < 5:
        heart_pattern = "insufficient_history"
        heart_consecutive = 0

    history_individuals = []
    for oyster_index in range(8):
        bpm_values = [
            item["individual_bpms"][oyster_index]
            if item is not None and item["window_valid"] and item["heart_rate_valid"]
            else None
            for item in slots
        ]
        valid_bpm = [float(item) for item in bpm_values if item is not None]
        if not history_ready or len(valid_bpm) < 5:
            individual_pattern = "insufficient_history"
            individual_consecutive = 0
            slope = None
        else:
            individual_pattern = heart_pattern if heart_pattern != "mixed" else "stable"
            individual_consecutive = heart_consecutive
            slope = valid_bpm[-1] - valid_bpm[0]
        history_individuals.append(
            {
                "oyster_id": f"O{oyster_index + 1:02d}",
                "bpm_means": bpm_values,
                "valid_window_count": len(valid_bpm),
                "slope_bpm_per_hour": slope,
                "temporal_pattern": individual_pattern,
                "consecutive_abnormal_windows": individual_consecutive,
            }
        )

    window_valid_flags = [
        item["window_valid"] if item is not None else None for item in slots
    ]
    water_valid_flags = [
        item["water_quality_valid"] if item is not None else None for item in slots
    ]
    heart_valid_flags = [
        item["heart_rate_valid"] if item is not None else None for item in slots
    ]
    aggregated_flags: list[str] = []
    if any(item is None for item in window_valid_flags):
        aggregated_flags.extend(["history_window_missing", "history_low_coverage"])
    if any(item is False for item in water_valid_flags):
        aggregated_flags.append("water_channel_missing")
    if any(item is False for item in heart_valid_flags):
        aggregated_flags.append("heart_rate_signal_poor")

    return {
        "history_start": _iso(current_start - timedelta(hours=1)),
        "history_end": _iso(current_start),
        "expected_window_count": 6,
        "valid_window_count": valid_count,
        "coverage_ratio": valid_count / 6,
        "history_ready": history_ready,
        "window_ids": window_ids,
        "window_end_times": window_end_times,
        "water_quality": water_history,
        "heart_rate": {
            "group_median_bpms": group_medians,
            "group_abnormal_ratios": group_ratios,
            "valid_oyster_counts": valid_oyster_counts,
            "temporal_pattern": heart_pattern,
            "consecutive_abnormal_windows": heart_consecutive,
            "individuals": history_individuals,
        },
        "data_quality": {
            "window_valid_flags": window_valid_flags,
            "water_quality_valid_flags": water_valid_flags,
            "heart_rate_valid_flags": heart_valid_flags,
            "aggregated_flags": list(dict.fromkeys(aggregated_flags)),
        },
    }


def build_continuous_cases() -> list[dict[str, Any]]:
    states: list[dict[str, Any]] = []
    payloads: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    names = [
        "BASELINE_1",
        "BASELINE_2",
        "BASELINE_3",
        "STABLE_1",
        "STABLE_2",
        "DO_DECLINE_1",
        "DO_DECLINE_2",
        "DO_DECLINE_3",
        "DO_DECLINE_4",
        "DO_DECLINE_5",
        "DO_DECLINE_6",
        "DO_RECOVERY_1",
        "DO_RECOVERY_2",
        "AFTER_DO_RECOVERY",
        "HEART_TEMP_RISE_1",
        "HEART_TEMP_RISE_2",
        "HEART_TRIGGER",
        "COMBINED_1",
        "COMBINED_2",
        "RECOVERY_1",
        "RECOVERY_2",
        "RECOVERY_3",
        "RECOVERY_4",
        "SENSOR_QUALITY",
        "FORCED_FULL",
        "VISIBLE_EVENT",
        "POST_EVENT",
        "STABLE_END",
    ]
    for index, name in enumerate(names):
        start = START_TIME + timedelta(minutes=10 * index)
        window_id = _state_window_id(index, start)
        state = _phase(index)
        state["window_id"] = window_id
        state["window_start"] = _iso(start)
        payload = _build_current_payload(index, state, window_id, start)
        state["heart_ratio"] = float(payload["heart_rate"]["abnormal_ratio"])
        state["individual_bpms"] = [
            float(item["bpm_mean"])
            for item in payload["heart_rate"]["individuals"]
        ]
        state["heart_median"] = statistics.median(state["individual_bpms"])
        payload["history_60m"] = _build_history(states, payloads, index, start)
        states.append(state)
        payloads.append(payload)
        decision = evaluate_window(payload)
        cases.append(
            {
                "case_id": f"C{index:02d}_{name}",
                "index": index,
                "payload": payload,
                "expected_route": EXPECTED_ROUTES[index],
                "expected_trigger_reasons": EXPECTED_TRIGGER_REASONS[index],
                "local_route": decision["analysis_route"],
                "local_trigger_reasons": decision["trigger_reasons"],
                "history_ready": payload["history_60m"]["history_ready"],
            }
        )
    return cases


def build_input_error_cases() -> list[dict[str, Any]]:
    malformed = "not-a-json-object"
    invalid = copy.deepcopy(build_normal_v2())
    invalid["window_id"] = "CONT_B6_INPUT_ERROR_SCHEMA"
    invalid["history_60m"]["history_end"] = "2026-07-20T01:50:00Z"
    return [
        {"case_id": "I01_MALFORMED_JSON", "payload": malformed},
        {"case_id": "I02_SCHEMA_ERROR", "payload": invalid},
    ]


def write_suite(output_dir: Path = DEFAULT_OUTPUT_DIR) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    cases = build_continuous_cases()
    errors = build_input_error_cases()
    manifest = {
        "suite": "b6_v1_6_continuous",
        "window_count": len(cases),
        "input_error_count": len(errors),
        "cases": [],
    }
    for case in cases:
        filename = f"{case['case_id']}.json"
        (output_dir / filename).write_text(
            json.dumps(case["payload"], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        manifest["cases"].append(
            {
                "case_id": case["case_id"],
                "index": case["index"],
                "filename": filename,
                "expected_route": case["expected_route"],
                "expected_trigger_reasons": case["expected_trigger_reasons"],
                "history_ready": case["history_ready"],
            }
        )
    for case in errors:
        filename = f"{case['case_id']}.json"
        (output_dir / filename).write_text(
            json.dumps(case["payload"], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        manifest.setdefault("input_errors", []).append(
            {"case_id": case["case_id"], "filename": filename}
        )
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


if __name__ == "__main__":
    result = write_suite()
    print(json.dumps(result, ensure_ascii=False, indent=2))
