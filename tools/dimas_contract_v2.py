from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "dimas.window.v2"
RESULT_SCHEMA_VERSION = "dimas.result.v1"
CORE_WATER_FIELDS = (
    "temperature_c",
    "salinity_ppt",
    "ph",
    "dissolved_oxygen_mg_l",
)
TOP_LEVEL_FIELDS = {
    "schema_version",
    "window_id",
    "run_id",
    "tank_id",
    "data_source",
    "force_full_analysis",
    "generated_at",
    "window",
    "water_quality",
    "heart_rate",
    "history_60m",
    "data_quality",
    "event_context",
}
WINDOW_FIELDS = {"window_start", "window_end", "duration_seconds", "boundary"}
DATA_QUALITY_FIELDS = {
    "window_valid",
    "water_quality_valid",
    "heart_rate_valid",
    "max_clock_skew_seconds",
    "late_record_count",
    "duplicate_record_count",
    "flags",
}
EVENT_FIELDS = {
    "present",
    "visible_to_agents",
    "event_id",
    "event_type",
    "phase",
    "event_start",
    "event_end",
    "note",
}
STATISTIC_FIELDS = {
    "mean",
    "min",
    "max",
    "std",
    "slope_per_min",
    "valid_count",
    "expected_count",
    "missing_rate",
    "quality_flag",
    "baseline_robust_z",
    "change_flag",
}
INDIVIDUAL_FIELDS = {
    "oyster_id",
    "bpm_mean",
    "bpm_min",
    "bpm_max",
    "bpm_std",
    "valid_minutes",
    "expected_minutes",
    "missing_rate",
    "signal_quality",
    "quality_flag",
    "baseline_bpm",
    "baseline_mad",
    "deviation_pct",
    "robust_z",
    "direction",
    "abnormal",
}
HEART_RATE_FIELDS = {
    "expected_oyster_count",
    "minimum_valid_oyster_count",
    "valid_oyster_count",
    "abnormal_oyster_count",
    "abnormal_ratio",
    "median_robust_z",
    "group_direction",
    "baseline_ready",
    "individuals",
}
HISTORY_FIELDS = {
    "history_start",
    "history_end",
    "expected_window_count",
    "valid_window_count",
    "coverage_ratio",
    "history_ready",
    "window_ids",
    "window_end_times",
    "water_quality",
    "heart_rate",
    "data_quality",
}
HISTORY_WATER_STATISTIC_FIELDS = {
    "window_means",
    "valid_window_count",
    "slope_per_hour",
    "temporal_pattern",
    "consecutive_shift_windows",
}
HISTORY_HEART_RATE_FIELDS = {
    "group_median_bpms",
    "group_abnormal_ratios",
    "valid_oyster_counts",
    "temporal_pattern",
    "consecutive_abnormal_windows",
    "individuals",
}
HISTORY_INDIVIDUAL_FIELDS = {
    "oyster_id",
    "bpm_means",
    "valid_window_count",
    "slope_bpm_per_hour",
    "temporal_pattern",
    "consecutive_abnormal_windows",
}
HISTORY_DATA_QUALITY_FIELDS = {
    "window_valid_flags",
    "water_quality_valid_flags",
    "heart_rate_valid_flags",
    "aggregated_flags",
}
WATER_TEMPORAL_PATTERNS = {
    "stable",
    "progressive_rise",
    "progressive_fall",
    "persistent_shift",
    "variable",
    "insufficient_history",
}
HEART_TEMPORAL_PATTERNS = {
    "stable",
    "persistent_elevated",
    "persistent_depressed",
    "mixed",
    "recovering",
    "insufficient_history",
}
HISTORY_QUALITY_FLAGS = {
    "timestamp_gap",
    "clock_skew",
    "duplicate_records",
    "water_channel_missing",
    "heart_rate_channels_below_minimum",
    "salinity_conductivity_inconsistent",
    "probe_stuck",
    "heart_rate_signal_poor",
    "history_window_missing",
    "history_clock_gap",
    "history_low_coverage",
}
EXPECTED_OYSTER_IDS = {f"O{index:02d}" for index in range(1, 9)}
PHYSICAL_RANGES = {
    "temperature_c": (-2.0, 60.0),
    "salinity_ppt": (0.0, 60.0),
    "ph": (0.0, 14.0),
    "dissolved_oxygen_mg_l": (0.0, 30.0),
}


