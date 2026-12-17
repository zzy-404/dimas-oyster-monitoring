"""用于服务器软件测试的确定性设备数据生成器。"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
import math
from typing import Any


def _require_utc(value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError("模拟数据起始时间必须是UTC时间")


def _utc_text(value: datetime) -> str:
    _require_utc(value)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def _record_time_token(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def generate_water_payload(
    observed_at: datetime,
    sequence_number: int,
    *,
    run_id: str = "simulation_001",
    tank_id: str = "tank01",
    device_id: str = "water-probe-sim-01",
) -> dict[str, Any]:
    """生成一条稳定、可重复的水质内部协议记录。"""

    _require_utc(observed_at)
    if sequence_number < 0:
        raise ValueError("sequence_number不得小于0")
    phase = sequence_number / 12.0
    received_at = observed_at + timedelta(seconds=1)
    temperature_c = round(25.0 + 0.08 * math.sin(phase), 3)
    salinity_ppt = round(28.5 + 0.05 * math.sin(phase / 2), 3)
    ph = round(8.05 + 0.01 * math.cos(phase), 3)
    dissolved_oxygen_mg_l = round(6.8 + 0.04 * math.cos(phase / 3), 3)
    return {
        "schema_version": "dimas.water.raw.v1",
        "record_id": (
            f"{device_id}:{_record_time_token(observed_at)}:{sequence_number}"
        ),
        "run_id": run_id,
        "tank_id": tank_id,
        "device_id": device_id,
        "observed_at": _utc_text(observed_at),
        "received_at": _utc_text(received_at),
        "sequence_number": sequence_number,
        "measurements": {
            "temperature_c": temperature_c,
            "salinity_ppt": salinity_ppt,
            "ph": ph,
            "dissolved_oxygen_mg_l": dissolved_oxygen_mg_l,
            "dissolved_oxygen_saturation_pct": round(91.0 + 0.5 * math.cos(phase / 3), 3),
            "do_probe_temperature_c": round(temperature_c - 0.02, 3),
            "conductivity_ms_cm": round(43.5 + 0.08 * math.sin(phase / 2), 3),
            "tds_mg_l": round(27800.0 + 25.0 * math.sin(phase / 2), 3),
        },
        "quality": {
            "time_basis": "device",
            "clock_skew_seconds": 1.0,
            "flags": [],
        },
        "raw_payload": {
            "source": "deterministic_simulator",
            "simulator_version": "0.1",
        },
    }


def generate_heart_payload(
    observed_at: datetime,
    sequence_number: int,
    *,
    run_id: str = "simulation_001",
    tank_id: str = "tank01",
    device_id: str = "esp32-heart-sim-01",
) -> dict[str, Any]:
    """生成一条稳定、可重复的八路心率内部协议记录。"""

    _require_utc(observed_at)
    if sequence_number < 0:
        raise ValueError("sequence_number不得小于0")
    channels: list[dict[str, Any]] = []
    for channel_index in range(8):
        channel_phase = sequence_number / 10.0 + channel_index * 0.35
        channels.append(
            {
                "oyster_id": f"O{channel_index + 1:02d}",
                "sensor_channel": channel_index,
                "bpm": round(27.5 + channel_index * 0.7 + 0.35 * math.sin(channel_phase), 3),
                "signal_quality": round(0.94 - channel_index * 0.005, 3),
                "status": "valid",
                "flags": [],
            }
        )
    received_at = observed_at + timedelta(seconds=61)
    return {
        "schema_version": "dimas.heart.raw.v1",
        "record_id": (
            f"{device_id}:{_record_time_token(observed_at)}:{sequence_number}"
        ),
        "run_id": run_id,
        "tank_id": tank_id,
        "device_id": device_id,
        "observed_at": _utc_text(observed_at),
        "received_at": _utc_text(received_at),
        "sequence_number": sequence_number,
        "measurement_window_seconds": 60,
        "sample_rate_hz": 10.0,
        "algorithm_version": "simulated-heart-0.1",
        "channels": channels,
        "quality": {
            "time_basis": "device",
            "clock_skew_seconds": 1.0,
            "flags": [],
        },
        "raw_payload": {
            "source": "deterministic_simulator",
            "simulator_version": "0.1",
        },
    }


def generate_minute_payloads(
    start_at: datetime,
    minute_count: int,
    *,
    run_id: str = "simulation_001",
    tank_id: str = "tank01",
) -> Iterator[tuple[dict[str, Any], dict[str, Any]]]:
    """按分钟生成水质和八路心率成对记录。"""

    _require_utc(start_at)
    if isinstance(minute_count, bool) or not isinstance(minute_count, int) or minute_count <= 0:
        raise ValueError("minute_count必须是正整数")
    for offset in range(minute_count):
        observed_at = start_at + timedelta(minutes=offset)
        sequence_number = offset + 1
        yield (
            generate_water_payload(
                observed_at,
                sequence_number,
                run_id=run_id,
                tank_id=tank_id,
            ),
            generate_heart_payload(
                observed_at,
                sequence_number,
                run_id=run_id,
                tank_id=tank_id,
            ),
        )
