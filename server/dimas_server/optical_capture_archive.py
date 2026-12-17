"""生成并复核八通道原始光学采集批次清单。"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
from typing import Any, Mapping, Sequence


MANIFEST_SCHEMA_VERSION = "dimas.heart.optical-capture-manifest.v1"
MANIFEST_FILENAME = "manifest.json"
RAW_CSV_FIELDS = (
    "received_at_utc",
    "sample_time_us",
    "frame_seq",
    "mux_channel",
    "oyster_id",
    "prox_raw",
    "als_raw",
    "white_raw",
    "status",
)
EXPECTED_CHANNEL_MAP = tuple(
    (channel, f"O{channel + 1:02d}") for channel in range(8)
)
ALLOWED_SAMPLE_STATUSES = frozenset(
    {
        "ok",
        "channel_missing",
        "mux_error",
        "mux_select_error",
        "read_error",
        "bus_unavailable",
    }
)

MANIFEST_TOP_LEVEL_FIELDS = frozenset(
    {
        "schema_version",
        "capture_id",
        "run_id",
        "tank_id",
        "algorithm_status",
        "data_semantics",
        "device",
        "channel_map",
        "raw_csv_fields",
        "timing",
        "capture_summary",
        "files",
    }
)
DEVICE_FIELDS = frozenset(
    {
        "device_id",
        "device_id_source",
        "board_model",
        "board_model_source",
        "firmware_version",
        "firmware_version_source",
        "serial_baud",
        "serial_baud_source",
    }
)
CHANNEL_MAP_FIELDS = frozenset({"mux_channel", "oyster_id"})
TIMING_FIELDS = frozenset(
    {
        "device_time_basis",
        "first_sample_time_us",
        "last_sample_time_us",
        "received_time_basis",
        "first_received_at_utc",
        "last_received_at_utc",
    }
)
CAPTURE_SUMMARY_FIELDS = frozenset(
    {
        "capture_status",
        "capture_reasons",
        "capture_interrupted",
        "row_count",
        "sample_file_count",
        "first_frame_seq",
        "last_frame_seq",
        "invalid_line_count",
        "firmware_warning_count",
        "firmware_fatal_count",
    }
)
BASE_FILE_FIELDS = frozenset(
    {"path", "role", "size_bytes", "line_count", "sha256"}
)
SAMPLE_FILE_FIELDS = BASE_FILE_FIELDS | {"data_row_count"}
_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_FIRMWARE_PATTERN = re.compile(r"# firmware=([^\r\n\t]+)")
_CHANNEL_MAP_PATTERN = re.compile(r"# channel_map=([^\r\n\t]+)")
_FORBIDDEN_DERIVED_KEYS = frozenset({"bpm", "signal_quality"})


class OpticalCaptureArchiveError(ValueError):
    """采集目录不能形成或通过严格原始光学归档。"""


@dataclass(frozen=True, slots=True)
class CaptureManifestConfig:
    capture_id: str
    run_id: str
    tank_id: str
    device_id: str
    firmware_version: str
    board_model: str
    serial_baud: int

    def __post_init__(self) -> None:
        for field_name in ("capture_id", "run_id", "device_id"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not _IDENTIFIER_PATTERN.fullmatch(value):
                raise ValueError(
                    f"{field_name}必须由字母、数字、点、下划线或连字符组成"
                )
        if self.tank_id != "tank01":
            raise ValueError("当前单缸协议的tank_id必须是tank01")
        for field_name in ("firmware_version", "board_model"):
            value = getattr(self, field_name)
            if (
                not isinstance(value, str)
                or not value.strip()
                or len(value) > 128
                or "\n" in value
                or "\r" in value
            ):
                raise ValueError(f"{field_name}必须是长度不超过128的单行非空字符串")
        if (
            isinstance(self.serial_baud, bool)
            or not isinstance(self.serial_baud, int)
            or self.serial_baud <= 0
        ):
            raise ValueError("serial_baud必须是正整数")


@dataclass(frozen=True, slots=True)
class _CsvFileAudit:
    path: Path
    row_count: int
    channel_counts: dict[str, int]
    first_received_at_utc: str | None
    last_received_at_utc: str | None
    first_sample_time_us: int | None
    last_sample_time_us: int | None
    first_frame_seq: int | None
    last_frame_seq: int | None


@dataclass(frozen=True, slots=True)
class _CaptureCsvAudit:
    files: tuple[_CsvFileAudit, ...]
    row_count: int
    channel_counts: dict[str, int]
    first_received_at_utc: str
    last_received_at_utc: str
    first_sample_time_us: int
    last_sample_time_us: int
    first_frame_seq: int
    last_frame_seq: int


def _require_mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise OpticalCaptureArchiveError(f"{path}必须是对象")
    return value


def _check_exact_fields(
    value: Mapping[str, Any], expected: frozenset[str], path: str
) -> None:
    actual = set(value)
    unknown = sorted(actual - expected)
    missing = sorted(expected - actual)
    if unknown:
        raise OpticalCaptureArchiveError(
            f"{path}包含未知字段：{', '.join(unknown)}"
        )
    if missing:
        raise OpticalCaptureArchiveError(
            f"{path}缺少字段：{', '.join(missing)}"
        )


def _require_nonempty_string(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OpticalCaptureArchiveError(f"{path}必须是非空字符串")
    return value


def _require_int(value: Any, path: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise OpticalCaptureArchiveError(f"{path}必须是大于或等于{minimum}的整数")
    return value


def _parse_csv_int(value: str, path: str, *, maximum: int | None = None) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise OpticalCaptureArchiveError(f"{path}必须是整数") from exc
    if parsed < 0 or (maximum is not None and parsed > maximum):
        suffix = f"且不大于{maximum}" if maximum is not None else ""
        raise OpticalCaptureArchiveError(f"{path}必须为非负整数{suffix}")
    return parsed


def _parse_utc_text(value: Any, path: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise OpticalCaptureArchiveError(f"{path}必须是以Z结尾的UTC时间")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise OpticalCaptureArchiveError(f"{path}不是合法ISO 8601时间") from exc
    if parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise OpticalCaptureArchiveError(f"{path}必须使用UTC")
    return parsed


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _line_count(path: Path) -> int:
    with path.open("rb") as handle:
        return sum(1 for _ in handle)


def _safe_archive_path(root: Path, relative_path: str) -> Path:
    if not isinstance(relative_path, str) or not relative_path:
        raise OpticalCaptureArchiveError("files.path必须是非空相对路径")
    if "\\" in relative_path:
        raise OpticalCaptureArchiveError("files.path必须使用正斜杠")
    pure_path = PurePosixPath(relative_path)
    if pure_path.is_absolute() or ".." in pure_path.parts or "." in pure_path.parts:
        raise OpticalCaptureArchiveError("files.path不得越出采集目录")
    if relative_path == MANIFEST_FILENAME:
        raise OpticalCaptureArchiveError("清单不得把自身列为归档文件")
    candidate = root.joinpath(*pure_path.parts)
    try:
        candidate.resolve(strict=False).relative_to(root.resolve())
    except ValueError as exc:
        raise OpticalCaptureArchiveError("files.path不得越出采集目录") from exc
    return candidate


def _relative_archive_path(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _all_content_files(root: Path) -> dict[str, Path]:
    result: dict[str, Path] = {}
    manifest_path = root / MANIFEST_FILENAME
    for path in root.rglob("*"):
        if path.is_symlink():
            raise OpticalCaptureArchiveError(
                f"采集目录不得包含符号链接：{_relative_archive_path(root, path)}"
            )
        if path.is_file() and path != manifest_path:
            relative = _relative_archive_path(root, path)
            result[relative] = path
    return result


def _discover_source_files(root: Path) -> tuple[Path, Path, list[Path]]:
    summary_path = root / "summary.json"
    diagnostics_path = root / "diagnostics.log"
    missing = [
        path.name for path in (summary_path, diagnostics_path) if not path.is_file()
    ]
    if missing:
        raise OpticalCaptureArchiveError(f"采集目录缺少文件：{', '.join(missing)}")

    sample_paths = sorted((root / "samples").glob("part_*.csv"))
    if not sample_paths:
        raise OpticalCaptureArchiveError("采集目录缺少原始CSV分卷")
    expected_names = [f"part_{index:03d}.csv" for index in range(len(sample_paths))]
    if [path.name for path in sample_paths] != expected_names:
        raise OpticalCaptureArchiveError("原始CSV分卷编号必须从000开始连续")

    expected_paths = {
        "summary.json",
        "diagnostics.log",
        *(_relative_archive_path(root, path) for path in sample_paths),
    }
    actual_paths = set(_all_content_files(root))
    unexpected = sorted(actual_paths - expected_paths)
    if unexpected:
        raise OpticalCaptureArchiveError(
            f"采集目录包含未预期文件：{', '.join(unexpected)}"
        )
    return summary_path, diagnostics_path, sample_paths


def _read_diagnostics(path: Path) -> tuple[str, tuple[tuple[int, str], ...]]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise OpticalCaptureArchiveError("diagnostics.log无法按UTF-8读取") from exc

    firmware_versions = set(_FIRMWARE_PATTERN.findall(text))
    if len(firmware_versions) != 1:
        raise OpticalCaptureArchiveError(
            "diagnostics.log必须包含且只能确认一个固件版本"
        )
    channel_maps = set(_CHANNEL_MAP_PATTERN.findall(text))
    if len(channel_maps) != 1:
        raise OpticalCaptureArchiveError(
            "diagnostics.log必须包含且只能确认一个通道映射"
        )

    parsed_map: list[tuple[int, str]] = []
    for item in next(iter(channel_maps)).split(","):
        parts = item.split(":", maxsplit=1)
        if len(parts) != 2:
            raise OpticalCaptureArchiveError("diagnostics.log中的通道映射格式错误")
        try:
            channel = int(parts[0])
        except ValueError as exc:
            raise OpticalCaptureArchiveError(
                "diagnostics.log中的通道映射格式错误"
            ) from exc
        parsed_map.append((channel, parts[1]))
    if tuple(parsed_map) != EXPECTED_CHANNEL_MAP:
        raise OpticalCaptureArchiveError(
            "diagnostics.log中的通道映射必须为0:O01至7:O08"
        )
    return next(iter(firmware_versions)), tuple(parsed_map)


def _audit_csv_file(path: Path) -> _CsvFileAudit:
    channel_counts = {oyster_id: 0 for _, oyster_id in EXPECTED_CHANNEL_MAP}
    row_count = 0
    first_received: str | None = None
    last_received: str | None = None
    first_sample_time: int | None = None
    last_sample_time: int | None = None
    first_frame_seq: int | None = None
    last_frame_seq: int | None = None

    try:
        handle = path.open("r", encoding="utf-8", newline="")
    except OSError as exc:
        raise OpticalCaptureArchiveError(f"无法读取原始CSV：{path.name}") from exc
    with handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != RAW_CSV_FIELDS:
            raise OpticalCaptureArchiveError(
                f"{path.name}的CSV表头必须与原始光学协议完全一致"
            )
        for line_number, row in enumerate(reader, start=2):
            row_path = f"{path.name}第{line_number}行"
            if None in row or any(value is None for value in row.values()):
                raise OpticalCaptureArchiveError(f"{row_path}字段数量错误")

            received_at = row["received_at_utc"]
            _parse_utc_text(received_at, f"{row_path}.received_at_utc")
            sample_time = _parse_csv_int(
                row["sample_time_us"], f"{row_path}.sample_time_us"
            )
            frame_seq = _parse_csv_int(row["frame_seq"], f"{row_path}.frame_seq")
            mux_channel = _parse_csv_int(
                row["mux_channel"], f"{row_path}.mux_channel", maximum=7
            )
            oyster_id = row["oyster_id"]
            expected_oyster = f"O{mux_channel + 1:02d}"
            if oyster_id != expected_oyster:
                raise OpticalCaptureArchiveError(
                    f"{row_path}通道映射错误：物理通道{mux_channel}必须对应"
                    f"{expected_oyster}"
                )
            status = row["status"]
            if status not in ALLOWED_SAMPLE_STATUSES:
                raise OpticalCaptureArchiveError(f"{row_path}包含未知技术状态")

            raw_values = (row["prox_raw"], row["als_raw"], row["white_raw"])
            if status == "ok":
                if any(value == "" for value in raw_values):
                    raise OpticalCaptureArchiveError(
                        f"{row_path}的ok记录必须包含三项原始光学计数"
                    )
                for field_name, raw_value in zip(RAW_CSV_FIELDS[5:8], raw_values):
                    _parse_csv_int(
                        raw_value, f"{row_path}.{field_name}", maximum=65_535
                    )
            elif any(value != "" for value in raw_values):
                raise OpticalCaptureArchiveError(
                    f"{row_path}的异常记录必须将三项原始光学计数留空"
                )

            if row_count == 0:
                first_received = received_at
                first_sample_time = sample_time
                first_frame_seq = frame_seq
            last_received = received_at
            last_sample_time = sample_time
            last_frame_seq = frame_seq
            channel_counts[oyster_id] += 1
            row_count += 1

    if row_count == 0:
        raise OpticalCaptureArchiveError(f"{path.name}不包含任何原始记录")
    assert first_received is not None
    assert last_received is not None
    assert first_sample_time is not None
    assert last_sample_time is not None
    assert first_frame_seq is not None
    assert last_frame_seq is not None
    return _CsvFileAudit(
        path=path,
        row_count=row_count,
        channel_counts=channel_counts,
        first_received_at_utc=first_received,
        last_received_at_utc=last_received,
        first_sample_time_us=first_sample_time,
        last_sample_time_us=last_sample_time,
        first_frame_seq=first_frame_seq,
        last_frame_seq=last_frame_seq,
    )


def _audit_capture_csvs(sample_paths: Sequence[Path]) -> _CaptureCsvAudit:
    audits = tuple(_audit_csv_file(path) for path in sample_paths)
    channel_counts = {oyster_id: 0 for _, oyster_id in EXPECTED_CHANNEL_MAP}
    for audit in audits:
        for oyster_id, count in audit.channel_counts.items():
            channel_counts[oyster_id] += count
    first = audits[0]
    last = audits[-1]
    assert first.first_received_at_utc is not None
    assert last.last_received_at_utc is not None
    assert first.first_sample_time_us is not None
    assert last.last_sample_time_us is not None
    assert first.first_frame_seq is not None
    assert last.last_frame_seq is not None
    return _CaptureCsvAudit(
        files=audits,
        row_count=sum(audit.row_count for audit in audits),
        channel_counts=channel_counts,
        first_received_at_utc=first.first_received_at_utc,
        last_received_at_utc=last.last_received_at_utc,
        first_sample_time_us=first.first_sample_time_us,
        last_sample_time_us=last.last_sample_time_us,
        first_frame_seq=first.first_frame_seq,
        last_frame_seq=last.last_frame_seq,
    )


def _read_summary(path: Path, csv_audit: _CaptureCsvAudit) -> dict[str, object]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise OpticalCaptureArchiveError("summary.json不是合法UTF-8 JSON") from exc
    root = _require_mapping(payload, "summary.json")
    summary = _require_mapping(root.get("summary"), "summary.json.summary")
    summary_row_count = _require_int(
        summary.get("row_count"), "summary.json.summary.row_count"
    )
    if summary_row_count != csv_audit.row_count:
        raise OpticalCaptureArchiveError(
            f"汇总行数{summary_row_count}与CSV实际行数{csv_audit.row_count}不一致"
        )

    channels = _require_mapping(summary.get("channels"), "summary.json.channels")
    for mux_channel, oyster_id in EXPECTED_CHANNEL_MAP:
        channel = _require_mapping(
            channels.get(oyster_id), f"summary.json.channels.{oyster_id}"
        )
        if channel.get("mux_channel") != mux_channel:
            raise OpticalCaptureArchiveError(
                f"summary.json中的{oyster_id}通道映射不一致"
            )
        channel_row_count = _require_int(
            channel.get("row_count"),
            f"summary.json.channels.{oyster_id}.row_count",
        )
        if channel_row_count != csv_audit.channel_counts[oyster_id]:
            raise OpticalCaptureArchiveError(
                f"summary.json中的{oyster_id}行数与CSV不一致"
            )

    capture_status = root.get("status")
    if capture_status not in {"pass", "fail", "incomplete"}:
        raise OpticalCaptureArchiveError("summary.json.status取值无效")
    reasons = root.get("reasons")
    if (
        not isinstance(reasons, list)
        or any(not isinstance(reason, str) or not reason for reason in reasons)
    ):
        raise OpticalCaptureArchiveError("summary.json.reasons必须是字符串数组")
    capture_interrupted = root.get("capture_interrupted", False)
    if not isinstance(capture_interrupted, bool):
        raise OpticalCaptureArchiveError("capture_interrupted必须是布尔值")

    return {
        "capture_status": capture_status,
        "capture_reasons": list(reasons),
        "capture_interrupted": capture_interrupted,
        "row_count": csv_audit.row_count,
        "sample_file_count": len(csv_audit.files),
        "first_frame_seq": csv_audit.first_frame_seq,
        "last_frame_seq": csv_audit.last_frame_seq,
        "invalid_line_count": _require_int(
            summary.get("invalid_line_count", 0), "summary.json.invalid_line_count"
        ),
        "firmware_warning_count": _require_int(
            summary.get("firmware_warning_count", 0),
            "summary.json.firmware_warning_count",
        ),
        "firmware_fatal_count": _require_int(
            summary.get("firmware_fatal_count", 0),
            "summary.json.firmware_fatal_count",
        ),
    }


def _file_manifest_entry(
    root: Path, path: Path, role: str, *, data_row_count: int | None = None
) -> dict[str, object]:
    entry: dict[str, object] = {
        "path": _relative_archive_path(root, path),
        "role": role,
        "size_bytes": path.stat().st_size,
        "line_count": _line_count(path),
        "sha256": _sha256(path),
    }
    if data_row_count is not None:
        entry["data_row_count"] = data_row_count
    return entry


def _write_manifest(path: Path, payload: Mapping[str, Any]) -> None:
    serialized = json.dumps(
        payload, ensure_ascii=False, indent=2, sort_keys=True
    ) + "\n"
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(serialized, encoding="utf-8", newline="\n")
    temporary.replace(path)


def create_capture_manifest(
    capture_dir: str | Path, config: CaptureManifestConfig
) -> dict[str, object]:
    """严格检查采集目录并生成字节级确定的原始数据清单。"""

    root = Path(capture_dir)
    if not root.is_dir():
        raise OpticalCaptureArchiveError("采集目录不存在或不是目录")
    summary_path, diagnostics_path, sample_paths = _discover_source_files(root)
    firmware_version, channel_map = _read_diagnostics(diagnostics_path)
    if firmware_version != config.firmware_version:
        raise OpticalCaptureArchiveError(
            "声明的固件版本与diagnostics.log不一致"
        )
    csv_audit = _audit_capture_csvs(sample_paths)
    capture_summary = _read_summary(summary_path, csv_audit)

    files = [
        _file_manifest_entry(root, summary_path, "capture_summary"),
        _file_manifest_entry(root, diagnostics_path, "device_diagnostics"),
    ]
    files.extend(
        _file_manifest_entry(
            root,
            audit.path,
            "raw_optical_samples",
            data_row_count=audit.row_count,
        )
        for audit in csv_audit.files
    )
    manifest: dict[str, object] = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "capture_id": config.capture_id,
        "run_id": config.run_id,
        "tank_id": config.tank_id,
        "algorithm_status": "not_computed",
        "data_semantics": "raw_optical_counts_only",
        "device": {
            "device_id": config.device_id,
            "device_id_source": "operator_declared",
            "board_model": config.board_model,
            "board_model_source": "operator_declared",
            "firmware_version": config.firmware_version,
            "firmware_version_source": "diagnostics_log",
            "serial_baud": config.serial_baud,
            "serial_baud_source": "capture_configuration",
        },
        "channel_map": [
            {"mux_channel": channel, "oyster_id": oyster_id}
            for channel, oyster_id in channel_map
        ],
        "raw_csv_fields": list(RAW_CSV_FIELDS),
        "timing": {
            "device_time_basis": "esp_timer_since_boot_us",
            "first_sample_time_us": csv_audit.first_sample_time_us,
            "last_sample_time_us": csv_audit.last_sample_time_us,
            "received_time_basis": "server_utc",
            "first_received_at_utc": csv_audit.first_received_at_utc,
            "last_received_at_utc": csv_audit.last_received_at_utc,
        },
        "capture_summary": capture_summary,
        "files": files,
    }
    _write_manifest(root / MANIFEST_FILENAME, manifest)
    return manifest


def _reject_derived_fields(value: Any, path: str = "manifest") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if isinstance(key, str) and key.lower() in _FORBIDDEN_DERIVED_KEYS:
                raise OpticalCaptureArchiveError(
                    f"{path}不得包含尚未计算的派生心率字段：{key}"
                )
            _reject_derived_fields(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_derived_fields(child, f"{path}[{index}]")


def _validate_manifest_structure(payload: Mapping[str, Any]) -> None:
    _check_exact_fields(payload, MANIFEST_TOP_LEVEL_FIELDS, "manifest")
    if payload["schema_version"] != MANIFEST_SCHEMA_VERSION:
        raise OpticalCaptureArchiveError(
            f"schema_version必须是{MANIFEST_SCHEMA_VERSION}"
        )
    if payload["algorithm_status"] != "not_computed":
        raise OpticalCaptureArchiveError("algorithm_status必须保持not_computed")
    if payload["data_semantics"] != "raw_optical_counts_only":
        raise OpticalCaptureArchiveError(
            "data_semantics必须是raw_optical_counts_only"
        )
    for field_name in ("capture_id", "run_id"):
        value = _require_nonempty_string(payload[field_name], field_name)
        if not _IDENTIFIER_PATTERN.fullmatch(value):
            raise OpticalCaptureArchiveError(f"{field_name}格式无效")
    if payload["tank_id"] != "tank01":
        raise OpticalCaptureArchiveError("tank_id必须是tank01")

    device = _require_mapping(payload["device"], "device")
    _check_exact_fields(device, DEVICE_FIELDS, "device")
    for field_name in ("device_id", "board_model", "firmware_version"):
        _require_nonempty_string(device[field_name], f"device.{field_name}")
    if device["device_id_source"] != "operator_declared":
        raise OpticalCaptureArchiveError(
            "device.device_id_source必须是operator_declared"
        )
    if device["board_model_source"] != "operator_declared":
        raise OpticalCaptureArchiveError(
            "device.board_model_source必须是operator_declared"
        )
    if device["firmware_version_source"] != "diagnostics_log":
        raise OpticalCaptureArchiveError(
            "device.firmware_version_source必须是diagnostics_log"
        )
    _require_int(device["serial_baud"], "device.serial_baud", minimum=1)
    if device["serial_baud_source"] != "capture_configuration":
        raise OpticalCaptureArchiveError(
            "device.serial_baud_source必须是capture_configuration"
        )

    channel_map = payload["channel_map"]
    if not isinstance(channel_map, list) or len(channel_map) != 8:
        raise OpticalCaptureArchiveError("channel_map必须包含八个映射")
    parsed_map: list[tuple[int, str]] = []
    for index, raw_item in enumerate(channel_map):
        item = _require_mapping(raw_item, f"channel_map[{index}]")
        _check_exact_fields(item, CHANNEL_MAP_FIELDS, f"channel_map[{index}]")
        parsed_map.append((item["mux_channel"], item["oyster_id"]))
    if tuple(parsed_map) != EXPECTED_CHANNEL_MAP:
        raise OpticalCaptureArchiveError("channel_map必须严格对应0:O01至7:O08")

    if payload["raw_csv_fields"] != list(RAW_CSV_FIELDS):
        raise OpticalCaptureArchiveError("raw_csv_fields与原始CSV协议不一致")
    timing = _require_mapping(payload["timing"], "timing")
    _check_exact_fields(timing, TIMING_FIELDS, "timing")
    if timing["device_time_basis"] != "esp_timer_since_boot_us":
        raise OpticalCaptureArchiveError("device_time_basis取值无效")
    if timing["received_time_basis"] != "server_utc":
        raise OpticalCaptureArchiveError("received_time_basis取值无效")
    _require_int(timing["first_sample_time_us"], "timing.first_sample_time_us")
    _require_int(timing["last_sample_time_us"], "timing.last_sample_time_us")
    _parse_utc_text(
        timing["first_received_at_utc"], "timing.first_received_at_utc"
    )
    _parse_utc_text(
        timing["last_received_at_utc"], "timing.last_received_at_utc"
    )

    summary = _require_mapping(payload["capture_summary"], "capture_summary")
    _check_exact_fields(summary, CAPTURE_SUMMARY_FIELDS, "capture_summary")
    if summary["capture_status"] not in {"pass", "fail", "incomplete"}:
        raise OpticalCaptureArchiveError("capture_summary.capture_status取值无效")
    if not isinstance(summary["capture_reasons"], list) or any(
        not isinstance(reason, str) or not reason
        for reason in summary["capture_reasons"]
    ):
        raise OpticalCaptureArchiveError("capture_reasons必须是字符串数组")
    if not isinstance(summary["capture_interrupted"], bool):
        raise OpticalCaptureArchiveError("capture_interrupted必须是布尔值")
    for field_name in CAPTURE_SUMMARY_FIELDS - {
        "capture_status",
        "capture_reasons",
        "capture_interrupted",
    }:
        _require_int(summary[field_name], f"capture_summary.{field_name}")

    files = payload["files"]
    if not isinstance(files, list) or len(files) < 3:
        raise OpticalCaptureArchiveError("files至少应包含汇总、诊断和一个CSV分卷")
    roles: list[str] = []
    paths: list[str] = []
    for index, raw_entry in enumerate(files):
        entry = _require_mapping(raw_entry, f"files[{index}]")
        role = entry.get("role")
        expected_fields = (
            SAMPLE_FILE_FIELDS if role == "raw_optical_samples" else BASE_FILE_FIELDS
        )
        _check_exact_fields(entry, expected_fields, f"files[{index}]")
        if role not in {
            "capture_summary",
            "device_diagnostics",
            "raw_optical_samples",
        }:
            raise OpticalCaptureArchiveError(f"files[{index}].role取值无效")
        path = _require_nonempty_string(entry["path"], f"files[{index}].path")
        roles.append(role)
        paths.append(path)
        _require_int(entry["size_bytes"], f"files[{index}].size_bytes")
        _require_int(entry["line_count"], f"files[{index}].line_count")
        digest = entry["sha256"]
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            raise OpticalCaptureArchiveError(f"files[{index}].sha256格式无效")
        if role == "raw_optical_samples":
            _require_int(entry["data_row_count"], f"files[{index}].data_row_count")
    if len(set(paths)) != len(paths):
        raise OpticalCaptureArchiveError("files.path不得重复")
    if roles.count("capture_summary") != 1 or roles.count("device_diagnostics") != 1:
        raise OpticalCaptureArchiveError("files必须各包含一个汇总文件和诊断文件")
    if roles.count("raw_optical_samples") < 1:
        raise OpticalCaptureArchiveError("files必须包含原始CSV分卷")


def verify_capture_manifest(capture_dir: str | Path) -> dict[str, object]:
    """在原目录或搬运后的目录中重新验证清单、文件和原始语义。"""

    root = Path(capture_dir)
    if not root.is_dir():
        raise OpticalCaptureArchiveError("采集目录不存在或不是目录")
    manifest_path = root / MANIFEST_FILENAME
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise OpticalCaptureArchiveError("采集目录缺少manifest.json") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise OpticalCaptureArchiveError("manifest.json不是合法UTF-8 JSON") from exc
    manifest = _require_mapping(payload, "manifest")
    _reject_derived_fields(manifest)
    _validate_manifest_structure(manifest)

    entries = manifest["files"]
    assert isinstance(entries, list)
    expected_paths = {entry["path"] for entry in entries}
    actual_files = _all_content_files(root)
    actual_paths = set(actual_files)
    missing = sorted(expected_paths - actual_paths)
    if missing:
        raise OpticalCaptureArchiveError(f"采集目录存在缺失文件：{', '.join(missing)}")
    unexpected = sorted(actual_paths - expected_paths)
    if unexpected:
        raise OpticalCaptureArchiveError(
            f"采集目录存在未预期文件：{', '.join(unexpected)}"
        )

    sample_paths: list[Path] = []
    for index, raw_entry in enumerate(entries):
        entry = _require_mapping(raw_entry, f"files[{index}]")
        path = _safe_archive_path(root, entry["path"])
        if path.stat().st_size != entry["size_bytes"]:
            raise OpticalCaptureArchiveError(f"文件大小不一致：{entry['path']}")
        if _line_count(path) != entry["line_count"]:
            raise OpticalCaptureArchiveError(f"文件行数不一致：{entry['path']}")
        if _sha256(path) != entry["sha256"]:
            raise OpticalCaptureArchiveError(f"文件SHA-256不一致：{entry['path']}")
        if entry["role"] == "raw_optical_samples":
            sample_paths.append(path)

    sample_paths.sort(key=lambda path: path.name)
    csv_audit = _audit_capture_csvs(sample_paths)
    entries_by_path = {entry["path"]: entry for entry in entries}
    for audit in csv_audit.files:
        relative = _relative_archive_path(root, audit.path)
        if entries_by_path[relative]["data_row_count"] != audit.row_count:
            raise OpticalCaptureArchiveError(f"CSV数据行数与清单不一致：{relative}")

    summary_entry = next(
        entry for entry in entries if entry["role"] == "capture_summary"
    )
    diagnostics_entry = next(
        entry for entry in entries if entry["role"] == "device_diagnostics"
    )
    summary_path = _safe_archive_path(root, summary_entry["path"])
    diagnostics_path = _safe_archive_path(root, diagnostics_entry["path"])
    derived_summary = _read_summary(summary_path, csv_audit)
    firmware_version, channel_map = _read_diagnostics(diagnostics_path)

    if firmware_version != manifest["device"]["firmware_version"]:
        raise OpticalCaptureArchiveError("固件版本与清单不一致")
    expected_map = [
        {"mux_channel": channel, "oyster_id": oyster_id}
        for channel, oyster_id in channel_map
    ]
    if manifest["channel_map"] != expected_map:
        raise OpticalCaptureArchiveError("diagnostics.log通道映射与清单不一致")
    expected_timing = {
        "device_time_basis": "esp_timer_since_boot_us",
        "first_sample_time_us": csv_audit.first_sample_time_us,
        "last_sample_time_us": csv_audit.last_sample_time_us,
        "received_time_basis": "server_utc",
        "first_received_at_utc": csv_audit.first_received_at_utc,
        "last_received_at_utc": csv_audit.last_received_at_utc,
    }
    if manifest["timing"] != expected_timing:
        raise OpticalCaptureArchiveError("原始时间范围与清单不一致")
    if manifest["capture_summary"] != derived_summary:
        raise OpticalCaptureArchiveError("采集汇总与清单不一致")

    return {
        "status": "verified",
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "capture_id": manifest["capture_id"],
        "row_count": csv_audit.row_count,
        "file_count": len(entries),
        "algorithm_status": "not_computed",
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="生成或复核VCNL4040八通道原始光学采集批次清单"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    create_parser = subparsers.add_parser("create", help="校验采集目录并生成清单")
    create_parser.add_argument("capture_dir", type=Path, help="采集批次目录")
    create_parser.add_argument("--capture-id", required=True, help="全局唯一采集批次编号")
    create_parser.add_argument("--run-id", required=True, help="实验运行编号")
    create_parser.add_argument("--tank-id", default="tank01", help="养殖缸编号")
    create_parser.add_argument("--device-id", required=True, help="ESP32设备编号")
    create_parser.add_argument(
        "--firmware-version", required=True, help="必须与诊断日志一致的固件版本"
    )
    create_parser.add_argument("--board-model", required=True, help="主控板型号")
    create_parser.add_argument(
        "--serial-baud", type=int, default=115_200, help="串口波特率"
    )
    verify_parser = subparsers.add_parser("verify", help="复核搬运后的采集批次")
    verify_parser.add_argument("capture_dir", type=Path, help="采集批次目录")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        if args.command == "create":
            config = CaptureManifestConfig(
                capture_id=args.capture_id,
                run_id=args.run_id,
                tank_id=args.tank_id,
                device_id=args.device_id,
                firmware_version=args.firmware_version,
                board_model=args.board_model,
                serial_baud=args.serial_baud,
            )
            manifest = create_capture_manifest(args.capture_dir, config)
            print(
                f"原始采集清单已生成：{args.capture_dir / MANIFEST_FILENAME}；"
                f"记录数={manifest['capture_summary']['row_count']}"
            )
        else:
            result = verify_capture_manifest(args.capture_dir)
            print(
                f"原始采集批次复核通过：capture_id={result['capture_id']}；"
                f"记录数={result['row_count']}；文件数={result['file_count']}"
            )
    except (OSError, OpticalCaptureArchiveError, ValueError) as exc:
        print(f"原始采集归档失败：{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
