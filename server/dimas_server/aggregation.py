"""一分钟时间对齐与十分钟聚合的确定性计算。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import statistics
from typing import Any, Iterable, Sequence

from .contracts import (
    CORE_WATER_FIELDS,
    HeartRawRecord,
    OYSTER_IDS,
    WATER_MEASUREMENT_FIELDS,
    WaterMeasurements,
    WaterRawRecord,
)


MINUTE_SCHEMA_VERSION = "dimas.minute.v1"
AGGREGATE_SCHEMA_VERSION = "dimas.aggregate.v1"
AGGREGATION_VERSION = "server-aggregation-0.2"
MINUTE_SECONDS = 60
WINDOW_MINUTES = 10
QUALITY_FLAG_ORDER = (
    "timestamp_gap",
    "clock_skew",
    "duplicate_records",
    "water_channel_missing",
    "heart_rate_channels_below_minimum",
    "heart_rate_signal_poor",
)


class AggregationError(ValueError):
    """输入时间或记录集合无法形成确定性派生结果。"""


@dataclass(frozen=True, slots=True)
class AlignmentPolicy:
    allowed_lateness_seconds: int = 120
    minimum_valid_oyster_count: int = 6
    good_minute_coverage: int = 9
    usable_minute_coverage: int = 7
    good_signal_quality: float = 0.8
    usable_signal_quality: float = 0.6

    def __post_init__(self) -> None:
        if self.allowed_lateness_seconds < 0:
            raise AggregationError("allowed_lateness_seconds不得小于0")
        if not 1 <= self.minimum_valid_oyster_count <= 8:
            raise AggregationError("minimum_valid_oyster_count必须在1至8之间")
        if not 1 <= self.usable_minute_coverage <= self.good_minute_coverage <= 10:
            raise AggregationError("分钟覆盖阈值必须满足1<=usable<=good<=10")
        if not 0 <= self.usable_signal_quality <= self.good_signal_quality <= 1:
            raise AggregationError("信号质量阈值必须满足0<=usable<=good<=1")


@dataclass(frozen=True, slots=True)
class MinuteHeartChannel:
    oyster_id: str
    sensor_channel: int
    bpm: float | None
    signal_quality: float | None
    status: str
    flags: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "oyster_id": self.oyster_id,
            "sensor_channel": self.sensor_channel,
            "bpm": self.bpm,
            "signal_quality": self.signal_quality,
            "status": self.status,
            "flags": list(self.flags),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> MinuteHeartChannel:
        return cls(
            oyster_id=value["oyster_id"],
            sensor_channel=value["sensor_channel"],
            bpm=value["bpm"],
            signal_quality=value["signal_quality"],
            status=value["status"],
            flags=tuple(value["flags"]),
        )


@dataclass(frozen=True, slots=True)
class MinuteWater:
    source_record_ids: tuple[str, ...]
    source_count: int
    measurements: WaterMeasurements
    quality_flags: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_record_ids": list(self.source_record_ids),
            "source_count": self.source_count,
            "measurements": self.measurements.to_dict(),
            "quality_flags": list(self.quality_flags),
        }


@dataclass(frozen=True, slots=True)
class MinuteHeart:
    source_record_ids: tuple[str, ...]
    source_count: int
    selected_record_id: str | None
    valid_channel_count: int
    channels: tuple[MinuteHeartChannel, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_record_ids": list(self.source_record_ids),
            "source_count": self.source_count,
            "selected_record_id": self.selected_record_id,
            "valid_channel_count": self.valid_channel_count,
            "channels": [channel.to_dict() for channel in self.channels],
        }


@dataclass(frozen=True, slots=True)
class MinuteDataQuality:
    allowed_lateness_seconds: int
    late_record_count: int
    duplicate_record_count: int
    max_clock_skew_seconds: float
    flags: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed_lateness_seconds": self.allowed_lateness_seconds,
            "late_record_count": self.late_record_count,
            "duplicate_record_count": self.duplicate_record_count,
            "max_clock_skew_seconds": self.max_clock_skew_seconds,
            "flags": list(self.flags),
        }


@dataclass(frozen=True, slots=True)
class MinuteFrame:
    minute_id: str
    run_id: str
    tank_id: str
    minute_start: str
    minute_end: str
    finalized_at: str
    water_quality: MinuteWater
    heart_rate: MinuteHeart
    data_quality: MinuteDataQuality

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": MINUTE_SCHEMA_VERSION,
            "minute_id": self.minute_id,
            "run_id": self.run_id,
            "tank_id": self.tank_id,
            "minute_start": self.minute_start,
            "minute_end": self.minute_end,
            "finalized_at": self.finalized_at,
            "water_quality": self.water_quality.to_dict(),
            "heart_rate": self.heart_rate.to_dict(),
            "data_quality": self.data_quality.to_dict(),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> MinuteFrame:
        if value.get("schema_version") != MINUTE_SCHEMA_VERSION:
            raise AggregationError("一分钟帧schema_version无效")
        water = value["water_quality"]
        heart = value["heart_rate"]
        quality = value["data_quality"]
        return cls(
            minute_id=value["minute_id"],
            run_id=value["run_id"],
            tank_id=value["tank_id"],
            minute_start=value["minute_start"],
            minute_end=value["minute_end"],
            finalized_at=value["finalized_at"],
            water_quality=MinuteWater(
                source_record_ids=tuple(water["source_record_ids"]),
                source_count=water["source_count"],
                measurements=WaterMeasurements(**water["measurements"]),
                quality_flags=tuple(water["quality_flags"]),
            ),
            heart_rate=MinuteHeart(
                source_record_ids=tuple(heart["source_record_ids"]),
                source_count=heart["source_count"],
                selected_record_id=heart["selected_record_id"],
                valid_channel_count=heart["valid_channel_count"],
                channels=tuple(
                    MinuteHeartChannel.from_dict(channel)
                    for channel in heart["channels"]
                ),
            ),
            data_quality=MinuteDataQuality(
                allowed_lateness_seconds=quality["allowed_lateness_seconds"],
                late_record_count=quality["late_record_count"],
                duplicate_record_count=quality["duplicate_record_count"],
                max_clock_skew_seconds=quality["max_clock_skew_seconds"],
                flags=tuple(quality["flags"]),
            ),
        )


@dataclass(frozen=True, slots=True)
class TenMinuteAggregate:
    window_id: str
    run_id: str
    tank_id: str
    window_start: str
    window_end: str
    minute_ids: tuple[str, ...]
    water_quality: dict[str, dict[str, Any]]
    heart_rate: dict[str, Any]
    data_quality: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": AGGREGATE_SCHEMA_VERSION,
            "aggregation_version": AGGREGATION_VERSION,
            "window_id": self.window_id,
            "run_id": self.run_id,
            "tank_id": self.tank_id,
            "window": {
                "window_start": self.window_start,
                "window_end": self.window_end,
                "duration_seconds": WINDOW_MINUTES * MINUTE_SECONDS,
                "boundary": "left_closed_right_open",
            },
            "minute_ids": list(self.minute_ids),
            "water_quality": self.water_quality,
            "heart_rate": self.heart_rate,
            "data_quality": self.data_quality,
        }


def parse_utc_text(value: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise AggregationError("内部时间必须使用带Z的UTC格式")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise AggregationError("内部UTC时间格式无效") from exc
    return parsed.astimezone(timezone.utc)


def utc_text(value: datetime) -> str:
    require_utc(value, "时间")
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def require_utc(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise AggregationError(f"{label}必须是UTC时间")


def require_minute_start(value: datetime, label: str = "minute_start") -> None:
    require_utc(value, label)
    if value.second != 0 or value.microsecond != 0:
        raise AggregationError(f"{label}必须对齐整分钟")


def _record_time_token(value: datetime) -> str:
    return value.strftime("%Y%m%dT%H%M%SZ")


def _ordered_flags(flags: Iterable[str]) -> tuple[str, ...]:
    values = set(flags)
    ordered = [flag for flag in QUALITY_FLAG_ORDER if flag in values]
    ordered.extend(sorted(values - set(QUALITY_FLAG_ORDER)))
    return tuple(ordered)


def _validate_record_scope(
    record: WaterRawRecord | HeartRawRecord,
    run_id: str,
    tank_id: str,
    minute_start: datetime,
    minute_end: datetime,
    finalized_at: datetime,
) -> None:
    if record.run_id != run_id or record.tank_id != tank_id:
        raise AggregationError("原始记录的run_id或tank_id与一分钟槽不一致")
    observed_at = parse_utc_text(record.observed_at)
    received_at = parse_utc_text(record.received_at)
    if not minute_start <= observed_at < minute_end:
        raise AggregationError(f"记录{record.record_id}不属于当前一分钟槽")
    # 迟到记录仍需进入审计范围，但不能参与已经封窗的派生统计。
    # 调用方在完成范围校验后按 finalized_at 划分可用记录。


def _water_minute(records: Sequence[WaterRawRecord]) -> MinuteWater:
    ordered = sorted(
        records,
        key=lambda record: (record.observed_at, record.received_at, record.record_id),
    )
    values: dict[str, float | None] = {}
    for field in WATER_MEASUREMENT_FIELDS:
        available = [
            float(getattr(record.measurements, field))
            for record in ordered
            if getattr(record.measurements, field) is not None
        ]
        values[field] = round(statistics.fmean(available), 6) if available else None
    source_flags = _ordered_flags(
        flag for record in ordered for flag in record.quality.flags
    )
    return MinuteWater(
        source_record_ids=tuple(record.record_id for record in ordered),
        source_count=len(ordered),
        measurements=WaterMeasurements(**values),
        quality_flags=source_flags,
    )


def _missing_channels() -> tuple[MinuteHeartChannel, ...]:
    return tuple(
        MinuteHeartChannel(
            oyster_id=oyster_id,
            sensor_channel=index,
            bpm=None,
            signal_quality=None,
            status="missing",
            flags=("channel_missing",),
        )
        for index, oyster_id in enumerate(OYSTER_IDS)
    )


def _heart_rank(record: HeartRawRecord, minute_start: datetime) -> tuple[Any, ...]:
    observed_at = parse_utc_text(record.observed_at)
    distance = abs((observed_at - minute_start).total_seconds())
    valid_count = sum(channel.status == "valid" for channel in record.channels)
    signal_values = [
        float(channel.signal_quality)
        for channel in record.channels
        if channel.signal_quality is not None
    ]
    mean_signal = statistics.fmean(signal_values) if signal_values else -1.0
    return (distance, -valid_count, -mean_signal, record.record_id)


def _heart_minute(
    records: Sequence[HeartRawRecord], minute_start: datetime
) -> MinuteHeart:
    ordered = sorted(records, key=lambda record: _heart_rank(record, minute_start))
    if not ordered:
        channels = _missing_channels()
        return MinuteHeart((), 0, None, 0, channels)
    selected = ordered[0]
    channels = tuple(
        MinuteHeartChannel(
            oyster_id=channel.oyster_id,
            sensor_channel=channel.sensor_channel,
            bpm=channel.bpm,
            signal_quality=channel.signal_quality,
            status=channel.status,
            flags=channel.flags,
        )
        for channel in selected.channels
    )
    return MinuteHeart(
        source_record_ids=tuple(
            record.record_id
            for record in sorted(
                records,
                key=lambda record: (
                    record.observed_at,
                    record.received_at,
                    record.record_id,
                ),
            )
        ),
        source_count=len(records),
        selected_record_id=selected.record_id,
        valid_channel_count=sum(channel.status == "valid" for channel in channels),
        channels=channels,
    )


def align_minute(
    run_id: str,
    tank_id: str,
    minute_start: datetime,
    water_records: Sequence[WaterRawRecord],
    heart_records: Sequence[HeartRawRecord],
    finalized_at: datetime,
    policy: AlignmentPolicy | None = None,
) -> MinuteFrame:
    """把一个左闭右开的一分钟槽封存为稳定派生帧。"""

    active_policy = policy or AlignmentPolicy()
    require_minute_start(minute_start)
    require_utc(finalized_at, "finalized_at")
    minute_end = minute_start + timedelta(minutes=1)
    earliest_finalization = minute_end + timedelta(
        seconds=active_policy.allowed_lateness_seconds
    )
    if finalized_at < earliest_finalization:
        raise AggregationError("一分钟槽的封窗宽限时间尚未结束")
    for record in [*water_records, *heart_records]:
        _validate_record_scope(
            record,
            run_id,
            tank_id,
            minute_start,
            minute_end,
            finalized_at,
        )

    all_records: list[WaterRawRecord | HeartRawRecord] = [
        *water_records,
        *heart_records,
    ]
    eligible_water_records = [
        record
        for record in water_records
        if parse_utc_text(record.received_at) <= finalized_at
    ]
    eligible_heart_records = [
        record
        for record in heart_records
        if parse_utc_text(record.received_at) <= finalized_at
    ]
    water = _water_minute(eligible_water_records)
    heart = _heart_minute(eligible_heart_records, minute_start)
    late_cutoff = minute_end + timedelta(
        seconds=active_policy.allowed_lateness_seconds
    )
    late_count = sum(
        parse_utc_text(record.received_at) > late_cutoff for record in all_records
    )
    duplicate_count = max(0, len(eligible_water_records) - 1) + max(
        0, len(eligible_heart_records) - 1
    )
    max_clock_skew = max(
        (
            float(record.quality.clock_skew_seconds)
            for record in [*eligible_water_records, *eligible_heart_records]
        ),
        default=0.0,
    )
    flags: list[str] = []
    if not eligible_water_records or not eligible_heart_records:
        flags.append("timestamp_gap")
    if any(getattr(water.measurements, field) is None for field in CORE_WATER_FIELDS):
        flags.append("water_channel_missing")
    if heart.valid_channel_count < active_policy.minimum_valid_oyster_count:
        flags.append("heart_rate_channels_below_minimum")
    if any(channel.status == "low_quality" for channel in heart.channels):
        flags.append("heart_rate_signal_poor")
    if duplicate_count:
        flags.append("duplicate_records")
    if any(
        "clock_skew" in record.quality.flags
        for record in [*eligible_water_records, *eligible_heart_records]
    ):
        flags.append("clock_skew")

    return MinuteFrame(
        minute_id=f"{run_id}:{tank_id}:{_record_time_token(minute_start)}",
        run_id=run_id,
        tank_id=tank_id,
        minute_start=utc_text(minute_start),
        minute_end=utc_text(minute_end),
        finalized_at=utc_text(finalized_at),
        water_quality=water,
        heart_rate=heart,
        data_quality=MinuteDataQuality(
            allowed_lateness_seconds=active_policy.allowed_lateness_seconds,
            late_record_count=late_count,
            duplicate_record_count=duplicate_count,
            max_clock_skew_seconds=round(max_clock_skew, 6),
            flags=_ordered_flags(flags),
        ),
    )


def _mean(values: Sequence[float]) -> float | None:
    return round(statistics.fmean(values), 6) if values else None


def _population_std(values: Sequence[float]) -> float | None:
    if not values:
        return None
    return round(statistics.pstdev(values), 6)


def _slope(points: Sequence[tuple[int, float]]) -> float | None:
    if len(points) < 2:
        return None
    x_mean = statistics.fmean(point[0] for point in points)
    y_mean = statistics.fmean(point[1] for point in points)
    denominator = sum((x - x_mean) ** 2 for x, _ in points)
    if denominator == 0:
        return None
    numerator = sum((x - x_mean) * (y - y_mean) for x, y in points)
    return round(numerator / denominator, 6)


def _coverage_quality(valid_count: int, policy: AlignmentPolicy) -> str:
    if valid_count == 0:
        return "missing"
    if valid_count >= policy.good_minute_coverage:
        return "good"
    if valid_count >= policy.usable_minute_coverage:
        return "usable"
    return "poor"


def _water_statistic(
    frames: Sequence[MinuteFrame], field: str, policy: AlignmentPolicy
) -> dict[str, Any]:
    points = [
        (index, float(value))
        for index, frame in enumerate(frames)
        if (value := getattr(frame.water_quality.measurements, field)) is not None
    ]
    values = [value for _, value in points]
    valid_count = len(values)
    return {
        "mean": _mean(values),
        "min": round(min(values), 6) if values else None,
        "max": round(max(values), 6) if values else None,
        "std": _population_std(values),
        "slope_per_min": _slope(points),
        "valid_count": valid_count,
        "expected_count": WINDOW_MINUTES,
        "missing_rate": round(1 - valid_count / WINDOW_MINUTES, 6),
        "quality_flag": _coverage_quality(valid_count, policy),
        "baseline_robust_z": None,
        "change_flag": "unknown",
    }


def _heart_individual(
    frames: Sequence[MinuteFrame], oyster_id: str, policy: AlignmentPolicy
) -> dict[str, Any]:
    channels = [
        next(
            channel
            for channel in frame.heart_rate.channels
            if channel.oyster_id == oyster_id
        )
        for frame in frames
    ]
    bpm_values = [
        float(channel.bpm)
        for channel in channels
        if channel.status == "valid" and channel.bpm is not None
    ]
    signal_values = [
        float(channel.signal_quality)
        for channel in channels
        if channel.signal_quality is not None
    ]
    valid_minutes = len(bpm_values)
    signal_quality = _mean(signal_values)
    observed = any(channel.status != "missing" for channel in channels)
    if not observed:
        quality_flag = "missing"
    elif (
        valid_minutes >= policy.good_minute_coverage
        and signal_quality is not None
        and signal_quality >= policy.good_signal_quality
    ):
        quality_flag = "good"
    elif (
        valid_minutes >= policy.usable_minute_coverage
        and signal_quality is not None
        and signal_quality >= policy.usable_signal_quality
    ):
        quality_flag = "usable"
    else:
        quality_flag = "poor"
    return {
        "oyster_id": oyster_id,
        "bpm_mean": _mean(bpm_values),
        "bpm_min": round(min(bpm_values), 6) if bpm_values else None,
        "bpm_max": round(max(bpm_values), 6) if bpm_values else None,
        "bpm_std": _population_std(bpm_values),
        "valid_minutes": valid_minutes,
        "expected_minutes": WINDOW_MINUTES,
        "missing_rate": round(1 - valid_minutes / WINDOW_MINUTES, 6),
        "signal_quality": signal_quality,
        "quality_flag": quality_flag,
        "baseline_bpm": None,
        "baseline_mad": None,
        "deviation_pct": None,
        "robust_z": None,
        "direction": "unknown",
        "abnormal": False,
    }


def aggregate_ten_minutes(
    frames: Sequence[MinuteFrame],
    window_start: datetime,
    policy: AlignmentPolicy | None = None,
) -> TenMinuteAggregate:
    """把十个连续一分钟帧聚合为不含历史与基线的窗口核心。"""

    active_policy = policy or AlignmentPolicy()
    require_minute_start(window_start, "window_start")
    if window_start.minute % WINDOW_MINUTES != 0:
        raise AggregationError("window_start必须对齐整十分钟")
    if len(frames) != WINDOW_MINUTES:
        raise AggregationError("十分钟聚合必须包含十个一分钟帧")
    ordered = sorted(frames, key=lambda frame: frame.minute_start)
    run_ids = {frame.run_id for frame in ordered}
    tank_ids = {frame.tank_id for frame in ordered}
    if len(run_ids) != 1 or len(tank_ids) != 1:
        raise AggregationError("十个一分钟帧的run_id和tank_id必须一致")
    for index, frame in enumerate(ordered):
        expected_start = window_start + timedelta(minutes=index)
        expected_end = expected_start + timedelta(minutes=1)
        if (
            frame.minute_start != utc_text(expected_start)
            or frame.minute_end != utc_text(expected_end)
        ):
            raise AggregationError("一分钟帧缺失、重复或时间不连续")

    water_quality = {
        field: _water_statistic(ordered, field, active_policy)
        for field in WATER_MEASUREMENT_FIELDS
    }
    individuals = [
        _heart_individual(ordered, oyster_id, active_policy)
        for oyster_id in OYSTER_IDS
    ]
    valid_oyster_count = sum(
        individual["quality_flag"] in {"good", "usable"}
        for individual in individuals
    )
    heart_rate = {
        "expected_oyster_count": 8,
        "minimum_valid_oyster_count": active_policy.minimum_valid_oyster_count,
        "valid_oyster_count": valid_oyster_count,
        "abnormal_oyster_count": 0,
        "abnormal_ratio": 0.0,
        "median_robust_z": None,
        "group_direction": "unknown",
        "baseline_ready": False,
        "individuals": individuals,
    }
    water_valid = all(
        water_quality[field]["quality_flag"] in {"good", "usable"}
        for field in CORE_WATER_FIELDS
    )
    heart_valid = valid_oyster_count >= active_policy.minimum_valid_oyster_count
    quality_flags = _ordered_flags(
        flag for frame in ordered for flag in frame.data_quality.flags
    )
    data_quality = {
        "window_valid": water_valid and heart_valid,
        "water_quality_valid": water_valid,
        "heart_rate_valid": heart_valid,
        "max_clock_skew_seconds": round(
            max(
                frame.data_quality.max_clock_skew_seconds for frame in ordered
            ),
            6,
        ),
        "late_record_count": sum(
            frame.data_quality.late_record_count for frame in ordered
        ),
        "duplicate_record_count": sum(
            frame.data_quality.duplicate_record_count for frame in ordered
        ),
        "flags": list(quality_flags),
    }
    run_id = ordered[0].run_id
    tank_id = ordered[0].tank_id
    return TenMinuteAggregate(
        window_id=f"{run_id}:{tank_id}:{_record_time_token(window_start)}",
        run_id=run_id,
        tank_id=tank_id,
        window_start=utc_text(window_start),
        window_end=utc_text(window_start + timedelta(minutes=WINDOW_MINUTES)),
        minute_ids=tuple(frame.minute_id for frame in ordered),
        water_quality=water_quality,
        heart_rate=heart_rate,
        data_quality=data_quality,
    )
