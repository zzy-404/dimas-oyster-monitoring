"""DI-MAS 原始设备记录的 SQLite 持久化。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any

from .aggregation import (
    MinuteFrame,
    TenMinuteAggregate,
    parse_utc_text,
    require_utc,
    utc_text,
)
from .contracts import (
    HeartRawRecord,
    WaterRawRecord,
    parse_heart_record,
    parse_water_record,
)
from .context import WindowAssembly
from .sync_state import SourceStatus, SyncAttempt


class RecordConflictError(RuntimeError):
    """同一幂等编号被用于内容不同的记录。"""


_SCHEMA_VERSION = 5
_DATABASE_INITIALIZATION_LOCK = threading.RLock()


@dataclass(frozen=True, slots=True)
class IngestResult:
    record_id: str
    status: str
    content_sha256: str


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class DimasDatabase:
    """管理单个 SQLite 数据库连接及原始记录事务。"""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self._connection: sqlite3.Connection | None = None

    @property
    def connection(self) -> sqlite3.Connection:
        if self._connection is None:
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
            self._connection = sqlite3.connect(self.database_path)
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.execute("PRAGMA busy_timeout = 5000")
            journal_mode = self._connection.execute(
                "PRAGMA journal_mode"
            ).fetchone()[0].lower()
            if journal_mode != "wal":
                with _DATABASE_INITIALIZATION_LOCK:
                    journal_mode = self._connection.execute(
                        "PRAGMA journal_mode"
                    ).fetchone()[0].lower()
                    if journal_mode != "wal":
                        self._connection.execute("PRAGMA journal_mode = WAL")
        return self._connection

    def initialize(self) -> None:
        with _DATABASE_INITIALIZATION_LOCK:
            current_version = self.connection.execute(
                "PRAGMA user_version"
            ).fetchone()[0]
            if current_version >= _SCHEMA_VERSION:
                return
            sql_directory = Path(__file__).resolve().parents[1] / "sql"
            for schema_name in (
                "schema_v1.sql",
                "schema_v2.sql",
                "schema_v3.sql",
                "schema_v4.sql",
                "schema_v5.sql",
            ):
                schema = (sql_directory / schema_name).read_text(encoding="utf-8")
                self.connection.executescript(schema)
            self.connection.commit()

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def __enter__(self) -> DimasDatabase:
        self.initialize()
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.close()

    def list_schema_objects(self) -> dict[str, set[str]]:
        rows = self.connection.execute(
            "SELECT type, name FROM sqlite_master "
            "WHERE type IN ('table', 'index') AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        return {
            "tables": {row["name"] for row in rows if row["type"] == "table"},
            "indexes": {row["name"] for row in rows if row["type"] == "index"},
        }

    def get_pragmas(self) -> dict[str, int | str]:
        return {
            "foreign_keys": self.connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0],
            "journal_mode": self.connection.execute(
                "PRAGMA journal_mode"
            ).fetchone()[0].lower(),
            "busy_timeout": self.connection.execute(
                "PRAGMA busy_timeout"
            ).fetchone()[0],
        }

    def get_schema_version(self) -> int:
        return self.connection.execute("PRAGMA user_version").fetchone()[0]

    def store_sync_attempt(self, attempt: SyncAttempt) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO source_sync_attempts (
                source_id, endpoint, started_at, finished_at, status,
                http_status, business_code, fetched_count, inserted_count,
                duplicate_count, rejected_count, error_category
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                attempt.source_id,
                attempt.endpoint,
                attempt.started_at,
                attempt.finished_at,
                attempt.status,
                attempt.http_status,
                attempt.business_code,
                attempt.fetched_count,
                attempt.inserted_count,
                attempt.duplicate_count,
                attempt.rejected_count,
                attempt.error_category,
            ),
        )
        self.connection.commit()
        assert cursor.lastrowid is not None
        return int(cursor.lastrowid)

    def upsert_source_status(self, status: SourceStatus) -> None:
        self.connection.execute(
            """
            INSERT INTO source_status (
                source_id, host_id, device_name, platform_status, sync_status,
                last_error_category, last_attempt_at, last_success_at,
                last_observed_at, consecutive_failures, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id) DO UPDATE SET
                host_id = excluded.host_id,
                device_name = excluded.device_name,
                platform_status = excluded.platform_status,
                sync_status = excluded.sync_status,
                last_error_category = excluded.last_error_category,
                last_attempt_at = excluded.last_attempt_at,
                last_success_at = excluded.last_success_at,
                last_observed_at = excluded.last_observed_at,
                consecutive_failures = excluded.consecutive_failures,
                updated_at = excluded.updated_at
            """,
            (
                status.source_id,
                status.host_id,
                status.device_name,
                status.platform_status,
                status.sync_status,
                status.last_error_category,
                status.last_attempt_at,
                status.last_success_at,
                status.last_observed_at,
                status.consecutive_failures,
                status.updated_at,
            ),
        )
        self.connection.commit()

    def fetch_source_status(self, source_id: str) -> SourceStatus | None:
        row = self.connection.execute(
            "SELECT * FROM source_status WHERE source_id = ?", (source_id,)
        ).fetchone()
        if row is None:
            return None
        return SourceStatus(
            source_id=row["source_id"],
            host_id=row["host_id"],
            device_name=row["device_name"],
            platform_status=row["platform_status"],
            sync_status=row["sync_status"],
            last_error_category=row["last_error_category"],
            last_attempt_at=row["last_attempt_at"],
            last_success_at=row["last_success_at"],
            last_observed_at=row["last_observed_at"],
            consecutive_failures=row["consecutive_failures"],
            updated_at=row["updated_at"],
        )

    def fetch_latest_water_observed_at(
        self, run_id: str, tank_id: str, device_id: str
    ) -> datetime | None:
        row = self.connection.execute(
            """
            SELECT MAX(observed_at) AS latest_observed_at
            FROM ingest_records
            WHERE record_type = 'water'
              AND run_id = ? AND tank_id = ? AND device_id = ?
            """,
            (run_id, tank_id, device_id),
        ).fetchone()
        if row is None or row["latest_observed_at"] is None:
            return None
        return parse_utc_text(row["latest_observed_at"])

    def count_sync_rows(self) -> dict[str, int]:
        tables = ("source_sync_attempts", "source_status")
        return {
            table: self.connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in tables
        }

    def ingest_water(self, record: WaterRawRecord) -> IngestResult:
        normalized = record.to_dict()
        status, digest = self._begin_ingest("water", record, normalized)
        if status == "duplicate":
            return IngestResult(record.record_id, status, digest)

        measurements = record.measurements
        try:
            self.connection.execute(
                """
                INSERT INTO water_observations (
                    record_id, temperature_c, salinity_ppt, ph,
                    dissolved_oxygen_mg_l, dissolved_oxygen_saturation_pct,
                    do_probe_temperature_c, conductivity_ms_cm, tds_mg_l,
                    quality_flags_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.record_id,
                    measurements.temperature_c,
                    measurements.salinity_ppt,
                    measurements.ph,
                    measurements.dissolved_oxygen_mg_l,
                    measurements.dissolved_oxygen_saturation_pct,
                    measurements.do_probe_temperature_c,
                    measurements.conductivity_ms_cm,
                    measurements.tds_mg_l,
                    _canonical_json(list(record.quality.flags)),
                ),
            )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise
        return IngestResult(record.record_id, "inserted", digest)

    def ingest_heart(self, record: HeartRawRecord) -> IngestResult:
        normalized = record.to_dict()
        status, digest = self._begin_ingest("heart", record, normalized)
        if status == "duplicate":
            return IngestResult(record.record_id, status, digest)

        try:
            self.connection.executemany(
                """
                INSERT INTO heart_observations (
                    record_id, oyster_id, sensor_channel, bpm,
                    signal_quality, status, flags_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        record.record_id,
                        channel.oyster_id,
                        channel.sensor_channel,
                        channel.bpm,
                        channel.signal_quality,
                        channel.status,
                        _canonical_json(list(channel.flags)),
                    )
                    for channel in record.channels
                ],
            )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise
        return IngestResult(record.record_id, "inserted", digest)

    def _begin_ingest(
        self,
        record_type: str,
        record: WaterRawRecord | HeartRawRecord,
        normalized: dict[str, Any],
    ) -> tuple[str, str]:
        normalized_json = _canonical_json(normalized)
        digest = _sha256_text(normalized_json)
        existing = self.connection.execute(
            "SELECT content_sha256 FROM ingest_records WHERE record_id = ?",
            (record.record_id,),
        ).fetchone()
        if existing is not None:
            if existing["content_sha256"] == digest:
                return "duplicate", digest
            raise RecordConflictError(
                f"record_id={record.record_id}已存在，但记录内容不同"
            )

        try:
            self.connection.execute("BEGIN IMMEDIATE")
            self.connection.execute(
                """
                INSERT INTO ingest_records (
                    record_id, schema_version, record_type, run_id, tank_id,
                    device_id, observed_at, received_at, sequence_number,
                    content_sha256, normalized_json, raw_payload_json, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.record_id,
                    record.schema_version,
                    record_type,
                    record.run_id,
                    record.tank_id,
                    record.device_id,
                    record.observed_at,
                    record.received_at,
                    record.sequence_number,
                    digest,
                    normalized_json,
                    _canonical_json(record.raw_payload),
                    datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                ),
            )
        except Exception:
            self.connection.rollback()
            raise
        return "inserted", digest

    def count_rows(self) -> dict[str, int]:
        tables = ("ingest_records", "water_observations", "heart_observations")
        return {
            table: self.connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in tables
        }

    def fetch_record(self, record_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT normalized_json FROM ingest_records WHERE record_id = ?",
            (record_id,),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["normalized_json"])

    def fetch_heart_observations(self, record_id: str) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            """
            SELECT oyster_id, sensor_channel, bpm, signal_quality, status, flags_json
            FROM heart_observations
            WHERE record_id = ?
            ORDER BY oyster_id
            """,
            (record_id,),
        ).fetchall()
        return [
            {
                "oyster_id": row["oyster_id"],
                "sensor_channel": row["sensor_channel"],
                "bpm": row["bpm"],
                "signal_quality": row["signal_quality"],
                "status": row["status"],
                "flags": json.loads(row["flags_json"]),
            }
            for row in rows
        ]

    def _fetch_raw_records(
        self,
        record_type: str,
        run_id: str,
        tank_id: str,
        observed_start: datetime,
        observed_end: datetime,
        received_by: datetime | None,
    ) -> list[dict[str, Any]]:
        require_utc(observed_start, "observed_start")
        require_utc(observed_end, "observed_end")
        if observed_start >= observed_end:
            raise ValueError("observed_start必须早于observed_end")
        sql_start = observed_start - timedelta(seconds=1)
        sql_end = observed_end + timedelta(seconds=1)
        parameters: list[Any] = [
            record_type,
            run_id,
            tank_id,
            utc_text(sql_start),
            utc_text(sql_end),
        ]
        if received_by is not None:
            require_utc(received_by, "received_by")
        rows = self.connection.execute(
            """
            SELECT normalized_json
            FROM ingest_records
            WHERE record_type = ?
              AND run_id = ?
              AND tank_id = ?
              AND observed_at >= ?
              AND observed_at < ?
            """
            + " ORDER BY observed_at, received_at, record_id",
            parameters,
        ).fetchall()
        filtered: list[dict[str, Any]] = []
        for row in rows:
            value = json.loads(row["normalized_json"])
            observed_at = parse_utc_text(value["observed_at"])
            received_at = parse_utc_text(value["received_at"])
            if not observed_start <= observed_at < observed_end:
                continue
            if received_by is not None and received_at > received_by:
                continue
            filtered.append(value)
        return filtered

    def fetch_water_records(
        self,
        run_id: str,
        tank_id: str,
        observed_start: datetime,
        observed_end: datetime,
        *,
        received_by: datetime | None = None,
    ) -> list[WaterRawRecord]:
        return [
            parse_water_record(value)
            for value in self._fetch_raw_records(
                "water",
                run_id,
                tank_id,
                observed_start,
                observed_end,
                received_by,
            )
        ]

    def fetch_heart_records(
        self,
        run_id: str,
        tank_id: str,
        observed_start: datetime,
        observed_end: datetime,
        *,
        received_by: datetime | None = None,
    ) -> list[HeartRawRecord]:
        return [
            parse_heart_record(value)
            for value in self._fetch_raw_records(
                "heart",
                run_id,
                tank_id,
                observed_start,
                observed_end,
                received_by,
            )
        ]

    def store_minute_frame(self, frame: MinuteFrame) -> IngestResult:
        normalized = frame.to_dict()
        normalized_json = _canonical_json(normalized)
        digest = _sha256_text(normalized_json)
        existing = self.connection.execute(
            "SELECT content_sha256 FROM minute_frames WHERE minute_id = ?",
            (frame.minute_id,),
        ).fetchone()
        if existing is not None:
            if existing["content_sha256"] == digest:
                return IngestResult(frame.minute_id, "duplicate", digest)
            raise RecordConflictError(
                f"minute_id={frame.minute_id}已存在，但派生内容不同"
            )

        water = frame.water_quality.measurements
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            self.connection.execute(
                """
                INSERT INTO minute_frames (
                    minute_id, schema_version, run_id, tank_id,
                    minute_start, minute_end, finalized_at,
                    allowed_lateness_seconds,
                    water_source_record_ids_json, water_source_count,
                    heart_source_record_ids_json, heart_source_count,
                    selected_heart_record_id,
                    temperature_c, salinity_ppt, ph, dissolved_oxygen_mg_l,
                    dissolved_oxygen_saturation_pct, do_probe_temperature_c,
                    conductivity_ms_cm, tds_mg_l, valid_heart_channel_count,
                    late_record_count, duplicate_record_count,
                    max_clock_skew_seconds, flags_json,
                    content_sha256, normalized_json, generated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    frame.minute_id,
                    normalized["schema_version"],
                    frame.run_id,
                    frame.tank_id,
                    frame.minute_start,
                    frame.minute_end,
                    frame.finalized_at,
                    frame.data_quality.allowed_lateness_seconds,
                    _canonical_json(list(frame.water_quality.source_record_ids)),
                    frame.water_quality.source_count,
                    _canonical_json(list(frame.heart_rate.source_record_ids)),
                    frame.heart_rate.source_count,
                    frame.heart_rate.selected_record_id,
                    water.temperature_c,
                    water.salinity_ppt,
                    water.ph,
                    water.dissolved_oxygen_mg_l,
                    water.dissolved_oxygen_saturation_pct,
                    water.do_probe_temperature_c,
                    water.conductivity_ms_cm,
                    water.tds_mg_l,
                    frame.heart_rate.valid_channel_count,
                    frame.data_quality.late_record_count,
                    frame.data_quality.duplicate_record_count,
                    frame.data_quality.max_clock_skew_seconds,
                    _canonical_json(list(frame.data_quality.flags)),
                    digest,
                    normalized_json,
                    datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                ),
            )
            self.connection.executemany(
                """
                INSERT INTO minute_heart_observations (
                    minute_id, oyster_id, sensor_channel, bpm,
                    signal_quality, status, flags_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        frame.minute_id,
                        channel.oyster_id,
                        channel.sensor_channel,
                        channel.bpm,
                        channel.signal_quality,
                        channel.status,
                        _canonical_json(list(channel.flags)),
                    )
                    for channel in frame.heart_rate.channels
                ],
            )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise
        return IngestResult(frame.minute_id, "inserted", digest)

    def fetch_minute_frame(self, minute_id: str) -> MinuteFrame | None:
        row = self.connection.execute(
            "SELECT normalized_json FROM minute_frames WHERE minute_id = ?",
            (minute_id,),
        ).fetchone()
        if row is None:
            return None
        return MinuteFrame.from_dict(json.loads(row["normalized_json"]))

    def fetch_minute_frames(
        self,
        run_id: str,
        tank_id: str,
        minute_start: datetime,
        minute_end: datetime,
    ) -> list[MinuteFrame]:
        require_utc(minute_start, "minute_start")
        require_utc(minute_end, "minute_end")
        rows = self.connection.execute(
            """
            SELECT normalized_json
            FROM minute_frames
            WHERE run_id = ? AND tank_id = ?
              AND minute_start >= ? AND minute_start < ?
            ORDER BY minute_start
            """,
            (run_id, tank_id, utc_text(minute_start), utc_text(minute_end)),
        ).fetchall()
        return [
            MinuteFrame.from_dict(json.loads(row["normalized_json"]))
            for row in rows
        ]

    def store_ten_minute_aggregate(
        self, aggregate: TenMinuteAggregate
    ) -> IngestResult:
        normalized = aggregate.to_dict()
        normalized_json = _canonical_json(normalized)
        digest = _sha256_text(normalized_json)
        existing = self.connection.execute(
            "SELECT content_sha256 FROM ten_minute_windows WHERE window_id = ?",
            (aggregate.window_id,),
        ).fetchone()
        if existing is not None:
            if existing["content_sha256"] == digest:
                return IngestResult(aggregate.window_id, "duplicate", digest)
            raise RecordConflictError(
                f"window_id={aggregate.window_id}已存在，但聚合内容不同"
            )
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            self.connection.execute(
                """
                INSERT INTO ten_minute_windows (
                    window_id, schema_version, aggregation_version,
                    run_id, tank_id, window_start, window_end,
                    minute_ids_json, window_valid, content_sha256,
                    aggregate_json, generated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    aggregate.window_id,
                    normalized["schema_version"],
                    normalized["aggregation_version"],
                    aggregate.run_id,
                    aggregate.tank_id,
                    aggregate.window_start,
                    aggregate.window_end,
                    _canonical_json(list(aggregate.minute_ids)),
                    int(bool(aggregate.data_quality["window_valid"])),
                    digest,
                    normalized_json,
                    datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                ),
            )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise
        return IngestResult(aggregate.window_id, "inserted", digest)

    def fetch_ten_minute_aggregate(self, window_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT aggregate_json FROM ten_minute_windows WHERE window_id = ?",
            (window_id,),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["aggregate_json"])

    def count_derived_rows(self) -> dict[str, int]:
        tables = (
            "minute_frames",
            "minute_heart_observations",
            "ten_minute_windows",
        )
        return {
            table: self.connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in tables
        }

    def fetch_ten_minute_aggregate_by_start(
        self,
        run_id: str,
        tank_id: str,
        window_start: datetime,
    ) -> dict[str, Any] | None:
        require_utc(window_start, "window_start")
        row = self.connection.execute(
            """
            SELECT aggregate_json
            FROM ten_minute_windows
            WHERE run_id = ? AND tank_id = ? AND window_start = ?
            """,
            (run_id, tank_id, utc_text(window_start)),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["aggregate_json"])

    def store_context_assembly(self, assembly: WindowAssembly) -> IngestResult:
        payload = assembly.payload
        snapshot = assembly.baseline_snapshot
        window_id = payload["window_id"]
        if snapshot["window_id"] != window_id:
            raise ValueError("基线快照与模型输入window_id不一致")
        payload_json = _canonical_json(payload)
        snapshot_json = _canonical_json(snapshot)
        payload_digest = _sha256_text(payload_json)
        snapshot_digest = _sha256_text(snapshot_json)
        existing_payload = self.connection.execute(
            "SELECT content_sha256 FROM model_inputs WHERE window_id = ?",
            (window_id,),
        ).fetchone()
        existing_snapshot = self.connection.execute(
            "SELECT content_sha256 FROM baseline_snapshots WHERE window_id = ?",
            (window_id,),
        ).fetchone()
        if existing_payload is not None or existing_snapshot is not None:
            if (
                existing_payload is not None
                and existing_snapshot is not None
                and existing_payload["content_sha256"] == payload_digest
                and existing_snapshot["content_sha256"] == snapshot_digest
            ):
                return IngestResult(window_id, "duplicate", payload_digest)
            raise RecordConflictError(
                f"window_id={window_id}已存在，但上下文内容不同或事务不完整"
            )

        generated_at = payload["generated_at"]
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            self.connection.execute(
                """
                INSERT INTO baseline_snapshots (
                    window_id, schema_version, policy_version,
                    run_id, tank_id, as_of,
                    content_sha256, snapshot_json, generated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    window_id,
                    snapshot["schema_version"],
                    snapshot["policy_version"],
                    snapshot["run_id"],
                    snapshot["tank_id"],
                    snapshot["as_of"],
                    snapshot_digest,
                    snapshot_json,
                    generated_at,
                ),
            )
            self.connection.execute(
                """
                INSERT INTO model_inputs (
                    window_id, schema_version, run_id, tank_id,
                    window_start, window_end, data_source,
                    force_full_analysis, baseline_policy_version,
                    history_ready, baseline_ready,
                    content_sha256, payload_json, generated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    window_id,
                    payload["schema_version"],
                    payload["run_id"],
                    payload["tank_id"],
                    payload["window"]["window_start"],
                    payload["window"]["window_end"],
                    payload["data_source"],
                    int(bool(payload["force_full_analysis"])),
                    snapshot["policy_version"],
                    int(bool(payload["history_60m"]["history_ready"])),
                    int(bool(payload["heart_rate"]["baseline_ready"])),
                    payload_digest,
                    payload_json,
                    generated_at,
                ),
            )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise
        return IngestResult(window_id, "inserted", payload_digest)

    def fetch_baseline_snapshot(self, window_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT snapshot_json FROM baseline_snapshots WHERE window_id = ?",
            (window_id,),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["snapshot_json"])

    def fetch_model_input(self, window_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT payload_json FROM model_inputs WHERE window_id = ?",
            (window_id,),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["payload_json"])

    def has_later_model_input(
        self,
        run_id: str,
        tank_id: str,
        window_start: datetime,
        baseline_policy_version: str,
        *,
        data_source: str | None = None,
    ) -> bool:
        require_utc(window_start, "window_start")
        if data_source is not None and data_source not in {"live", "replay"}:
            raise ValueError("data_source必须是live或replay")
        parameters: list[Any] = [
            run_id,
            tank_id,
            utc_text(window_start),
            baseline_policy_version,
        ]
        source_clause = ""
        if data_source is not None:
            source_clause = " AND data_source = ?"
            parameters.append(data_source)
        row = self.connection.execute(
            """
            SELECT 1
            FROM model_inputs
            WHERE run_id = ? AND tank_id = ?
              AND window_start > ?
              AND baseline_policy_version = ?
            """
            + source_clause
            + """
            LIMIT 1
            """,
            parameters,
        ).fetchone()
        return row is not None

    def has_model_input_with_other_policy(
        self,
        run_id: str,
        tank_id: str,
        baseline_policy_version: str,
        *,
        data_source: str | None = None,
    ) -> bool:
        if data_source is not None and data_source not in {"live", "replay"}:
            raise ValueError("data_source必须是live或replay")
        parameters: list[Any] = [run_id, tank_id, baseline_policy_version]
        source_clause = ""
        if data_source is not None:
            source_clause = " AND data_source = ?"
            parameters.append(data_source)
        row = self.connection.execute(
            """
            SELECT 1
            FROM model_inputs
            WHERE run_id = ? AND tank_id = ?
              AND baseline_policy_version <> ?
            """
            + source_clause
            + """
            LIMIT 1
            """,
            parameters,
        ).fetchone()
        return row is not None

    def fetch_model_inputs(
        self,
        run_id: str,
        tank_id: str,
        window_start: datetime,
        window_end: datetime,
        *,
        baseline_policy_version: str | None = None,
        data_source: str | None = None,
    ) -> list[dict[str, Any]]:
        require_utc(window_start, "window_start")
        require_utc(window_end, "window_end")
        if window_start >= window_end:
            raise ValueError("window_start必须早于window_end")
        if data_source is not None and data_source not in {"live", "replay"}:
            raise ValueError("data_source必须是live或replay")
        parameters: list[Any] = [
            run_id,
            tank_id,
            utc_text(window_start),
            utc_text(window_end),
        ]
        policy_clause = ""
        if baseline_policy_version is not None:
            policy_clause = " AND baseline_policy_version = ?"
            parameters.append(baseline_policy_version)
        source_clause = ""
        if data_source is not None:
            source_clause = " AND data_source = ?"
            parameters.append(data_source)
        rows = self.connection.execute(
            """
            SELECT payload_json
            FROM model_inputs
            WHERE run_id = ? AND tank_id = ?
              AND window_start >= ? AND window_start < ?
            """
            + policy_clause
            + source_clause,
            parameters,
        ).fetchall()
        payloads = [json.loads(row["payload_json"]) for row in rows]
        return sorted(
            payloads,
            key=lambda payload: payload["window"]["window_start"],
        )

    def count_context_rows(self) -> dict[str, int]:
        tables = ("baseline_snapshots", "model_inputs")
        return {
            table: self.connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in tables
        }