def _parse_payload(value: str | dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    if isinstance(value, dict):
        return copy.deepcopy(value), None
    if not isinstance(value, str):
        return None, "window_payload必须是JSON字符串或对象。"
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        return None, f"window_payload不是有效JSON：{exc.msg}。"
    if not isinstance(parsed, dict):
        return None, "window_payload顶层必须是JSON对象。"
    return parsed, None


def _parse_time(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("时间字段必须是字符串")
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        raise ValueError("时间字段必须包含时区")
    return parsed


def _exact_fields(value: Any, expected: set[str], label: str, errors: list[str]) -> None:
    if not isinstance(value, dict):
        errors.append(f"{label}必须是对象。")
        return
    missing = sorted(expected - set(value))
    unknown = sorted(set(value) - expected)
    if missing:
        errors.append(f"{label}缺少字段：{', '.join(missing)}。")
    if unknown:
        errors.append(f"{label}包含未知字段：{', '.join(unknown)}。")


def _six_slots(value: Any, label: str, errors: list[str]) -> list[Any] | None:
    if not isinstance(value, list) or len(value) != 6:
        errors.append(f"{label}必须保留六个时间槽位。")
        return None
    return value


def _count_non_null(values: list[Any] | None) -> int:
    return sum(item is not None for item in values or [])


def _validate_history_60m(
    history: Any,
    current_window_start: datetime | None,
    errors: list[str],
) -> None:
    _exact_fields(history, HISTORY_FIELDS, "history_60m", errors)
    if not isinstance(history, dict) or not HISTORY_FIELDS.issubset(history):
        return

    history_start: datetime | None = None
    history_end: datetime | None = None
    try:
        history_start = _parse_time(history.get("history_start"))
        history_end = _parse_time(history.get("history_end"))
        if (history_end - history_start).total_seconds() != 3600:
            errors.append("history_60m起止时间必须恰好相差3600秒。")
        if current_window_start is not None and history_end != current_window_start:
            errors.append("history_60m.history_end必须等于当前窗口开始时间。")
        if current_window_start is not None and history_start != current_window_start - timedelta(hours=1):
            errors.append("history_60m.history_start必须为当前窗口开始时间之前60分钟。")
    except (TypeError, ValueError) as exc:
        errors.append(f"history_60m时间无效：{exc}。")

    if history.get("expected_window_count") != 6:
        errors.append("history_60m.expected_window_count必须为6。")

    window_ids = _six_slots(history.get("window_ids"), "history_60m.window_ids", errors)
    window_end_times = _six_slots(
        history.get("window_end_times"),
        "history_60m.window_end_times",
        errors,
    )
    if window_ids is not None and window_end_times is not None:
        non_null_ids = [str(item) for item in window_ids if item is not None]
        if len(non_null_ids) != len(set(non_null_ids)):
            errors.append("history_60m.window_ids中的非空窗口编号不得重复。")
        for index, (window_id, end_time) in enumerate(zip(window_ids, window_end_times)):
            if (window_id is None) != (end_time is None):
                errors.append(f"history_60m第{index + 1}槽的窗口编号与结束时间必须同时为空或同时存在。")
            if end_time is not None and history_start is not None:
                try:
                    parsed_end = _parse_time(end_time)
                    expected_end = history_start + timedelta(minutes=10 * (index + 1))
                    if parsed_end != expected_end:
                        errors.append(f"history_60m第{index + 1}槽结束时间未按十分钟顺序对齐。")
                except (TypeError, ValueError) as exc:
                    errors.append(f"history_60m第{index + 1}槽结束时间无效：{exc}。")

    history_quality = history.get("data_quality")
    _exact_fields(
        history_quality,
        HISTORY_DATA_QUALITY_FIELDS,
        "history_60m.data_quality",
        errors,
    )
    window_valid_flags: list[Any] | None = None
    if isinstance(history_quality, dict) and HISTORY_DATA_QUALITY_FIELDS.issubset(history_quality):
        window_valid_flags = _six_slots(
            history_quality.get("window_valid_flags"),
            "history_60m.data_quality.window_valid_flags",
            errors,
        )
        _six_slots(
            history_quality.get("water_quality_valid_flags"),
            "history_60m.data_quality.water_quality_valid_flags",
            errors,
        )
        _six_slots(
            history_quality.get("heart_rate_valid_flags"),
            "history_60m.data_quality.heart_rate_valid_flags",
            errors,
        )
        flags = history_quality.get("aggregated_flags")
        if not isinstance(flags, list):
            errors.append("history_60m.data_quality.aggregated_flags必须是数组。")
        else:
            unknown_flags = sorted({str(item) for item in flags} - HISTORY_QUALITY_FLAGS)
            if unknown_flags:
                errors.append(
                    "history_60m.data_quality.aggregated_flags包含未知标记："
                    + ", ".join(unknown_flags)
                    + "。"
                )

    valid_window_count = history.get("valid_window_count")
    if not isinstance(valid_window_count, int) or isinstance(valid_window_count, bool) or not 0 <= valid_window_count <= 6:
        errors.append("history_60m.valid_window_count必须是0至6的整数。")
        valid_window_count = None
    if window_valid_flags is not None and valid_window_count is not None:
        counted_valid = sum(item is True for item in window_valid_flags)
        if counted_valid != valid_window_count:
            errors.append("history_60m.valid_window_count必须等于有效窗口标记数量。")

    coverage_ratio = history.get("coverage_ratio")
    if not isinstance(coverage_ratio, (int, float)) or isinstance(coverage_ratio, bool):
        errors.append("history_60m.coverage_ratio必须是数值。")
    elif valid_window_count is not None and abs(float(coverage_ratio) - valid_window_count / 6) > 1e-6:
        errors.append("history_60m.coverage_ratio必须等于valid_window_count除以6。")

    history_ready = history.get("history_ready")
    if not isinstance(history_ready, bool):
        errors.append("history_60m.history_ready必须为布尔值。")
    elif valid_window_count is not None and history_ready != (valid_window_count >= 5):
        errors.append("history_60m.history_ready必须与至少五个有效历史窗口保持一致。")

    history_water = history.get("water_quality")
    _exact_fields(history_water, set(CORE_WATER_FIELDS), "history_60m.water_quality", errors)
    if isinstance(history_water, dict) and set(CORE_WATER_FIELDS).issubset(history_water):
        for name in CORE_WATER_FIELDS:
            statistic = history_water.get(name)
            _exact_fields(
                statistic,
                HISTORY_WATER_STATISTIC_FIELDS,
                f"history_60m.water_quality.{name}",
                errors,
            )
            if not isinstance(statistic, dict) or not HISTORY_WATER_STATISTIC_FIELDS.issubset(statistic):
                continue
            values = _six_slots(
                statistic.get("window_means"),
                f"history_60m.water_quality.{name}.window_means",
                errors,
            )
            valid_count = statistic.get("valid_window_count")
            if not isinstance(valid_count, int) or isinstance(valid_count, bool) or not 0 <= valid_count <= 6:
                errors.append(f"history_60m.water_quality.{name}.valid_window_count必须是0至6的整数。")
            elif values is not None and valid_count != _count_non_null(values):
                errors.append(f"history_60m.water_quality.{name}.valid_window_count与非空均值数量不一致。")
            pattern = statistic.get("temporal_pattern")
            if pattern not in WATER_TEMPORAL_PATTERNS:
                errors.append(f"history_60m.water_quality.{name}.temporal_pattern无效。")
            elif history_ready is False and pattern != "insufficient_history":
                errors.append(f"历史不足时history_60m.water_quality.{name}.temporal_pattern必须为insufficient_history。")
            consecutive = statistic.get("consecutive_shift_windows")
            if not isinstance(consecutive, int) or isinstance(consecutive, bool) or not 0 <= consecutive <= 6:
                errors.append(f"history_60m.water_quality.{name}.consecutive_shift_windows必须是0至6的整数。")
            elif isinstance(valid_count, int) and consecutive > valid_count:
                errors.append(f"history_60m.water_quality.{name}.consecutive_shift_windows不得超过有效窗口数。")

    history_heart = history.get("heart_rate")
    _exact_fields(history_heart, HISTORY_HEART_RATE_FIELDS, "history_60m.heart_rate", errors)
    if isinstance(history_heart, dict) and HISTORY_HEART_RATE_FIELDS.issubset(history_heart):
        for field in ("group_median_bpms", "group_abnormal_ratios", "valid_oyster_counts"):
            _six_slots(
                history_heart.get(field),
                f"history_60m.heart_rate.{field}",
                errors,
            )
        group_pattern = history_heart.get("temporal_pattern")
        if group_pattern not in HEART_TEMPORAL_PATTERNS:
            errors.append("history_60m.heart_rate.temporal_pattern无效。")
        elif history_ready is False and group_pattern != "insufficient_history":
            errors.append("历史不足时history_60m.heart_rate.temporal_pattern必须为insufficient_history。")
        group_consecutive = history_heart.get("consecutive_abnormal_windows")
        if not isinstance(group_consecutive, int) or isinstance(group_consecutive, bool) or not 0 <= group_consecutive <= 6:
            errors.append("history_60m.heart_rate.consecutive_abnormal_windows必须是0至6的整数。")
        elif valid_window_count is not None and group_consecutive > valid_window_count:
            errors.append("history_60m.heart_rate.consecutive_abnormal_windows不得超过有效窗口数。")

        individuals = history_heart.get("individuals")
        if not isinstance(individuals, list) or len(individuals) != 8:
            errors.append("history_60m.heart_rate.individuals必须包含8只牡蛎。")
        else:
            ids: list[str] = []
            for index, item in enumerate(individuals):
                _exact_fields(
                    item,
                    HISTORY_INDIVIDUAL_FIELDS,
                    f"history_60m.heart_rate.individuals[{index}]",
                    errors,
                )
                if not isinstance(item, dict) or not HISTORY_INDIVIDUAL_FIELDS.issubset(item):
                    continue
                ids.append(str(item.get("oyster_id")))
                values = _six_slots(
                    item.get("bpm_means"),
                    f"history_60m.heart_rate.individuals[{index}].bpm_means",
                    errors,
                )
                valid_count = item.get("valid_window_count")
                if not isinstance(valid_count, int) or isinstance(valid_count, bool) or not 0 <= valid_count <= 6:
                    errors.append(f"history_60m.heart_rate.individuals[{index}].valid_window_count必须是0至6的整数。")
                elif values is not None and valid_count != _count_non_null(values):
                    errors.append(f"history_60m.heart_rate.individuals[{index}].valid_window_count与非空均值数量不一致。")
                pattern = item.get("temporal_pattern")
                if pattern not in HEART_TEMPORAL_PATTERNS:
                    errors.append(f"history_60m.heart_rate.individuals[{index}].temporal_pattern无效。")
                elif history_ready is False and pattern != "insufficient_history":
                    errors.append(f"历史不足时history_60m.heart_rate.individuals[{index}].temporal_pattern必须为insufficient_history。")
                consecutive = item.get("consecutive_abnormal_windows")
                if not isinstance(consecutive, int) or isinstance(consecutive, bool) or not 0 <= consecutive <= 6:
                    errors.append(f"history_60m.heart_rate.individuals[{index}].consecutive_abnormal_windows必须是0至6的整数。")
                elif isinstance(valid_count, int) and consecutive > valid_count:
                    errors.append(f"history_60m.heart_rate.individuals[{index}].consecutive_abnormal_windows不得超过有效窗口数。")
            if set(ids) != EXPECTED_OYSTER_IDS or len(set(ids)) != 8:
                errors.append("history_60m.heart_rate.individuals必须且只能包含O01至O08。")


def _validate_payload(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    unknown_top = sorted(set(payload) - TOP_LEVEL_FIELDS)
    missing_top = sorted(TOP_LEVEL_FIELDS - set(payload))
    if unknown_top:
        errors.append(f"未知顶层字段：{', '.join(unknown_top)}。")
    if missing_top:
        errors.append(f"缺少顶层字段：{', '.join(missing_top)}。")
    if errors:
        return errors

    if payload.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version必须为{SCHEMA_VERSION}。")
    if payload.get("tank_id") != "tank01":
        errors.append("tank_id必须为tank01。")
    if payload.get("data_source") not in {"live", "replay"}:
        errors.append("data_source必须为live或replay。")
    if not isinstance(payload.get("force_full_analysis"), bool):
        errors.append("force_full_analysis必须为布尔值。")

    window_start: datetime | None = None
    window = payload.get("window")
    _exact_fields(window, WINDOW_FIELDS, "window", errors)
    if isinstance(window, dict) and WINDOW_FIELDS.issubset(window):
        if window.get("duration_seconds") != 600:
            errors.append("window.duration_seconds必须为600秒。")
        if window.get("boundary") != "left_closed_right_open":
            errors.append("window.boundary必须为left_closed_right_open。")
        try:
            start = _parse_time(window.get("window_start"))
            end = _parse_time(window.get("window_end"))
            window_start = start
            if (end - start).total_seconds() != 600:
                errors.append("window起止时间必须恰好相差600秒。")
        except (TypeError, ValueError) as exc:
            errors.append(f"window时间无效：{exc}。")

    try:
        _parse_time(payload.get("generated_at"))
    except (TypeError, ValueError) as exc:
        errors.append(f"generated_at无效：{exc}。")

    water = payload.get("water_quality")
    if not isinstance(water, dict):
        errors.append("water_quality必须是对象。")
    else:
        missing_water = sorted(set(CORE_WATER_FIELDS) - set(water))
        allowed_water = set(CORE_WATER_FIELDS) | {
            "dissolved_oxygen_saturation_pct",
            "do_probe_temperature_c",
            "conductivity_ms_cm",
            "tds_mg_l",
        }
        unknown_water = sorted(set(water) - allowed_water)
        if missing_water:
            errors.append(f"water_quality缺少核心字段：{', '.join(missing_water)}。")
        if unknown_water:
            errors.append(f"water_quality包含未知字段：{', '.join(unknown_water)}。")
        for name, statistic in water.items():
            _exact_fields(statistic, STATISTIC_FIELDS, f"water_quality.{name}", errors)

    heart_rate = payload.get("heart_rate")
    _exact_fields(heart_rate, HEART_RATE_FIELDS, "heart_rate", errors)
    if isinstance(heart_rate, dict) and HEART_RATE_FIELDS.issubset(heart_rate):
        if heart_rate.get("expected_oyster_count") != 8:
            errors.append("heart_rate.expected_oyster_count必须为8。")
        if heart_rate.get("minimum_valid_oyster_count") != 6:
            errors.append("heart_rate.minimum_valid_oyster_count必须为6。")
        individuals = heart_rate.get("individuals")
        if not isinstance(individuals, list) or len(individuals) != 8:
            errors.append("heart_rate.individuals必须包含8只牡蛎。")
        else:
            ids: list[str] = []
            for index, item in enumerate(individuals):
                _exact_fields(item, INDIVIDUAL_FIELDS, f"heart_rate.individuals[{index}]", errors)
                if isinstance(item, dict):
                    ids.append(str(item.get("oyster_id")))
            if set(ids) != EXPECTED_OYSTER_IDS or len(set(ids)) != 8:
                errors.append("heart_rate.individuals必须且只能包含O01至O08。")

    _validate_history_60m(payload.get("history_60m"), window_start, errors)
    _exact_fields(payload.get("data_quality"), DATA_QUALITY_FIELDS, "data_quality", errors)
    _exact_fields(payload.get("event_context"), EVENT_FIELDS, "event_context", errors)
    return errors


def _input_error(window_id: str, message: str) -> dict[str, Any]:
    return {
        "window_id": window_id or "unknown",
        "analysis_route": "INPUT_ERROR",
        "status": "input_error",
        "full_analysis_required": False,
        "summary": message,
        "action": "检查服务器窗口生成程序和JSON协议版本后重新提交。",
        "trigger_reasons": ["input:contract_error"],
        "event_context_used": False,
        "eligible_for_detection_metric": False,
        "contexts": {"water_quality": "", "physiological": "", "sensor": "", "adjudication": ""},
        "rag_queries": {"water_quality": "", "physiological": "", "sensor": "", "adjudication": ""},
    }


WATER_TRANSITION_TOLERANCES = {
    "temperature_c": 0.1,
    "salinity_ppt": 0.1,
    "ph": 0.02,
    "dissolved_oxygen_mg_l": 0.1,
}


def _last_valid(values: Any) -> float | None:
    if not isinstance(values, list):
        return None
    for value in reversed(values):
        if value is not None:
            return float(value)
    return None


def _water_transition_relation(history_pattern: str, current_direction: str) -> str:
    if history_pattern == "progressive_fall":
        if current_direction == "rise":
            return "reverses_history"
        if current_direction == "fall":
            return "continues_history"
        if current_direction == "stable":
            return "stable_after_history"
    if history_pattern == "progressive_rise":
        if current_direction == "fall":
            return "reverses_history"
        if current_direction == "rise":
            return "continues_history"
        if current_direction == "stable":
            return "stable_after_history"
    return "not_applicable"


def _build_current_vs_previous(payload: dict[str, Any]) -> dict[str, Any]:
    history = payload["history_60m"]
    water_transitions: dict[str, Any] = {}
    for name in CORE_WATER_FIELDS:
        history_statistic = history["water_quality"][name]
        previous = _last_valid(history_statistic["window_means"])
        current_raw = payload["water_quality"][name]["mean"]
        current = float(current_raw) if current_raw is not None else None
        tolerance = WATER_TRANSITION_TOLERANCES[name]
        if previous is None or current is None:
            delta = None
            direction = "unavailable"
        else:
            delta = current - previous
            direction = "rise" if delta > tolerance else "fall" if delta < -tolerance else "stable"
        history_pattern = str(history_statistic["temporal_pattern"])
        water_transitions[name] = {
            "previous_mean": previous,
            "current_mean": current,
            "delta": delta,
            "current_direction": direction,
            "history_pattern": history_pattern,
            "relation_to_history": _water_transition_relation(history_pattern, direction),
        }

    history_heart = history["heart_rate"]
    previous_ratio = _last_valid(history_heart["group_abnormal_ratios"])
    previous_valid_count_raw = _last_valid(history_heart["valid_oyster_counts"])
    current_ratio = float(payload["heart_rate"]["abnormal_ratio"])
    current_valid_count = int(payload["heart_rate"]["valid_oyster_count"])
    current_abnormal_count = int(payload["heart_rate"]["abnormal_oyster_count"])
    if previous_ratio is None:
        ratio_delta = None
        current_direction = "unavailable"
    else:
        ratio_delta = current_ratio - previous_ratio
        current_direction = (
            "recovering"
            if ratio_delta <= -0.125
            else "worsening"
            if ratio_delta >= 0.125
            else "stable"
        )
    history_pattern = str(history_heart["temporal_pattern"])
    if history_pattern in {"persistent_elevated", "persistent_depressed"}:
        relation = "reverses_history" if current_direction == "recovering" else "continues_history"
    else:
        relation = "not_applicable"
    previous_abnormal_count = None
    if previous_ratio is not None and previous_valid_count_raw is not None:
        previous_abnormal_count = int(round(previous_ratio * previous_valid_count_raw))
    supported_duration_minutes = int(history_heart["consecutive_abnormal_windows"]) * 10
    if (
        previous_ratio is not None
        and previous_ratio >= 0.25
        and current_ratio >= 0.25
        and current_direction != "recovering"
    ):
        supported_duration_minutes += 10
    heart_transition = {
        "previous_abnormal_ratio": previous_ratio,
        "current_abnormal_ratio": current_ratio,
        "abnormal_ratio_delta": ratio_delta,
        "previous_abnormal_count": previous_abnormal_count,
        "current_abnormal_count": current_abnormal_count,
        "current_valid_oyster_count": current_valid_count,
        "current_direction": current_direction,
        "history_pattern": history_pattern,
        "relation_to_history": relation,
        "supported_persistent_duration_minutes": supported_duration_minutes,
    }
    return {
        "water_quality": water_transitions,
        "heart_rate": heart_transition,
    }


def _build_contexts(payload: dict[str, Any], decision_core: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    event = payload["event_context"]
    event_visible = bool(event["present"] and event["visible_to_agents"])
    event_for_context = event if event_visible else None
    history = payload["history_60m"]
    current_vs_previous = _build_current_vs_previous(payload)
    history_meta = {
        "history_start": history["history_start"],
        "history_end": history["history_end"],
        "expected_window_count": history["expected_window_count"],
        "valid_window_count": history["valid_window_count"],
        "coverage_ratio": history["coverage_ratio"],
        "history_ready": history["history_ready"],
        "window_end_times": history["window_end_times"],
    }

    water_context: dict[str, Any] = {
        "window_id": payload["window_id"],
        "window": payload["window"],
        "core_water_quality": {name: payload["water_quality"][name] for name in CORE_WATER_FIELDS},
        "auxiliary_consistency_fields": {
            name: payload["water_quality"][name]
            for name in ("conductivity_ms_cm", "tds_mg_l")
            if name in payload["water_quality"]
        },
        "history_60m": {
            **history_meta,
            "water_quality": history["water_quality"],
        },
        "current_vs_previous": current_vs_previous["water_quality"],
    }
    if event_for_context is not None:
        water_context["registered_event_context"] = event_for_context

    physio_context = {
        "window_id": payload["window_id"],
        "heart_rate": payload["heart_rate"],
        "history_60m": {
            **history_meta,
            "heart_rate": history["heart_rate"],
        },
        "current_vs_previous": current_vs_previous["heart_rate"],
        "boundary": "不得依据水质、事件或病原信息解释心率原因。",
    }
    sensor_context = {
        "window_id": payload["window_id"],
        "data_quality": payload["data_quality"],
        "water_channel_quality": {
            name: {
                "mean": statistic.get("mean"),
                "valid_count": statistic.get("valid_count"),
                "expected_count": statistic.get("expected_count"),
                "missing_rate": statistic.get("missing_rate"),
                "quality_flag": statistic.get("quality_flag"),
                "change_flag": statistic.get("change_flag"),
            }
            for name, statistic in payload["water_quality"].items()
        },
        "heart_rate_channel_quality": [
            {
                "oyster_id": item["oyster_id"],
                "valid_minutes": item["valid_minutes"],
                "missing_rate": item["missing_rate"],
                "signal_quality": item["signal_quality"],
                "quality_flag": item["quality_flag"],
            }
            for item in payload["heart_rate"]["individuals"]
        ],
        "history_60m": {
            **history_meta,
            "data_quality": history["data_quality"],
            "water_channel_history_quality": {
                name: {
                    "valid_window_count": statistic["valid_window_count"],
                    "temporal_pattern": statistic["temporal_pattern"],
                }
                for name, statistic in history["water_quality"].items()
            },
            "heart_rate_channel_history_quality": [
                {
                    "oyster_id": item["oyster_id"],
                    "valid_window_count": item["valid_window_count"],
                }
                for item in history["heart_rate"]["individuals"]
            ],
        },
    }
    adjudication_context: dict[str, Any] = {
        "window_id": payload["window_id"],
        "deterministic_route": decision_core["analysis_route"],
        "trigger_reasons": decision_core["trigger_reasons"],
        "event_context_used": event_visible,
        "eligible_for_detection_metric": not event_visible,
        "history_60m": {
            **history_meta,
            "water_temporal_patterns": {
                name: {
                    "temporal_pattern": statistic["temporal_pattern"],
                    "consecutive_shift_windows": statistic["consecutive_shift_windows"],
                }
                for name, statistic in history["water_quality"].items()
            },
            "heart_rate_temporal_pattern": history["heart_rate"]["temporal_pattern"],
            "heart_rate_consecutive_abnormal_windows": history["heart_rate"]["consecutive_abnormal_windows"],
        },
        "current_vs_previous": current_vs_previous,
    }
    if event_for_context is not None:
        adjudication_context["registered_event_context"] = event_for_context

    contexts = {
        "water_quality": json.dumps(water_context, ensure_ascii=False, sort_keys=True),
        "physiological": json.dumps(physio_context, ensure_ascii=False, sort_keys=True),
        "sensor": json.dumps(sensor_context, ensure_ascii=False, sort_keys=True),
        "adjudication": json.dumps(adjudication_context, ensure_ascii=False, sort_keys=True),
    }

    water_patterns = [
        f"{name}:{payload['water_quality'][name]['change_flag']}"
        for name in CORE_WATER_FIELDS
        if payload["water_quality"][name]["change_flag"] != "stable"
    ]
    water_history_patterns = [
        f"{name}:{history['water_quality'][name]['temporal_pattern']}"
        for name in CORE_WATER_FIELDS
        if history["water_quality"][name]["temporal_pattern"]
        not in {"stable", "insufficient_history"}
    ]
    heart_history_pattern = history["heart_rate"]["temporal_pattern"]
    rag_queries = {
        "water_quality": "牡蛎养殖水质变化解释；" + (
            "；".join([*water_patterns, *water_history_patterns])
            if water_patterns or water_history_patterns
            else "稳定窗口与稳定短期趋势"
        ),
        "physiological": (
            "牡蛎个体心率稳健基线与群体响应；"
            f"方向={payload['heart_rate']['group_direction']}；"
            f"异常比例={payload['heart_rate']['abnormal_ratio']}；"
            f"短期时间模式={heart_history_pattern}"
        ),
        "sensor": "连续监测传感器可信性；" + (
            "；".join([*payload["data_quality"]["flags"], *history["data_quality"]["aggregated_flags"]])
            if payload["data_quality"]["flags"] or history["data_quality"]["aggregated_flags"]
            else "当前及历史无质量标记"
        ),
        "adjudication": (
            "领域隔离证据仲裁、证据不足、传感器优先、短期时间模式、"
            "持续变化、先后关系不等于因果和人工复核规则"
        ),
    }
    return contexts, rag_queries


def evaluate_window(value: str | dict[str, Any]) -> dict[str, Any]:
    payload, parse_error = _parse_payload(value)
    if parse_error:
        return _input_error("unknown", parse_error)
    assert payload is not None

    validation_errors = _validate_payload(payload)
    if validation_errors:
        return _input_error(str(payload.get("window_id") or "unknown"), " ".join(validation_errors))

    water_reasons: list[str] = []
    physio_reasons: list[str] = []
    sensor_reasons: list[str] = []

    data_quality = payload["data_quality"]
    for flag in data_quality["flags"]:
        sensor_reasons.append(f"data_quality:{flag}")
    if not data_quality["window_valid"]:
        sensor_reasons.append("data_quality:window_invalid")
    if not data_quality["water_quality_valid"]:
        sensor_reasons.append("data_quality:water_quality_invalid")
    if not data_quality["heart_rate_valid"]:
        sensor_reasons.append("data_quality:heart_rate_invalid")

    for name in CORE_WATER_FIELDS:
        statistic = payload["water_quality"][name]
        quality = statistic["quality_flag"]
        change = statistic["change_flag"]
        mean_value = statistic["mean"]
        if quality in {"poor", "missing"}:
            sensor_reasons.append(f"{name}:quality_{quality}")
        if change in {"spike", "stuck"}:
            sensor_reasons.append(f"{name}:{change}")
        if change in {"shift", "drift"} and quality in {"good", "usable"}:
            water_reasons.append(f"{name}:{change}")
        robust_z = statistic["baseline_robust_z"]
        if robust_z is not None and abs(float(robust_z)) >= 3.0 and quality in {"good", "usable"}:
            water_reasons.append(f"{name}:baseline_robust_z")
        if mean_value is not None:
            lower, upper = PHYSICAL_RANGES[name]
            if float(mean_value) < lower or float(mean_value) > upper:
                sensor_reasons.append(f"{name}:gross_range")

    heart_rate = payload["heart_rate"]
    if heart_rate["valid_oyster_count"] < heart_rate["minimum_valid_oyster_count"]:
        sensor_reasons.append("heart_rate:valid_oysters_below_minimum")
    poor_channels = sum(
        item["quality_flag"] in {"poor", "missing"}
        for item in heart_rate["individuals"]
    )
    if poor_channels >= 3:
        sensor_reasons.append("heart_rate:multiple_low_quality_channels")

    if (
        heart_rate["baseline_ready"]
        and data_quality["heart_rate_valid"]
        and heart_rate["valid_oyster_count"] >= heart_rate["minimum_valid_oyster_count"]
        and heart_rate["abnormal_oyster_count"] >= 2
        and heart_rate["abnormal_ratio"] >= 0.25
    ):
        physio_reasons.append("heart_rate:abnormal_ratio")

    history = payload["history_60m"]
    if history["history_ready"]:
        for name in CORE_WATER_FIELDS:
            statistic = history["water_quality"][name]
            pattern = statistic["temporal_pattern"]
            consecutive = statistic["consecutive_shift_windows"]
            progressive = pattern in {"progressive_rise", "progressive_fall"}
            persistent = pattern == "persistent_shift" and consecutive >= 2
            if progressive or persistent:
                water_reasons.append(f"history_60m:{name}:{pattern}")

        history_heart = history["heart_rate"]
        heart_pattern = history_heart["temporal_pattern"]
        if (
            heart_rate["baseline_ready"]
            and data_quality["heart_rate_valid"]
            and heart_pattern in {"persistent_elevated", "persistent_depressed"}
            and history_heart["consecutive_abnormal_windows"] >= 2
        ):
            physio_reasons.append(f"history_60m:heart_rate:{heart_pattern}")

    water_reasons = list(dict.fromkeys(water_reasons))
    physio_reasons = list(dict.fromkeys(physio_reasons))
    sensor_reasons = list(dict.fromkeys(sensor_reasons))
    event = payload["event_context"]
    event_visible = bool(event["present"] and event["visible_to_agents"])

    evidence_groups = sum(bool(group) for group in (water_reasons, physio_reasons, sensor_reasons))
    if payload["force_full_analysis"]:
        route = "FULL_ANALYSIS_FORCED"
        reasons = ["control:force_full_analysis", *water_reasons, *physio_reasons, *sensor_reasons]
    elif evidence_groups >= 2:
        route = "FULL_ANALYSIS_COMBINED"
        reasons = [*water_reasons, *physio_reasons, *sensor_reasons]
    elif water_reasons:
        route = "FULL_ANALYSIS_WATER"
        reasons = water_reasons
    elif physio_reasons:
        route = "FULL_ANALYSIS_PHYSIO"
        reasons = physio_reasons
    elif sensor_reasons:
        route = "FULL_ANALYSIS_SENSOR"
        reasons = sensor_reasons
    elif event_visible:
        route = "FULL_ANALYSIS_EVENT"
        reasons = ["context:visible_event"]
    elif not heart_rate["baseline_ready"]:
        route = "BASELINE_BUILDING"
        reasons = ["heart_rate:baseline_not_ready"]
    else:
        route = "FAST_PATH_NORMAL"
        reasons = []

    full_analysis_required = route.startswith("FULL_ANALYSIS_")
    if route == "FAST_PATH_NORMAL":
        status = "normal"
        summary = "当前窗口数据质量合格，未触发水质、生理或传感器复核规则。"
        action = "保持常规监测。"
    elif route == "BASELINE_BUILDING":
        status = "not_assessed"
        summary = "个体心率基线尚未满足最低历史数据要求，本窗口不作生理异常判断。"
        action = "继续采集质量合格且无事件的历史窗口以建立个体基线。"
    else:
        status = "not_assessed"
        summary = "确定性入口规则已触发完整多智能体分析，当前尚未形成仲裁结论。"
        action = "等待领域分析与仲裁结果。"

    decision = {
        "window_id": payload["window_id"],
        "analysis_route": route,
        "status": status,
        "full_analysis_required": full_analysis_required,
        "summary": summary,
        "action": action,
        "trigger_reasons": reasons,
        "event_context_used": event_visible,
        "eligible_for_detection_metric": not event_visible,
    }
    contexts, rag_queries = _build_contexts(payload, decision)
    decision["contexts"] = contexts
    decision["rag_queries"] = rag_queries
    return decision


def build_quick_result(payload: dict[str, Any] | None, decision: dict[str, Any]) -> dict[str, Any]:
    status = decision["status"]
    if status == "normal":
        risk_type = "none"
        evidence_strength = "high"
    elif status == "input_error":
        risk_type = "insufficient_evidence"
        evidence_strength = "low"
    else:
        risk_type = "insufficient_evidence"
        evidence_strength = "low"

    data_source = "live"
    force_full_analysis = False
    if isinstance(payload, dict):
        data_source = payload.get("data_source") if payload.get("data_source") in {"live", "replay"} else "live"
        force_full_analysis = bool(payload.get("force_full_analysis", False))

    return {
        "schema_version": RESULT_SCHEMA_VERSION,
        "window_id": decision["window_id"],
        "analysis_route": decision["analysis_route"],
        "status": status,
        "risk_type": risk_type,
        "evidence_strength": evidence_strength,
        "summary": decision["summary"],
        "action": decision["action"],
        "needs_human_review": status == "input_error",
        "event_context_used": decision["event_context_used"],
        "eligible_for_detection_metric": decision["eligible_for_detection_metric"],
        "trigger_reasons": decision["trigger_reasons"],
        "evidence": [],
        "agent_outputs": {},
        "memory_candidate": None,
        "processing": {
            "data_source": data_source,
            "force_full_analysis": force_full_analysis,
            "llm_invoked": False,
            "llm_call_count": 0,
        },
    }


def main(window_payload: str) -> dict[str, Any]:
    payload, _ = _parse_payload(window_payload)
    decision = evaluate_window(window_payload)
    result = build_quick_result(payload, decision)
    return {
        "window_id": result["window_id"],
        "analysis_route": result["analysis_route"],
        "status": result["status"],
        "summary": result["summary"],
        "action": result["action"],
        "result_json": json.dumps(result, ensure_ascii=False, separators=(",", ":")),
    }


def _set_window_identity(payload: dict[str, Any], suffix: str) -> None:
    payload["window_id"] = f"tank01_20260720T020000Z_{suffix}"
    payload["data_source"] = "replay"


def build_fixture_variants(normal: dict[str, Any]) -> dict[str, dict[str, Any]]:
    variants: dict[str, dict[str, Any]] = {}

    do_shift = copy.deepcopy(normal)
    _set_window_identity(do_shift, "do_shift")
    do_stat = do_shift["water_quality"]["dissolved_oxygen_mg_l"]
    do_stat.update({"mean": 4.7, "min": 4.2, "max": 5.3, "std": 0.36, "slope_per_min": -0.12, "baseline_robust_z": -3.4, "change_flag": "shift"})
    variants["dimas_window_do_shift.json"] = do_shift

    heart_shift = copy.deepcopy(normal)
    _set_window_identity(heart_shift, "heart_rate_shift")
    heart_shift["heart_rate"].update({
        "abnormal_oyster_count": 4,
        "abnormal_ratio": 0.5,
        "median_robust_z": 2.6,
        "group_direction": "elevated",
    })
    for item in heart_shift["heart_rate"]["individuals"][:4]:
        baseline = float(item["baseline_bpm"])
        item.update({
            "bpm_mean": round(baseline + 10.0, 2),
            "bpm_min": round(baseline + 8.0, 2),
            "bpm_max": round(baseline + 12.0, 2),
            "bpm_std": 1.3,
            "deviation_pct": round(1000.0 / baseline, 2),
            "robust_z": 3.1,
            "direction": "elevated",
            "abnormal": True,
        })
    variants["dimas_window_heart_rate_shift.json"] = heart_shift

    sensor_fault = copy.deepcopy(normal)
    _set_window_identity(sensor_fault, "sensor_fault")
    sensor_fault["water_quality"]["salinity_ppt"].update({
        "mean": 42.0,
        "min": 24.9,
        "max": 48.0,
        "std": 8.1,
        "slope_per_min": 2.4,
        "quality_flag": "poor",
        "baseline_robust_z": 8.0,
        "change_flag": "spike",
    })
    sensor_fault["data_quality"].update({
        "water_quality_valid": False,
        "flags": ["salinity_conductivity_inconsistent"],
    })
    variants["dimas_window_sensor_fault.json"] = sensor_fault

    missing = copy.deepcopy(normal)
    _set_window_identity(missing, "missing")
    missing["water_quality"]["dissolved_oxygen_mg_l"].update({
        "mean": None,
        "min": None,
        "max": None,
        "std": None,
        "slope_per_min": None,
        "valid_count": 0,
        "missing_rate": 1.0,
        "quality_flag": "missing",
        "baseline_robust_z": None,
        "change_flag": "unknown",
    })
    missing["heart_rate"].update({
        "valid_oyster_count": 4,
        "abnormal_oyster_count": 0,
        "abnormal_ratio": 0.0,
        "median_robust_z": None,
        "group_direction": "unknown",
    })
    for item in missing["heart_rate"]["individuals"][4:]:
        item.update({
            "bpm_mean": None,
            "bpm_min": None,
            "bpm_max": None,
            "bpm_std": None,
            "valid_minutes": 0,
            "missing_rate": 1.0,
            "signal_quality": None,
            "quality_flag": "missing",
            "deviation_pct": None,
            "robust_z": None,
            "direction": "unknown",
            "abnormal": False,
        })
    missing["data_quality"].update({
        "water_quality_valid": False,
        "heart_rate_valid": False,
        "flags": ["water_channel_missing", "heart_rate_channels_below_minimum"],
    })
    variants["dimas_window_missing.json"] = missing

    event_hidden = copy.deepcopy(normal)
    _set_window_identity(event_hidden, "event_hidden")
    event_hidden["water_quality"]["salinity_ppt"].update({
        "mean": 21.8,
        "min": 20.9,
        "max": 23.0,
        "std": 0.64,
        "slope_per_min": -0.24,
        "baseline_robust_z": -3.2,
        "change_flag": "shift",
    })
    event_hidden["event_context"] = {
        "present": True,
        "visible_to_agents": False,
        "event_id": "EVT-HIDDEN-001",
        "event_type": "freshwater_addition",
        "phase": "during",
        "event_start": "2026-07-20T02:02:00Z",
        "event_end": "2026-07-20T02:08:00Z",
        "note": "隐藏事件说明_不可泄漏",
    }
    variants["dimas_window_event_hidden.json"] = event_hidden

    event_visible = copy.deepcopy(normal)
    _set_window_identity(event_visible, "event_visible")
    event_visible["force_full_analysis"] = True
    event_visible["event_context"] = {
        "present": True,
        "visible_to_agents": True,
        "event_id": "EVT-VISIBLE-001",
        "event_type": "partial_water_change",
        "phase": "during",
        "event_start": "2026-07-20T02:01:00Z",
        "event_end": "2026-07-20T02:09:00Z",
        "note": "解释评价使用的部分换水记录",
    }
    variants["dimas_window_event_visible.json"] = event_visible
    return variants


def write_fixture_variants(normal: dict[str, Any], output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    generated: list[Path] = []
    for name, payload in build_fixture_variants(normal).items():
        path = output_dir / name
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        generated.append(path)
    return generated


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    fixture_dir = root / "tests" / "fixtures"
    normal_fixture = json.loads((fixture_dir / "dimas_window_normal.json").read_text(encoding="utf-8"))
    for generated_path in write_fixture_variants(normal_fixture, fixture_dir):
        print(generated_path)
