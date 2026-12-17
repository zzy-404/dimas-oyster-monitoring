"""将边缘端确定性心率结果转换为项目内部心率协议。"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from .contracts import (
    ContractValidationError,
    HeartRawRecord,
    OYSTER_IDS,
    SENSOR_CHANNELS,
    parse_heart_record,
)
from .database import DimasDatabase, IngestResult


EDGE_SCHEMA_VERSION = "dimas.heart.edge-result.v1"
EDGE_TOP_LEVEL_FIELDS = frozenset(
    {
        "schema_version",
        "result_id",
        "observed_at",
        "sequence_number",
        "measurement_window_seconds",
        "sample_rate_hz",
        "algorithm_version",
        "channels",
        "quality",
        "raw_payload",
    }
)


class HeartEdgePayloadError(ValueError):
    """边缘心率结果不能无歧义转换为内部协议。"""


@dataclass(frozen=True, slots=True)
class HeartAdapterConfig:
    run_id: str
    tank_id: str
    device_id: str

    def __post_init__(self) -> None:
        if not self.run_id.strip():
            raise ValueError("run_id不能为空")
        if self.tank_id != "tank01":
            raise ValueError("当前单缸协议的tank_id必须是tank01")
        if not self.device_id.strip():
            raise ValueError("device_id不能为空")


def _require_mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise HeartEdgePayloadError(f"{path}必须是对象")
    return value


def _check_exact_fields(value: Mapping[str, Any]) -> None:
    actual = set(value)
    unknown = sorted(actual - EDGE_TOP_LEVEL_FIELDS)
    missing = sorted(EDGE_TOP_LEVEL_FIELDS - actual)
    if unknown:
        raise HeartEdgePayloadError(f"边缘结果包含未知字段：{', '.join(unknown)}")
    if missing:
        raise HeartEdgePayloadError(f"边缘结果缺少字段：{', '.join(missing)}")


def _require_nonempty_string(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise HeartEdgePayloadError(f"{path}必须是非空字符串")
    return value


def _utc_text(value: datetime, path: str) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise HeartEdgePayloadError(f"{path}必须包含时区")
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def _validate_channel_map(value: Any) -> None:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise HeartEdgePayloadError("channels必须是数组")
    if len(value) != 8:
        raise HeartEdgePayloadError("channels必须包含八个通道")

    seen_oysters: set[str] = set()
    seen_channels: set[int] = set()
    for index, raw_channel in enumerate(value):
        channel = _require_mapping(raw_channel, f"channels[{index}]")
        sensor_channel = channel.get("sensor_channel")
        oyster_id = channel.get("oyster_id")
        if (
            isinstance(sensor_channel, bool)
            or not isinstance(sensor_channel, int)
            or sensor_channel not in SENSOR_CHANNELS
        ):
            raise HeartEdgePayloadError("通道映射中的物理通道必须位于0至7")
        expected_oyster = OYSTER_IDS[sensor_channel]
        if oyster_id != expected_oyster:
            raise HeartEdgePayloadError(
                f"通道映射不一致：物理通道{sensor_channel}必须对应{expected_oyster}"
            )
        if oyster_id in seen_oysters or sensor_channel in seen_channels:
            raise HeartEdgePayloadError("通道映射不得包含重复个体或物理通道")
        seen_oysters.add(oyster_id)
        seen_channels.add(sensor_channel)


def build_heart_record(
    payload: Mapping[str, Any],
    config: HeartAdapterConfig,
    received_at: datetime,
) -> HeartRawRecord:
    """把一条已计算的八通道分钟结果映射为严格内部记录。"""

    edge = _require_mapping(payload, "边缘结果")
    _check_exact_fields(edge)
    if edge["schema_version"] != EDGE_SCHEMA_VERSION:
        raise HeartEdgePayloadError(
            f"schema_version必须是{EDGE_SCHEMA_VERSION}；原始光学帧不能直接接入心率结果协议"
        )
    result_id = _require_nonempty_string(edge["result_id"], "result_id")
    _validate_channel_map(edge["channels"])

    source_raw_payload = _require_mapping(edge["raw_payload"], "raw_payload")
    canonical = {
        "schema_version": "dimas.heart.raw.v1",
        "record_id": f"{config.device_id}:{result_id}",
        "run_id": config.run_id,
        "tank_id": config.tank_id,
        "device_id": config.device_id,
        "observed_at": copy.deepcopy(edge["observed_at"]),
        "received_at": _utc_text(received_at, "received_at"),
        "sequence_number": copy.deepcopy(edge["sequence_number"]),
        "measurement_window_seconds": copy.deepcopy(
            edge["measurement_window_seconds"]
        ),
        "sample_rate_hz": copy.deepcopy(edge["sample_rate_hz"]),
        "algorithm_version": copy.deepcopy(edge["algorithm_version"]),
        "channels": copy.deepcopy(edge["channels"]),
        "quality": copy.deepcopy(edge["quality"]),
        "raw_payload": {
            "source": "heart_edge_result",
            "edge_schema_version": EDGE_SCHEMA_VERSION,
            "edge_result_id": result_id,
            "payload": copy.deepcopy(dict(source_raw_payload)),
        },
    }
    try:
        return parse_heart_record(canonical)
    except ContractValidationError as exc:
        raise HeartEdgePayloadError(str(exc)) from exc


class HeartResultIngestor:
    """校验边缘结果并以首次接收时间幂等写入数据库。"""

    def __init__(self, database: DimasDatabase, config: HeartAdapterConfig) -> None:
        self.database = database
        self.config = config

    def ingest(
        self, payload: Mapping[str, Any], received_at: datetime
    ) -> IngestResult:
        candidate = build_heart_record(payload, self.config, received_at)
        existing = self.database.fetch_record(candidate.record_id)
        if existing is not None:
            existing_received_at = datetime.fromisoformat(
                existing["received_at"].replace("Z", "+00:00")
            )
            candidate = build_heart_record(
                payload, self.config, existing_received_at
            )
        return self.database.ingest_heart(candidate)
