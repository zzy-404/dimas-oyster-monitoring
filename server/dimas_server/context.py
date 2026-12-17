"""历史 60 分钟、长期基线与完整模型输入装配。"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime, timedelta
import statistics
from typing import Any, Iterable, Sequence

from .aggregation import (
    parse_utc_text,
    require_minute_start,
    require_utc,
    utc_text,
)
from .contracts import CORE_WATER_FIELDS, OYSTER_IDS


HISTORY_WINDOW_COUNT = 6
HISTORY_READY_MINIMUM = 5
WATER_TREND_TOLERANCES = {
    "temperature_c": 0.1,
    "salinity_ppt": 0.1,
    "ph": 0.02,
    "dissolved_oxygen_mg_l": 0.1,
}
HISTORY_FLAG_ORDER = (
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
)


class ContextError(ValueError):
    """历史、基线或装配输入不满足确定性约束。"""


@dataclass(frozen=True, slots=True)
class BaselinePolicy:
    policy_version: str = "baseline-pretest-0.2-independent-spans"
    rolling_horizon_hours: int = 168
    initial_span_hours: int = 24
    minimum_candidate_windows: int = 116
    robust_z_threshold: float = 3.0
    heart_mad_floor_bpm: float = 1.0
    temperature_mad_floor: float = 0.1
    salinity_mad_floor: float = 0.1
    ph_mad_floor: float = 0.02
    dissolved_oxygen_mad_floor: float = 0.1
    minimum_ready_oysters: int = 6

    def __post_init__(self) -> None:
        if not self.policy_version.strip():
            raise ContextError("policy_version不得为空")
        if self.rolling_horizon_hours < self.initial_span_hours:
            raise ContextError("滚动基线范围不得短于初始覆盖时长")
        if self.initial_span_hours <= 0 or self.minimum_candidate_windows <= 0:
            raise ContextError("基线时间和候选数必须为正数")
        if self.robust_z_threshold <= 0:
            raise ContextError("稳健Z阈值必须大于0")
        if not 1 <= self.minimum_ready_oysters <= 8:
            raise ContextError("最低就绪牡蛎数必须在1至8之间")
        if self.heart_mad_floor_bpm <= 0:
            raise ContextError("心率MAD下限必须大于0")
        if any(value <= 0 for value in self.mad_floors().values()):
            raise ContextError("水质MAD下限必须全部大于0")

    def mad_floors(self) -> dict[str, float]:
        return {
            "temperature_c": self.temperature_mad_floor,
            "salinity_ppt": self.salinity_mad_floor,
            "ph": self.ph_mad_floor,
            "dissolved_oxygen_mg_l": self.dissolved_oxygen_mad_floor,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_version": self.policy_version,
            "rolling_horizon_hours": self.rolling_horizon_hours,
            "initial_span_hours": self.initial_span_hours,
            "minimum_candidate_windows": self.minimum_candidate_windows,
            "robust_z_threshold": self.robust_z_threshold,
            "heart_mad_floor_bpm": self.heart_mad_floor_bpm,
            "water_mad_floors": self.mad_floors(),
            "minimum_ready_oysters": self.minimum_ready_oysters,
        }


@dataclass(frozen=True, slots=True)
class WindowAssembly:
    payload: dict[str, Any]
    baseline_snapshot: dict[str, Any]


def _ordered_flags(flags: Iterable[str]) -> list[str]:
    values = set(flags)
    ordered = [flag for flag in HISTORY_FLAG_ORDER if flag in values]
    ordered.extend(sorted(values - set(HISTORY_FLAG_ORDER)))
    return ordered


def _slope_per_hour(points: Sequence[tuple[int, float]]) -> float | None:
    if len(points) < 2:
        return None
    xs = [index / 6.0 for index, _ in points]
    ys = [value for _, value in points]
    x_mean = statistics.fmean(xs)
    y_mean = statistics.fmean(ys)
    denominator = sum((x - x_mean) ** 2 for x in xs)
    if denominator == 0:
        return None
    numerator = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys))
    return round(numerator / denominator, 6)


def _trailing_true(values: Sequence[bool | None]) -> int:
    count = 0
    for value in reversed(values):
        if value is not True:
            break
        count += 1
    return count


def _water_pattern(
    values: Sequence[float | None],
    change_flags: Sequence[str | None],
    history_ready: bool,
    tolerance: float,
) -> tuple[str, int]:
    valid_count = sum(value is not None for value in values)
    shifted = [
        flag in {"shift", "drift"} if flag is not None else None
        for flag in change_flags
    ]
    consecutive_shift = _trailing_true(shifted)
    if not history_ready or valid_count < HISTORY_READY_MINIMUM:
        return "insufficient_history", consecutive_shift

    points = [(index, float(value)) for index, value in enumerate(values) if value is not None]
    slope = _slope_per_hour(points)
    rise_votes = 0
    fall_votes = 0
    for index in range(len(values) - 1):
        left = values[index]
        right = values[index + 1]
        if left is None or right is None:
            continue
        difference = float(right) - float(left)
        if difference > tolerance:
            rise_votes += 1
        elif difference < -tolerance:
            fall_votes += 1

    if slope is not None and slope > tolerance and rise_votes >= 3 and fall_votes == 0:
        return "progressive_rise", consecutive_shift
    if slope is not None and slope < -tolerance and fall_votes >= 3 and rise_votes == 0:
        return "progressive_fall", consecutive_shift
    if consecutive_shift >= 2:
        return "persistent_shift", consecutive_shift
    if rise_votes and fall_votes:
        return "variable", consecutive_shift
    return "stable", consecutive_shift


def _heart_pattern(
    directions: Sequence[str | None],
    abnormal_flags: Sequence[bool | None],
    history_ready: bool,
) -> tuple[str, int]:
    eligible_count = sum(direction is not None for direction in directions)
    consecutive = _trailing_true(abnormal_flags)
    if not history_ready or eligible_count < HISTORY_READY_MINIMUM:
        return "insufficient_history", consecutive

    if (
        len(abnormal_flags) >= 3
        and abnormal_flags[-1] is False
        and abnormal_flags[-2] is True
        and abnormal_flags[-3] is True
        and directions[-2] == directions[-3]
        and directions[-2] in {"elevated", "depressed"}
    ):
        return "recovering", consecutive

    if consecutive >= 2:
        trailing_directions = {
            direction
            for direction in directions[-consecutive:]
            if direction in {"elevated", "depressed"}
        }
        if trailing_directions == {"elevated"}:
            return "persistent_elevated", consecutive
        if trailing_directions == {"depressed"}:
            return "persistent_depressed", consecutive
        if len(trailing_directions) > 1:
            return "mixed", consecutive

    observed_directions = {
        direction
        for direction in directions
        if direction in {"elevated", "depressed"}
    }
    if len(observed_directions) > 1:
        return "mixed", consecutive
    return "stable", consecutive


def _group_median_bpm(payload: dict[str, Any]) -> float | None:
    values = [
        float(individual["bpm_mean"])
        for individual in payload["heart_rate"]["individuals"]
        if individual["quality_flag"] in {"good", "usable"}
        and individual["bpm_mean"] is not None
    ]
    if len(values) < 6:
        return None
    return round(float(statistics.median(values)), 6)


def _history_slots(
    previous_payloads: Sequence[dict[str, Any]],
    current_window_start: datetime,
    run_id: str,
    tank_id: str,
) -> list[dict[str, Any] | None]:
    require_minute_start(current_window_start, "current_window_start")
    if current_window_start.minute % 10 != 0:
        raise ContextError("current_window_start必须对齐整十分钟")
    expected_starts = [
        current_window_start - timedelta(minutes=60) + timedelta(minutes=10 * index)
        for index in range(HISTORY_WINDOW_COUNT)
    ]
    expected_text = [utc_text(value) for value in expected_starts]
    slot_by_start: dict[str, dict[str, Any]] = {}
    for payload in previous_payloads:
        if payload.get("run_id") != run_id or payload.get("tank_id") != tank_id:
            continue
        window = payload.get("window")
        if not isinstance(window, dict):
            continue
        start_text = window.get("window_start")
        if start_text not in expected_text:
            continue
        if start_text in slot_by_start:
            raise ContextError(f"历史槽位{start_text}存在重复模型输入")
        slot_by_start[start_text] = payload
    return [slot_by_start.get(value) for value in expected_text]


def build_history_60m(
    previous_payloads: Sequence[dict[str, Any]],
    current_window_start: datetime,
    run_id: str,
    tank_id: str,
) -> dict[str, Any]:
    """生成严格排除当前窗口的六槽历史摘要。"""

    slots = _history_slots(previous_payloads, current_window_start, run_id, tank_id)
    expected_starts = [
        current_window_start - timedelta(minutes=60) + timedelta(minutes=10 * index)
        for index in range(HISTORY_WINDOW_COUNT)
    ]
    window_ids: list[str | None] = []
    window_end_times: list[str | None] = []
    window_valid_flags: list[bool | None] = []
    water_valid_flags: list[bool | None] = []
    heart_valid_flags: list[bool | None] = []
    aggregate_flags: list[str] = []

    for index, payload in enumerate(slots):
        if payload is None:
            window_ids.append(None)
            window_end_times.append(None)
            window_valid_flags.append(None)
            water_valid_flags.append(None)
            heart_valid_flags.append(None)
            aggregate_flags.append("history_window_missing")
            continue
        window_ids.append(payload["window_id"])
        expected_end = expected_starts[index] + timedelta(minutes=10)
        actual_end = payload["window"].get("window_end")
        window_end_times.append(actual_end)
        if actual_end != utc_text(expected_end):
            aggregate_flags.append("history_clock_gap")
        data_quality = payload["data_quality"]
        window_valid_flags.append(bool(data_quality["window_valid"]))
        water_valid_flags.append(bool(data_quality["water_quality_valid"]))
        heart_valid_flags.append(bool(data_quality["heart_rate_valid"]))
        aggregate_flags.extend(data_quality["flags"])

    valid_window_count = sum(value is True for value in window_valid_flags)
    history_ready = valid_window_count >= HISTORY_READY_MINIMUM
    if not history_ready:
        aggregate_flags.append("history_low_coverage")

    water_history: dict[str, dict[str, Any]] = {}
    for field in CORE_WATER_FIELDS:
        means: list[float | None] = []
        changes: list[str | None] = []
        for payload in slots:
            if payload is None:
                means.append(None)
                changes.append(None)
                continue
            statistic = payload["water_quality"][field]
            if (
                payload["data_quality"]["water_quality_valid"]
                and statistic["quality_flag"] in {"good", "usable"}
                and statistic["mean"] is not None
            ):
                means.append(float(statistic["mean"]))
            else:
                means.append(None)
            changes.append(statistic["change_flag"])
        points = [(index, value) for index, value in enumerate(means) if value is not None]
        pattern, consecutive = _water_pattern(
            means,
            changes,
            history_ready,
            WATER_TREND_TOLERANCES[field],
        )
        water_history[field] = {
            "window_means": means,
            "valid_window_count": len(points),
            "slope_per_hour": _slope_per_hour(points),
            "temporal_pattern": pattern,
            "consecutive_shift_windows": consecutive,
        }

    group_median_bpms: list[float | None] = []
    group_abnormal_ratios: list[float | None] = []
    valid_oyster_counts: list[int | None] = []
    group_directions: list[str | None] = []
    group_abnormal: list[bool | None] = []
    for payload in slots:
        if payload is None:
            group_median_bpms.append(None)
            group_abnormal_ratios.append(None)
            valid_oyster_counts.append(None)
            group_directions.append(None)
            group_abnormal.append(None)
            continue
        heart = payload["heart_rate"]
        heart_valid = bool(payload["data_quality"]["heart_rate_valid"])
        group_median_bpms.append(_group_median_bpm(payload) if heart_valid else None)
        valid_oyster_counts.append(int(heart["valid_oyster_count"]))
        baseline_valid = bool(heart["baseline_ready"] and heart_valid)
        group_abnormal_ratios.append(
            float(heart["abnormal_ratio"]) if baseline_valid else None
        )
        group_directions.append(heart["group_direction"] if baseline_valid else None)
        group_abnormal.append(
            float(heart["abnormal_ratio"]) >= 0.25 if baseline_valid else None
        )

    group_pattern, group_consecutive = _heart_pattern(
        group_directions,
        group_abnormal,
        history_ready,
    )

    individual_history: list[dict[str, Any]] = []
    for oyster_id in OYSTER_IDS:
        bpm_means: list[float | None] = []
        directions: list[str | None] = []
        abnormal_flags: list[bool | None] = []
        for payload in slots:
            if payload is None:
                bpm_means.append(None)
                directions.append(None)
                abnormal_flags.append(None)
                continue
            individual = next(
                item
                for item in payload["heart_rate"]["individuals"]
                if item["oyster_id"] == oyster_id
            )
            quality_valid = individual["quality_flag"] in {"good", "usable"}
            bpm_means.append(
                float(individual["bpm_mean"])
                if quality_valid and individual["bpm_mean"] is not None
                else None
            )
            baseline_valid = quality_valid and individual["robust_z"] is not None
            directions.append(individual["direction"] if baseline_valid else None)
            abnormal_flags.append(bool(individual["abnormal"]) if baseline_valid else None)
        points = [
            (index, value)
            for index, value in enumerate(bpm_means)
            if value is not None
        ]
        pattern, consecutive = _heart_pattern(
            directions,
            abnormal_flags,
            history_ready,
        )
        individual_history.append(
            {
                "oyster_id": oyster_id,
                "bpm_means": bpm_means,
                "valid_window_count": len(points),
                "slope_bpm_per_hour": _slope_per_hour(points),
                "temporal_pattern": pattern,
                "consecutive_abnormal_windows": consecutive,
            }
        )

    return {
        "history_start": utc_text(current_window_start - timedelta(minutes=60)),
        "history_end": utc_text(current_window_start),
        "expected_window_count": HISTORY_WINDOW_COUNT,
        "valid_window_count": valid_window_count,
        "coverage_ratio": round(valid_window_count / HISTORY_WINDOW_COUNT, 6),
        "history_ready": history_ready,
        "window_ids": window_ids,
        "window_end_times": window_end_times,
        "water_quality": water_history,
        "heart_rate": {
            "group_median_bpms": group_median_bpms,
            "group_abnormal_ratios": group_abnormal_ratios,
            "valid_oyster_counts": valid_oyster_counts,
            "temporal_pattern": group_pattern,
            "consecutive_abnormal_windows": group_consecutive,
            "individuals": individual_history,
        },
        "data_quality": {
            "window_valid_flags": window_valid_flags,
            "water_quality_valid_flags": water_valid_flags,
            "heart_rate_valid_flags": heart_valid_flags,
            "aggregated_flags": _ordered_flags(aggregate_flags),
        },
    }


def _window_start(payload: dict[str, Any]) -> datetime:
    try:
        return parse_utc_text(payload["window"]["window_start"])
    except (KeyError, TypeError) as exc:
        raise ContextError("历史模型输入缺少有效window_start") from exc


def _baseline_source_payloads(
    previous_payloads: Sequence[dict[str, Any]],
    current_window_start: datetime,
    run_id: str,
    tank_id: str,
    policy: BaselinePolicy,
) -> list[dict[str, Any]]:
    require_minute_start(current_window_start, "current_window_start")
    lower_bound = current_window_start - timedelta(
        hours=policy.rolling_horizon_hours
    )
    selected: list[tuple[datetime, dict[str, Any]]] = []
    seen_starts: set[str] = set()
    for payload in previous_payloads:
        if payload.get("run_id") != run_id or payload.get("tank_id") != tank_id:
            continue
        start = _window_start(payload)
        if not lower_bound <= start < current_window_start:
            continue
        start_text = utc_text(start)
        if start_text in seen_starts:
            raise ContextError(f"长期基线存在重复窗口：{start_text}")
        seen_starts.add(start_text)
        selected.append((start, payload))
    selected.sort(key=lambda item: item[0])
    return [payload for _, payload in selected]


def _median_mad(values: Sequence[float]) -> tuple[float, float]:
    center = float(statistics.median(values))
    mad = float(statistics.median(abs(value - center) for value in values))
    return round(center, 6), round(mad, 6)


def _event_free(payload: dict[str, Any]) -> bool:
    event = payload.get("event_context")
    return isinstance(event, dict) and not bool(event.get("present"))


def _baseline_statistic(
    values: Sequence[float],
    candidate_starts: Sequence[datetime],
    current_window_start: datetime,
    policy: BaselinePolicy,
    mad_floor: float,
    value_name: str,
) -> dict[str, Any]:
    candidate_count = len(values)
    if len(candidate_starts) != candidate_count:
        raise ContextError("基线候选值与候选时间数量不一致")
    if candidate_starts:
        earliest = min(candidate_starts)
        latest = max(candidate_starts)
        history_span_hours = round(
            (current_window_start - earliest).total_seconds() / 3600,
            6,
        )
        candidate_start = utc_text(earliest)
        candidate_end = utc_text(latest)
    else:
        history_span_hours = 0.0
        candidate_start = None
        candidate_end = None
    ready = (
        history_span_hours >= policy.initial_span_hours
        and candidate_count >= policy.minimum_candidate_windows
    )
    if ready:
        center, mad = _median_mad(values)
        effective_mad = round(max(mad, mad_floor), 6)
    else:
        center = None
        mad = None
        effective_mad = None
    return {
        "candidate_count": candidate_count,
        "candidate_start": candidate_start,
        "candidate_end": candidate_end,
        "history_span_hours": history_span_hours,
        value_name: center,
        "baseline_mad": mad,
        "effective_mad": effective_mad,
        "ready": ready,
    }


def build_baseline_snapshot(
    previous_payloads: Sequence[dict[str, Any]],
    current_window_start: datetime,
    current_window_id: str,
    run_id: str,
    tank_id: str,
    policy: BaselinePolicy | None = None,
) -> dict[str, Any]:
    """仅用当前窗口之前的合格模型输入建立稳健基线快照。"""

    active_policy = policy or BaselinePolicy()
    sources = _baseline_source_payloads(
        previous_payloads,
        current_window_start,
        run_id,
        tank_id,
        active_policy,
    )
    if sources:
        earliest = _window_start(sources[0])
        history_span_hours = round(
            (current_window_start - earliest).total_seconds() / 3600,
            6,
        )
    else:
        history_span_hours = 0.0

    water_snapshot: dict[str, dict[str, Any]] = {}
    for field in CORE_WATER_FIELDS:
        values: list[float] = []
        candidate_starts: list[datetime] = []
        for payload in sources:
            if not _event_free(payload):
                continue
            if not payload["data_quality"]["water_quality_valid"]:
                continue
            statistic = payload["water_quality"][field]
            if statistic["quality_flag"] not in {"good", "usable"}:
                continue
            if statistic["change_flag"] not in {"stable", "unknown"}:
                continue
            if statistic["mean"] is None:
                continue
            values.append(float(statistic["mean"]))
            candidate_starts.append(_window_start(payload))
        water_snapshot[field] = _baseline_statistic(
            values,
            candidate_starts,
            current_window_start,
            active_policy,
            active_policy.mad_floors()[field],
            "baseline_median",
        )

    individual_snapshot: list[dict[str, Any]] = []
    for oyster_id in OYSTER_IDS:
        values: list[float] = []
        candidate_starts: list[datetime] = []
        for payload in sources:
            if not _event_free(payload):
                continue
            if not payload["data_quality"]["heart_rate_valid"]:
                continue
            individual = next(
                item
                for item in payload["heart_rate"]["individuals"]
                if item["oyster_id"] == oyster_id
            )
            if individual["quality_flag"] not in {"good", "usable"}:
                continue
            if individual["abnormal"]:
                continue
            if individual["bpm_mean"] is None:
                continue
            values.append(float(individual["bpm_mean"]))
            candidate_starts.append(_window_start(payload))
        statistic = _baseline_statistic(
            values,
            candidate_starts,
            current_window_start,
            active_policy,
            active_policy.heart_mad_floor_bpm,
            "baseline_bpm",
        )
        individual_snapshot.append({"oyster_id": oyster_id, **statistic})

    ready_individual_count = sum(
        individual["ready"] for individual in individual_snapshot
    )
    return {
        "schema_version": "dimas.baseline.v1",
        "policy_version": active_policy.policy_version,
        "window_id": current_window_id,
        "run_id": run_id,
        "tank_id": tank_id,
        "as_of": utc_text(current_window_start),
        "baseline_start": utc_text(
            current_window_start
            - timedelta(hours=active_policy.rolling_horizon_hours)
        ),
        "baseline_end": utc_text(current_window_start),
        "history_span_hours": history_span_hours,
        "source_window_count": len(sources),
        "policy": active_policy.to_dict(),
        "water_quality": water_snapshot,
        "heart_rate": {
            "ready_individual_count": ready_individual_count,
            "baseline_ready": (
                ready_individual_count >= active_policy.minimum_ready_oysters
            ),
            "individuals": individual_snapshot,
        },
    }


def _robust_z(current: float, center: float, effective_mad: float) -> float:
    return round(0.67448975 * (current - center) / effective_mad, 6)


def enrich_aggregate_with_baseline(
    aggregate: dict[str, Any],
    snapshot: dict[str, Any],
    policy: BaselinePolicy | None = None,
) -> dict[str, Any]:
    """将基线快照应用于当前聚合核心，不改变快照本身。"""

    active_policy = policy or BaselinePolicy()
    if aggregate["window_id"] != snapshot["window_id"]:
        raise ContextError("聚合核心与基线快照window_id不一致")
    if snapshot["policy_version"] != active_policy.policy_version:
        raise ContextError("基线快照策略版本与当前策略不一致")
    enriched = copy.deepcopy(aggregate)

    for field in CORE_WATER_FIELDS:
        statistic = enriched["water_quality"][field]
        baseline = snapshot["water_quality"][field]
        quality_valid = statistic["quality_flag"] in {"good", "usable"}
        if baseline["ready"] and quality_valid and statistic["mean"] is not None:
            robust_z = _robust_z(
                float(statistic["mean"]),
                float(baseline["baseline_median"]),
                float(baseline["effective_mad"]),
            )
            statistic["baseline_robust_z"] = robust_z
            statistic["change_flag"] = (
                "shift"
                if abs(robust_z) >= active_policy.robust_z_threshold
                else "stable"
            )
        else:
            statistic["baseline_robust_z"] = None
            statistic["change_flag"] = "unknown"

    baseline_by_oyster = {
        individual["oyster_id"]: individual
        for individual in snapshot["heart_rate"]["individuals"]
    }
    heart = enriched["heart_rate"]
    robust_z_values: list[float] = []
    abnormal_directions: list[str] = []
    valid_oyster_count = 0
    abnormal_oyster_count = 0
    for individual in heart["individuals"]:
        baseline = baseline_by_oyster[individual["oyster_id"]]
        quality_valid = individual["quality_flag"] in {"good", "usable"}
        if quality_valid:
            valid_oyster_count += 1
        individual["baseline_bpm"] = baseline["baseline_bpm"]
        individual["baseline_mad"] = baseline["baseline_mad"]
        if baseline["ready"] and quality_valid and individual["bpm_mean"] is not None:
            current = float(individual["bpm_mean"])
            center = float(baseline["baseline_bpm"])
            robust_z = _robust_z(
                current,
                center,
                float(baseline["effective_mad"]),
            )
            individual["deviation_pct"] = (
                round((current - center) / center * 100, 6) if center != 0 else None
            )
            individual["robust_z"] = robust_z
            robust_z_values.append(robust_z)
            if robust_z >= active_policy.robust_z_threshold:
                direction = "elevated"
            elif robust_z <= -active_policy.robust_z_threshold:
                direction = "depressed"
            else:
                direction = "stable"
            individual["direction"] = direction
            individual["abnormal"] = direction in {"elevated", "depressed"}
            if individual["abnormal"]:
                abnormal_oyster_count += 1
                abnormal_directions.append(direction)
        else:
            individual["deviation_pct"] = None
            individual["robust_z"] = None
            individual["direction"] = "unknown"
            individual["abnormal"] = False

    baseline_ready = bool(snapshot["heart_rate"]["baseline_ready"])
    heart_valid = (
        valid_oyster_count >= int(heart["minimum_valid_oyster_count"])
    )
    if "elevated" in abnormal_directions and "depressed" in abnormal_directions:
        group_direction = "mixed"
    elif "elevated" in abnormal_directions:
        group_direction = "elevated"
    elif "depressed" in abnormal_directions:
        group_direction = "depressed"
    elif baseline_ready and heart_valid:
        group_direction = "stable"
    else:
        group_direction = "unknown"

    heart["valid_oyster_count"] = valid_oyster_count
    heart["abnormal_oyster_count"] = abnormal_oyster_count
    heart["abnormal_ratio"] = (
        round(abnormal_oyster_count / valid_oyster_count, 6)
        if valid_oyster_count
        else 0.0
    )
    heart["median_robust_z"] = (
        round(float(statistics.median(robust_z_values)), 6)
        if robust_z_values
        else None
    )
    heart["group_direction"] = group_direction
    heart["baseline_ready"] = baseline_ready

    enriched["data_quality"]["heart_rate_valid"] = heart_valid
    enriched["data_quality"]["window_valid"] = bool(
        enriched["data_quality"]["water_quality_valid"] and heart_valid
    )
    flags = list(enriched["data_quality"]["flags"])
    if not heart_valid and "heart_rate_channels_below_minimum" not in flags:
        flags.append("heart_rate_channels_below_minimum")
    enriched["data_quality"]["flags"] = _ordered_flags(flags)
    return enriched


EVENT_TYPES = {
    "none",
    "feeding",
    "partial_water_change",
    "freshwater_addition",
    "aerator_state_change",
    "chiller_state_change",
    "filter_maintenance",
    "sensor_maintenance",
    "oyster_handling",
    "other",
}
EVENT_PHASES = {"none", "pre", "during", "recovery"}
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


def _default_event_context() -> dict[str, Any]:
    return {
        "present": False,
        "visible_to_agents": False,
        "event_id": None,
        "event_type": "none",
        "phase": "none",
        "event_start": None,
        "event_end": None,
        "note": "",
    }


def _validate_event_context(value: dict[str, Any] | None) -> dict[str, Any]:
    if value is None:
        return _default_event_context()
    if not isinstance(value, dict) or set(value) != EVENT_FIELDS:
        raise ContextError("event_context字段不完整或包含未知字段")
    event = copy.deepcopy(value)
    if not isinstance(event["present"], bool) or not isinstance(
        event["visible_to_agents"], bool
    ):
        raise ContextError("事件存在性与可见性必须为布尔值")
    if event["event_type"] not in EVENT_TYPES or event["phase"] not in EVENT_PHASES:
        raise ContextError("事件类型或阶段无效")
    if not isinstance(event["note"], str) or len(event["note"]) > 1000:
        raise ContextError("事件说明必须是1000字符以内的字符串")

    if not event["present"]:
        if event != _default_event_context():
            raise ContextError("无事件时必须使用标准空事件对象")
        return event
    if event["visible_to_agents"] and not event["present"]:
        raise ContextError("不存在的事件不能对智能体可见")
    if not isinstance(event["event_id"], str) or not event["event_id"].strip():
        raise ContextError("存在事件时event_id不得为空")
    if event["event_type"] == "none" or event["phase"] == "none":
        raise ContextError("存在事件时类型和阶段不得为none")
    if not isinstance(event["event_start"], str):
        raise ContextError("存在事件时event_start不得为空")
    start = parse_utc_text(event["event_start"])
    if event["event_end"] is not None:
        end = parse_utc_text(event["event_end"])
        if end < start:
            raise ContextError("event_end不得早于event_start")
    return event


def assemble_window_v2(
    aggregate: dict[str, Any],
    previous_payloads: Sequence[dict[str, Any]],
    generated_at: datetime,
    *,
    data_source: str = "live",
    force_full_analysis: bool = False,
    event_context: dict[str, Any] | None = None,
    policy: BaselinePolicy | None = None,
) -> WindowAssembly:
    """装配可提交 B6 的完整 `dimas.window.v2`。"""

    if aggregate.get("schema_version") != "dimas.aggregate.v1":
        raise ContextError("当前输入必须是dimas.aggregate.v1")
    if data_source not in {"live", "replay"}:
        raise ContextError("data_source必须是live或replay")
    if not isinstance(force_full_analysis, bool):
        raise ContextError("force_full_analysis必须为布尔值")
    require_utc(generated_at, "generated_at")
    window_start = parse_utc_text(aggregate["window"]["window_start"])
    window_end = parse_utc_text(aggregate["window"]["window_end"])
    if generated_at < window_end:
        raise ContextError("generated_at不得早于当前窗口结束时间")

    active_policy = policy or BaselinePolicy()
    snapshot = build_baseline_snapshot(
        previous_payloads,
        window_start,
        aggregate["window_id"],
        aggregate["run_id"],
        aggregate["tank_id"],
        active_policy,
    )
    enriched = enrich_aggregate_with_baseline(
        aggregate,
        snapshot,
        active_policy,
    )
    history = build_history_60m(
        previous_payloads,
        window_start,
        aggregate["run_id"],
        aggregate["tank_id"],
    )
    payload = {
        "schema_version": "dimas.window.v2",
        "window_id": aggregate["window_id"],
        "run_id": aggregate["run_id"],
        "tank_id": aggregate["tank_id"],
        "data_source": data_source,
        "force_full_analysis": force_full_analysis,
        "generated_at": utc_text(generated_at),
        "window": copy.deepcopy(enriched["window"]),
        "water_quality": copy.deepcopy(enriched["water_quality"]),
        "heart_rate": copy.deepcopy(enriched["heart_rate"]),
        "history_60m": history,
        "data_quality": copy.deepcopy(enriched["data_quality"]),
        "event_context": _validate_event_context(event_context),
    }
    return WindowAssembly(payload=payload, baseline_snapshot=snapshot)
