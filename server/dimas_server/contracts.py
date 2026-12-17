"""设备进入 Jetson 后使用的内部原始数据协议。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
from typing import Any, Mapping, Sequence


class ContractValidationError(ValueError):
    """输入记录不符合内部数据协议。"""


WATER_SCHEMA_VERSION = "dimas.water.raw.v1"
HEART_SCHEMA_VERSION = "dimas.heart.raw.v1"
OYSTER_IDS = tuple(f"O{index:02d}" for index in range(1, 9))
SENSOR_CHANNELS = tuple(range(8))

WATER_TOP_LEVEL_FIELDS = frozenset(
    {
        "schema_version",
        "record_id",
        "run_id",
        "tank_id",
        "device_id",
        "observed_at",
        "received_at",
        "sequence_number",
        "measurements",
        "quality",
        "raw_payload",
    }
)
WATER_MEASUREMENT_FIELDS = (
    "temperature_c",
    "salinity_ppt",
    "ph",
    "dissolved_oxygen_mg_l",
    "dissolved_oxygen_saturation_pct",
    "do_probe_temperature_c",
    "conductivity_ms_cm",
    "tds_mg_l",
)
CORE_WATER_FIELDS = WATER_MEASUREMENT_FIELDS[:4]
HEART_TOP_LEVEL_FIELDS = frozenset(
    {
        "schema_version",
        "record_id",
        "run_id",
        "tank_id",
        "device_id",
        "observed_at",
        "received_at",
        "sequence_number",
        "measurement_window_seconds",
        "sample_rate_hz",
        "algorithm_version",
        "channels",
        "quality",
        "raw_payload",
    }
)
CHANNEL_FIELDS = frozenset(
    {"oyster_id", "sensor_channel", "bpm", "signal_quality", "status", "flags"}
)
QUALITY_FIELDS = frozenset({"time_basis", "clock_skew_seconds", "flags"})
TIME_BASES = frozenset({"device", "server_received"})
CHANNEL_STATUSES = frozenset({"valid", "low_quality", "missing"})
WATER_QUALITY_FLAGS = frozenset(
    {"partial_measurement", "clock_skew", "device_time_untrusted"}
)
HEART_QUALITY_FLAGS = frozenset(
    {"partial_channels", "clock_skew", "device_time_untrusted"}
)
CHANNEL_FLAGS = frozenset({"channel_missing", "signal_low_quality"})


@dataclass(frozen=True, slots=True)
class SourceQuality:
    time_basis: str
    clock_skew_seconds: float
    flags: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "time_basis": self.time_basis,
            "clock_skew_seconds": self.clock_skew_seconds,
            "flags": list(self.flags),
        }


@dataclass(frozen=True, slots=True)
class WaterMeasurements:
    temperature_c: float | None
    salinity_ppt: float | None
    ph: float | None
    dissolved_oxygen_mg_l: float | None
    dissolved_oxygen_saturation_pct: float | None
    do_probe_temperature_c: float | None
    conductivity_ms_cm: float | None
    tds_mg_l: float | None

    def to_dict(self) -> dict[str, float | None]:
        return {
            field: getattr(self, field) for field in WATER_MEASUREMENT_FIELDS
        }


@dataclass(frozen=True, slots=True)
class WaterRawRecord:
    schema_version: str
    record_id: str
    run_id: str
    tank_id: str
    device_id: str
    observed_at: str
    received_at: str
    sequence_number: int | None
    measurements: WaterMeasurements
    quality: SourceQuality
    raw_payload: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "record_id": self.record_id,
            "run_id": self.run_id,
            "tank_id": self.tank_id,
            "device_id": self.device_id,
            "observed_at": self.observed_at,
            "received_at": self.received_at,
            "sequence_number": self.sequence_number,
            "measurements": self.measurements.to_dict(),
            "quality": self.quality.to_dict(),
            "raw_payload": dict(self.raw_payload),
        }


@dataclass(frozen=True, slots=True)
class HeartChannel:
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


@dataclass(frozen=True, slots=True)
class HeartRawRecord:
    schema_version: str
    record_id: str
    run_id: str
    tank_id: str
    device_id: str
    observed_at: str
    received_at: str
    sequence_number: int | None
    measurement_window_seconds: int
    sample_rate_hz: float
    algorithm_version: str
    channels: tuple[HeartChannel, ...]
    quality: SourceQuality
    raw_payload: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "record_id": self.record_id,
            "run_id": self.run_id,
            "tank_id": self.tank_id,
            "device_id": self.device_id,
            "observed_at": self.observed_at,
            "received_at": self.received_at,
            "sequence_number": self.sequence_number,
            "measurement_window_seconds": self.measurement_window_seconds,
            "sample_rate_hz": self.sample_rate_hz,
            "algorithm_version": self.algorithm_version,
            "channels": [channel.to_dict() for channel in self.channels],
            "quality": self.quality.to_dict(),
            "raw_payload": dict(self.raw_payload),
        }


def _require_object(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ContractValidationError(f"{path}必须是对象")
    return value


def _check_exact_fields(
    value: Mapping[str, Any], expected: frozenset[str] | set[str], path: str
) -> None:
    actual = set(value)
    unknown = sorted(actual - set(expected))
    missing = sorted(set(expected) - actual)
    if unknown:
        raise ContractValidationError(f"{path}包含未知字段：{', '.join(unknown)}")
    if missing:
        raise ContractValidationError(f"{path}缺少字段：{', '.join(missing)}")


def _require_nonempty_string(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError(f"{path}必须是非空字符串")
    return value


def _require_utc_timestamp(value: Any, path: str) -> str:
    text = _require_nonempty_string(value, path)
    if not text.endswith("Z"):
        raise ContractValidationError(f"{path}必须使用带Z的UTC时间")
    try:
        datetime.fromisoformat(text[:-1] + "+00:00")
    except ValueError as exc:
        raise ContractValidationError(f"{path}不是有效的UTC时间") from exc
    return text


def _require_optional_sequence(value: Any, path: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ContractValidationError(f"{path}必须是非负整数或空值")
    return value


def _require_finite_number(
    value: Any, path: str, *, nullable: bool = False
) -> float | None:
    if value is None and nullable:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        suffix = "或空值" if nullable else ""
        raise ContractValidationError(f"{path}必须是有限数值{suffix}")
    number = float(value)
    if not math.isfinite(number):
        raise ContractValidationError(f"{path}必须是有限数值")
    return value


def _require_positive_integer(value: Any, path: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ContractValidationError(f"{path}必须是正整数")
    return value


def _parse_flags(
    value: Any, path: str, allowed: frozenset[str]
) -> tuple[str, ...]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ContractValidationError(f"{path}必须是字符串数组")
    if len(value) != len(set(value)):
        raise ContractValidationError(f"{path}不得包含重复标记")
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ContractValidationError(f"{path}包含未知标记：{', '.join(unknown)}")
    return tuple(value)


def _parse_quality(
    value: Any, path: str, allowed_flags: frozenset[str]
) -> SourceQuality:
    obj = _require_object(value, path)
    _check_exact_fields(obj, QUALITY_FIELDS, path)
    time_basis = _require_nonempty_string(obj["time_basis"], f"{path}.time_basis")
    if time_basis not in TIME_BASES:
        raise ContractValidationError(
            f"{path}.time_basis只能是device或server_received"
        )
    clock_skew = _require_finite_number(
        obj["clock_skew_seconds"], f"{path}.clock_skew_seconds"
    )
    assert clock_skew is not None
    if clock_skew < 0:
        raise ContractValidationError(f"{path}.clock_skew_seconds不得小于0")
    flags = _parse_flags(obj["flags"], f"{path}.flags", allowed_flags)
    return SourceQuality(time_basis, clock_skew, flags)


def _parse_raw_payload(value: Any, path: str) -> dict[str, Any]:
    obj = _require_object(value, path)
    return dict(obj)


def parse_water_record(payload: Mapping[str, Any]) -> WaterRawRecord:
    """严格解析一条 `dimas.water.raw.v1` 记录。"""

    obj = _require_object(payload, "记录")
    _check_exact_fields(obj, WATER_TOP_LEVEL_FIELDS, "记录")
    if obj["schema_version"] != WATER_SCHEMA_VERSION:
        raise ContractValidationError(
            f"schema_version必须是{WATER_SCHEMA_VERSION}"
        )

    quality = _parse_quality(obj["quality"], "quality", WATER_QUALITY_FLAGS)
    measurement_obj = _require_object(obj["measurements"], "measurements")
    _check_exact_fields(
        measurement_obj, frozenset(WATER_MEASUREMENT_FIELDS), "measurements"
    )
    values: dict[str, float | None] = {}
    for field in WATER_MEASUREMENT_FIELDS:
        values[field] = _require_finite_number(
            measurement_obj[field], f"measurements.{field}", nullable=True
        )
    if any(values[field] is None for field in CORE_WATER_FIELDS):
        if "partial_measurement" not in quality.flags:
            raise ContractValidationError(
                "核心水质字段为空时quality.flags必须包含partial_measurement"
            )

    return WaterRawRecord(
        schema_version=WATER_SCHEMA_VERSION,
        record_id=_require_nonempty_string(obj["record_id"], "record_id"),
        run_id=_require_nonempty_string(obj["run_id"], "run_id"),
        tank_id=_require_nonempty_string(obj["tank_id"], "tank_id"),
        device_id=_require_nonempty_string(obj["device_id"], "device_id"),
        observed_at=_require_utc_timestamp(obj["observed_at"], "observed_at"),
        received_at=_require_utc_timestamp(obj["received_at"], "received_at"),
        sequence_number=_require_optional_sequence(
            obj["sequence_number"], "sequence_number"
        ),
        measurements=WaterMeasurements(**values),
        quality=quality,
        raw_payload=_parse_raw_payload(obj["raw_payload"], "raw_payload"),
    )


def _parse_channel(value: Any, index: int) -> HeartChannel:
    path = f"channels[{index}]"
    obj = _require_object(value, path)
    _check_exact_fields(obj, CHANNEL_FIELDS, path)
    oyster_id = _require_nonempty_string(obj["oyster_id"], f"{path}.oyster_id")
    sensor_channel = obj["sensor_channel"]
    if (
        isinstance(sensor_channel, bool)
        or not isinstance(sensor_channel, int)
        or sensor_channel not in SENSOR_CHANNELS
    ):
        raise ContractValidationError(f"{path}.sensor_channel必须是0至7的整数")
    status = _require_nonempty_string(obj["status"], f"{path}.status")
    if status not in CHANNEL_STATUSES:
        raise ContractValidationError(
            f"{path}.status只能是valid、low_quality或missing"
        )
    bpm = _require_finite_number(obj["bpm"], f"{path}.bpm", nullable=True)
    signal_quality = _require_finite_number(
        obj["signal_quality"], f"{path}.signal_quality", nullable=True
    )
    if signal_quality is not None and not 0 <= signal_quality <= 1:
        raise ContractValidationError(f"{path}.signal_quality必须在0至1之间")
    flags = _parse_flags(obj["flags"], f"{path}.flags", CHANNEL_FLAGS)

    if status == "missing":
        if bpm is not None or signal_quality is not None:
            raise ContractValidationError(
                f"{path}状态为missing时bpm和signal_quality必须为空"
            )
        if "channel_missing" not in flags:
            raise ContractValidationError(
                f"{path}状态为missing时必须包含channel_missing标记"
            )
    elif status == "valid":
        if bpm is None or signal_quality is None:
            raise ContractValidationError(
                f"{path}状态为valid时bpm和signal_quality不得为空"
            )
    elif "signal_low_quality" not in flags:
        raise ContractValidationError(
            f"{path}状态为low_quality时必须包含signal_low_quality标记"
        )

    return HeartChannel(
        oyster_id=oyster_id,
        sensor_channel=sensor_channel,
        bpm=bpm,
        signal_quality=signal_quality,
        status=status,
        flags=flags,
    )


def parse_heart_record(payload: Mapping[str, Any]) -> HeartRawRecord:
    """严格解析一条 `dimas.heart.raw.v1` 八通道记录。"""

    obj = _require_object(payload, "记录")
    _check_exact_fields(obj, HEART_TOP_LEVEL_FIELDS, "记录")
    if obj["schema_version"] != HEART_SCHEMA_VERSION:
        raise ContractValidationError(
            f"schema_version必须是{HEART_SCHEMA_VERSION}"
        )
    quality = _parse_quality(obj["quality"], "quality", HEART_QUALITY_FLAGS)
    channel_values = obj["channels"]
    if not isinstance(channel_values, Sequence) or isinstance(
        channel_values, (str, bytes)
    ):
        raise ContractValidationError("channels必须是数组")
    if len(channel_values) != 8:
        raise ContractValidationError("channels必须包含O01至O08共八个对象")
    channels = tuple(
        sorted(
            (_parse_channel(value, index) for index, value in enumerate(channel_values)),
            key=lambda channel: channel.oyster_id,
        )
    )
    if tuple(channel.oyster_id for channel in channels) != OYSTER_IDS:
        raise ContractValidationError("牡蛎编号必须且只能包含O01至O08")
    if set(channel.sensor_channel for channel in channels) != set(SENSOR_CHANNELS):
        raise ContractValidationError("八个物理通道必须唯一且完整覆盖0至7")
    if any(channel.status == "missing" for channel in channels):
        if "partial_channels" not in quality.flags:
            raise ContractValidationError(
                "存在missing通道时quality.flags必须包含partial_channels"
            )

    measurement_window_seconds = _require_positive_integer(
        obj["measurement_window_seconds"], "measurement_window_seconds"
    )
    sample_rate_hz = _require_finite_number(obj["sample_rate_hz"], "sample_rate_hz")
    assert sample_rate_hz is not None
    if sample_rate_hz <= 0:
        raise ContractValidationError("sample_rate_hz必须大于0")

    return HeartRawRecord(
        schema_version=HEART_SCHEMA_VERSION,
        record_id=_require_nonempty_string(obj["record_id"], "record_id"),
        run_id=_require_nonempty_string(obj["run_id"], "run_id"),
        tank_id=_require_nonempty_string(obj["tank_id"], "tank_id"),
        device_id=_require_nonempty_string(obj["device_id"], "device_id"),
        observed_at=_require_utc_timestamp(obj["observed_at"], "observed_at"),
        received_at=_require_utc_timestamp(obj["received_at"], "received_at"),
        sequence_number=_require_optional_sequence(
            obj["sequence_number"], "sequence_number"
        ),
        measurement_window_seconds=measurement_window_seconds,
        sample_rate_hz=sample_rate_hz,
        algorithm_version=_require_nonempty_string(
            obj["algorithm_version"], "algorithm_version"
        ),
        channels=channels,
        quality=quality,
        raw_payload=_parse_raw_payload(obj["raw_payload"], "raw_payload"),
    )
