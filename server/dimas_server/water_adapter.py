"""将水质开放平台报文转换为项目内部水质协议。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Any, Mapping, Sequence
from zoneinfo import ZoneInfo

from .contracts import WaterRawRecord, parse_water_record


SHANGHAI = ZoneInfo("Asia/Shanghai")
PARAM_SIGNAL = 51645
PARAM_TEMPERATURE = 51650
PARAM_DO = 63753
PARAM_PH = 51647
PARAM_CONDUCTIVITY = 51646
PARAM_TDS = 51649
PARAM_SALINITY = 51648
PARAM_BATTERY = 51644


class VendorPayloadError(ValueError):
    """厂商响应无法无歧义转换。"""


@dataclass(frozen=True, slots=True)
class VendorParameterValue:
    parameter_id: int
    nickname: str
    unit: str
    raw_value: Any


@dataclass(frozen=True, slots=True)
class VendorWaterSample:
    vendor_record_id: int
    observed_local: datetime
    values_by_id: Mapping[int, VendorParameterValue]
    raw_passage: tuple[dict[str, Any], ...]
    raw_values: tuple[Any, ...]


@dataclass(frozen=True, slots=True)
class VendorHistoryBatch:
    samples: tuple[VendorWaterSample, ...]
    total: int
    rejected_count: int


@dataclass(frozen=True, slots=True)
class AdapterConfig:
    run_id: str
    tank_id: str
    device_id: str
    host_id: int


def _finite_or_none(value: Any) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _utc_text(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("时间必须带时区")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_platform_local_time(value: Any) -> datetime:
    """将平台的上海本地时间解析为带时区时间。"""

    if not isinstance(value, str):
        raise VendorPayloadError("厂商时间戳必须是字符串")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except ValueError as exc:
        raise VendorPayloadError("厂商时间戳格式无效") from exc
    return parsed.replace(tzinfo=SHANGHAI)


def _require_mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise VendorPayloadError(f"{path}必须是对象")
    return value


def _require_array(value: Any, path: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise VendorPayloadError(f"{path}必须是数组")
    return value


def _parse_parameter_definitions(
    raw_passage: Sequence[Any],
) -> tuple[tuple[dict[str, Any], ...], tuple[int, ...]]:
    passage: list[dict[str, Any]] = []
    parameter_ids: list[int] = []
    for index, raw_item in enumerate(raw_passage):
        item = _require_mapping(raw_item, f"data.passage[{index}]")
        parameter_id = item.get("passage_id")
        if isinstance(parameter_id, bool) or not isinstance(parameter_id, int):
            raise VendorPayloadError("参数编号必须是整数")
        parameter_ids.append(parameter_id)
        passage.append(dict(item))
    if len(parameter_ids) != len(set(parameter_ids)):
        raise VendorPayloadError("参数编号重复")
    return tuple(passage), tuple(parameter_ids)


def _parse_sheet(
    raw_sheet: Any,
    raw_passage: tuple[dict[str, Any], ...],
    parameter_ids: tuple[int, ...],
) -> VendorWaterSample:
    sheet = _require_mapping(raw_sheet, "data.sheet_list[]")
    record_id = sheet.get("id")
    if (
        isinstance(record_id, bool)
        or not isinstance(record_id, int)
        or record_id < 0
    ):
        raise VendorPayloadError("厂商记录编号缺失或无效")
    observed_local = parse_platform_local_time(sheet.get("ts"))
    raw_values = _require_array(sheet.get("ling_data"), "ling_data")
    if len(raw_values) != len(raw_passage):
        raise VendorPayloadError("passage与ling_data长度不一致")

    values_by_id: dict[int, VendorParameterValue] = {}
    for index, parameter_id in enumerate(parameter_ids):
        definition = raw_passage[index]
        values_by_id[parameter_id] = VendorParameterValue(
            parameter_id=parameter_id,
            nickname=str(definition.get("nickname", "")),
            unit=str(definition.get("en_unit", "")),
            raw_value=raw_values[index],
        )
    return VendorWaterSample(
        vendor_record_id=record_id,
        observed_local=observed_local,
        values_by_id=values_by_id,
        raw_passage=raw_passage,
        raw_values=tuple(raw_values),
    )


def parse_history_payload(payload: Mapping[str, Any]) -> VendorHistoryBatch:
    """解析历史页，并隔离单条无法配对的记录。"""

    root = _require_mapping(payload, "响应")
    if root.get("code") != 200:
        raise VendorPayloadError("厂商业务码不是200")
    data = _require_mapping(root.get("data"), "data")
    raw_passage_values = _require_array(data.get("passage"), "data.passage")
    raw_sheets = _require_array(data.get("sheet_list"), "data.sheet_list")
    raw_passage, parameter_ids = _parse_parameter_definitions(raw_passage_values)

    samples: list[VendorWaterSample] = []
    rejected_count = 0
    for raw_sheet in raw_sheets:
        try:
            samples.append(_parse_sheet(raw_sheet, raw_passage, parameter_ids))
        except VendorPayloadError:
            rejected_count += 1
    samples.sort(key=lambda item: (item.observed_local, item.vendor_record_id))

    raw_total = data.get("sheet_total", len(raw_sheets))
    total = raw_total if isinstance(raw_total, int) and not isinstance(raw_total, bool) else len(raw_sheets)
    return VendorHistoryBatch(tuple(samples), total, rejected_count)


def build_water_record(
    sample: VendorWaterSample,
    config: AdapterConfig,
    received_at: datetime,
) -> WaterRawRecord:
    """把一条厂商样本映射为严格的内部水质记录。"""

    def value(parameter_id: int) -> float | None:
        item = sample.values_by_id.get(parameter_id)
        return _finite_or_none(item.raw_value) if item is not None else None

    salinity_ppm = value(PARAM_SALINITY)
    measurements = {
        "temperature_c": value(PARAM_TEMPERATURE),
        "salinity_ppt": salinity_ppm / 1000.0 if salinity_ppm is not None else None,
        "ph": value(PARAM_PH),
        "dissolved_oxygen_mg_l": value(PARAM_DO),
        "dissolved_oxygen_saturation_pct": None,
        "do_probe_temperature_c": None,
        "conductivity_ms_cm": value(PARAM_CONDUCTIVITY),
        "tds_mg_l": None,
    }
    core_fields = (
        "temperature_c",
        "salinity_ppt",
        "ph",
        "dissolved_oxygen_mg_l",
    )
    flags = (
        ["partial_measurement"]
        if any(measurements[name] is None for name in core_fields)
        else []
    )
    payload = {
        "schema_version": "dimas.water.raw.v1",
        "record_id": f"mordeniot:{config.host_id}:{sample.vendor_record_id}",
        "run_id": config.run_id,
        "tank_id": config.tank_id,
        "device_id": config.device_id,
        "observed_at": _utc_text(sample.observed_local),
        "received_at": _utc_text(received_at),
        "sequence_number": sample.vendor_record_id,
        "measurements": measurements,
        "quality": {
            "time_basis": "device",
            "clock_skew_seconds": 0.0,
            "flags": flags,
        },
        "raw_payload": {
            "source": "mordeniot",
            "host_id": config.host_id,
            "sheet_id": sample.vendor_record_id,
            "observed_local": sample.observed_local.isoformat(),
            "passage": list(sample.raw_passage),
            "ling_data": list(sample.raw_values),
            "auxiliary": {
                "tds_ppm": value(PARAM_TDS),
                "signal_strength": value(PARAM_SIGNAL),
                "battery_voltage_v": value(PARAM_BATTERY),
            },
        },
    }
    return parse_water_record(payload)
