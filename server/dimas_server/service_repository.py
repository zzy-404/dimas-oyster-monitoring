"""最终实验控制台使用的 SQLite 查询和状态持久化。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
from typing import Any

from .aggregation import parse_utc_text, require_utc, utc_text
from .context import EVENT_PHASES, EVENT_TYPES
from .database import DimasDatabase, _canonical_json


@dataclass(frozen=True, slots=True)
class ExperimentEvent:
    event_id: str
    run_id: str
    tank_id: str
    event_type: str
    phase: str
    visible_to_agents: bool
    event_start: str
    event_end: str | None
    note: str
    created_at: str

    def __post_init__(self) -> None:
        if not all((self.event_id, self.run_id, self.tank_id)):
            raise ValueError("事件编号、实验批次和缸体编号不能为空")
        if self.tank_id != "tank01":
            raise ValueError("当前单缸协议的tank_id必须是tank01")
        if self.event_type not in EVENT_TYPES - {"none"}:
            raise ValueError("事件类型无效")
        if self.phase not in EVENT_PHASES - {"none"}:
            raise ValueError("事件阶段无效")
        start = parse_utc_text(self.event_start)
        if self.event_end is not None and parse_utc_text(self.event_end) < start:
            raise ValueError("事件结束时间不得早于开始时间")
        parse_utc_text(self.created_at)
        if len(self.note) > 1000:
            raise ValueError("事件说明不得超过1000字符")


@dataclass(frozen=True, slots=True)
class AnalysisRun:
    analysis_id: str
    window_id: str
    run_id: str
    tank_id: str
    data_source: str
    workflow_version: str
    status: str
    started_at: str
    finished_at: str | None
    latency_ms: int | None
    request_sha256: str
    result: dict[str, Any] | None
    error_category: str | None


@dataclass(frozen=True, slots=True)
class AlertRecord:
    alert_id: str
    analysis_id: str
    window_id: str
    run_id: str
    tank_id: str
    risk_type: str
    status: str
    title: str
    summary: str
    created_at: str
    acknowledged_at: str | None


@dataclass(frozen=True, slots=True)
class ReviewTask:
    task_id: str
    analysis_id: str
    window_id: str
    run_id: str
    tank_id: str
    task_type: str
    status: str
    title: str
    reason: str
    created_at: str
    resolved_at: str | None
    resolution_note: str | None


class ServiceRepository:
    def __init__(self, database: DimasDatabase) -> None:
        self.database = database

    def create_event(self, event: ExperimentEvent) -> None:
        self.database.connection.execute(
            """
            INSERT INTO experiment_events (
                event_id, run_id, tank_id, event_type, phase,
                visible_to_agents, event_start, event_end, note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.event_id,
                event.run_id,
                event.tank_id,
                event.event_type,
                event.phase,
                int(event.visible_to_agents),
                event.event_start,
                event.event_end,
                event.note,
                event.created_at,
            ),
        )
        self.database.connection.commit()

    @staticmethod
    def _event_from_row(row: Any) -> ExperimentEvent:
        return ExperimentEvent(
            event_id=row["event_id"],
            run_id=row["run_id"],
            tank_id=row["tank_id"],
            event_type=row["event_type"],
            phase=row["phase"],
            visible_to_agents=bool(row["visible_to_agents"]),
            event_start=row["event_start"],
            event_end=row["event_end"],
            note=row["note"],
            created_at=row["created_at"],
        )

    def list_events(
        self,
        run_id: str,
        tank_id: str,
        start: datetime,
        end: datetime,
    ) -> list[ExperimentEvent]:
        require_utc(start, "start")
        require_utc(end, "end")
        if start >= end:
            raise ValueError("start必须早于end")
        rows = self.database.connection.execute(
            """
            SELECT * FROM experiment_events
            WHERE run_id = ? AND tank_id = ?
              AND event_start < ?
              AND (event_end IS NULL OR event_end > ?)
            ORDER BY event_start, created_at, event_id
            """,
            (run_id, tank_id, utc_text(end), utc_text(start)),
        ).fetchall()
        return [self._event_from_row(row) for row in rows]

    def event_context_for_window(
        self,
        run_id: str,
        tank_id: str,
        start: datetime,
        end: datetime,
    ) -> dict[str, Any] | None:
        events = self.list_events(run_id, tank_id, start, end)
        if not events:
            return None
        if len(events) > 1:
            event_ids = [event.event_id for event in events]
            conflict_key = ",".join(event_ids).encode("utf-8")
            conflict_id = (
                "event-conflict:"
                + hashlib.sha256(conflict_key).hexdigest()[:16]
            )
            event_start = min(
                (parse_utc_text(event.event_start) for event in events)
            )
            event_ends = [
                parse_utc_text(event.event_end)
                for event in events
                if event.event_end is not None
            ]
            all_ended = len(event_ends) == len(events)
            event_end = max(event_ends) if all_ended else None
            note = (
                "事件上下文冲突：当前窗口命中多个事件，"
                "禁止按单一事件解释；涉及事件编号："
                + ", ".join(event_ids)
            )
            return {
                "present": True,
                "visible_to_agents": all(
                    event.visible_to_agents for event in events
                ),
                "event_id": conflict_id,
                "event_type": "other",
                "phase": "during",
                "event_start": utc_text(event_start),
                "event_end": utc_text(event_end) if event_end else None,
                "note": note[:1000],
            }
        event = events[0]
        return {
            "present": True,
            "visible_to_agents": event.visible_to_agents,
            "event_id": event.event_id,
            "event_type": event.event_type,
            "phase": event.phase,
            "event_start": event.event_start,
            "event_end": event.event_end,
            "note": event.note,
        }

    def create_analysis(self, run: AnalysisRun) -> None:
        self.database.connection.execute(
            """
            INSERT INTO analysis_runs (
                analysis_id, window_id, run_id, tank_id, data_source,
                workflow_version, status, started_at, finished_at, latency_ms,
                request_sha256, result_json, error_category
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run.analysis_id,
                run.window_id,
                run.run_id,
                run.tank_id,
                run.data_source,
                run.workflow_version,
                run.status,
                run.started_at,
                run.finished_at,
                run.latency_ms,
                run.request_sha256,
                _canonical_json(run.result) if run.result is not None else None,
                run.error_category,
            ),
        )
        self.database.connection.commit()

    def finish_analysis(
        self,
        analysis_id: str,
        *,
        status: str,
        result: dict[str, Any] | None,
        error_category: str | None,
        finished_at: str,
        latency_ms: int,
    ) -> None:
        cursor = self.database.connection.execute(
            """
            UPDATE analysis_runs
            SET status = ?, result_json = ?, error_category = ?,
                finished_at = ?, latency_ms = ?
            WHERE analysis_id = ?
            """,
            (
                status,
                _canonical_json(result) if result is not None else None,
                error_category,
                finished_at,
                latency_ms,
                analysis_id,
            ),
        )
        if cursor.rowcount != 1:
            self.database.connection.rollback()
            raise KeyError("分析执行记录不存在")
        self.database.connection.commit()

    @staticmethod
    def _analysis_from_row(row: Any) -> AnalysisRun:
        return AnalysisRun(
            analysis_id=row["analysis_id"],
            window_id=row["window_id"],
            run_id=row["run_id"],
            tank_id=row["tank_id"],
            data_source=row["data_source"],
            workflow_version=row["workflow_version"],
            status=row["status"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            latency_ms=row["latency_ms"],
            request_sha256=row["request_sha256"],
            result=json.loads(row["result_json"]) if row["result_json"] else None,
            error_category=row["error_category"],
        )

    def find_successful_analysis(
        self,
        window_id: str,
        workflow_version: str,
        data_source: str | None = None,
    ) -> AnalysisRun | None:
        parameters: list[Any] = [window_id, workflow_version]
        source_clause = ""
        if data_source is not None:
            if data_source not in {"live", "replay"}:
                raise ValueError("data_source必须是live或replay")
            source_clause = " AND data_source = ?"
            parameters.append(data_source)
        row = self.database.connection.execute(
            """
            SELECT * FROM analysis_runs
            WHERE window_id = ? AND workflow_version = ? AND status = 'succeeded'
            """
            + source_clause
            + """
            ORDER BY started_at DESC, analysis_id DESC
            LIMIT 1
            """,
            parameters,
        ).fetchone()
        return self._analysis_from_row(row) if row is not None else None

    def fetch_latest_analysis(
        self,
        run_id: str,
        tank_id: str,
        data_source: str | None = None,
    ) -> AnalysisRun | None:
        parameters: list[Any] = [run_id, tank_id]
        source_clause = ""
        if data_source is not None:
            if data_source not in {"live", "replay"}:
                raise ValueError("data_source必须是live或replay")
            source_clause = " AND data_source = ?"
            parameters.append(data_source)
        row = self.database.connection.execute(
            """
            SELECT * FROM analysis_runs
            WHERE run_id = ? AND tank_id = ?
            """
            + source_clause
            + " ORDER BY started_at DESC, analysis_id DESC LIMIT 1",
            parameters,
        ).fetchone()
        return self._analysis_from_row(row) if row is not None else None

    @staticmethod
    def _alert_from_row(row: Any) -> AlertRecord:
        return AlertRecord(**{key: row[key] for key in AlertRecord.__dataclass_fields__})

    def create_alert(
        self,
        *,
        analysis_id: str,
        window_id: str,
        run_id: str,
        tank_id: str,
        risk_type: str,
        title: str,
        summary: str,
        created_at: str,
    ) -> AlertRecord:
        alert_id = f"alert:{analysis_id}:{risk_type}"
        self.database.connection.execute(
            """
            INSERT OR IGNORE INTO alerts (
                alert_id, analysis_id, window_id, run_id, tank_id, risk_type,
                status, title, summary, created_at, acknowledged_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, NULL)
            """,
            (
                alert_id,
                analysis_id,
                window_id,
                run_id,
                tank_id,
                risk_type,
                title,
                summary,
                created_at,
            ),
        )
        self.database.connection.commit()
        row = self.database.connection.execute(
            "SELECT * FROM alerts WHERE alert_id = ?", (alert_id,)
        ).fetchone()
        assert row is not None
        return self._alert_from_row(row)

    def list_open_alerts(
        self,
        run_id: str,
        tank_id: str,
        data_source: str | None = None,
    ) -> list[AlertRecord]:
        parameters: list[Any] = [run_id, tank_id]
        source_clause = ""
        if data_source is not None:
            if data_source not in {"live", "replay"}:
                raise ValueError("data_source必须是live或replay")
            source_clause = " AND r.data_source = ?"
            parameters.append(data_source)
        rows = self.database.connection.execute(
            """
            SELECT a.* FROM alerts a
            JOIN analysis_runs r ON r.analysis_id = a.analysis_id
            WHERE a.run_id = ? AND a.tank_id = ? AND a.status = 'open'
            """
            + source_clause
            + " ORDER BY a.created_at DESC, a.alert_id DESC",
            parameters,
        ).fetchall()
        return [self._alert_from_row(row) for row in rows]

    def acknowledge_alert(self, alert_id: str, acknowledged_at: str) -> None:
        parse_utc_text(acknowledged_at)
        cursor = self.database.connection.execute(
            """
            UPDATE alerts SET status = 'acknowledged', acknowledged_at = ?
            WHERE alert_id = ? AND status = 'open'
            """,
            (acknowledged_at, alert_id),
        )
        if cursor.rowcount != 1:
            self.database.connection.rollback()
            raise KeyError("未找到待确认预警")
        self.database.connection.commit()

    @staticmethod
    def _task_from_row(row: Any) -> ReviewTask:
        return ReviewTask(**{key: row[key] for key in ReviewTask.__dataclass_fields__})

    def create_review_task(
        self,
        *,
        analysis_id: str,
        window_id: str,
        run_id: str,
        tank_id: str,
        task_type: str,
        title: str,
        reason: str,
        created_at: str,
    ) -> ReviewTask:
        task_id = f"review:{analysis_id}:{task_type}"
        self.database.connection.execute(
            """
            INSERT OR IGNORE INTO review_tasks (
                task_id, analysis_id, window_id, run_id, tank_id, task_type,
                status, title, reason, created_at, resolved_at, resolution_note
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, NULL, NULL)
            """,
            (
                task_id,
                analysis_id,
                window_id,
                run_id,
                tank_id,
                task_type,
                title,
                reason,
                created_at,
            ),
        )
        self.database.connection.commit()
        row = self.database.connection.execute(
            "SELECT * FROM review_tasks WHERE task_id = ?", (task_id,)
        ).fetchone()
        assert row is not None
        return self._task_from_row(row)

    def list_pending_review_tasks(
        self,
        run_id: str,
        tank_id: str,
        data_source: str | None = None,
    ) -> list[ReviewTask]:
        parameters: list[Any] = [run_id, tank_id]
        source_clause = ""
        if data_source is not None:
            if data_source not in {"live", "replay"}:
                raise ValueError("data_source必须是live或replay")
            source_clause = " AND r.data_source = ?"
            parameters.append(data_source)
        rows = self.database.connection.execute(
            """
            SELECT t.* FROM review_tasks t
            JOIN analysis_runs r ON r.analysis_id = t.analysis_id
            WHERE t.run_id = ? AND t.tank_id = ? AND t.status = 'pending'
            """
            + source_clause
            + " ORDER BY t.created_at DESC, t.task_id DESC",
            parameters,
        ).fetchall()
        return [self._task_from_row(row) for row in rows]

    def resolve_review_task(
        self,
        task_id: str,
        *,
        decision: str,
        note: str,
        resolved_at: str,
    ) -> None:
        if decision not in {"approved", "rejected"}:
            raise ValueError("审核决定只能是approved或rejected")
        parse_utc_text(resolved_at)
        cursor = self.database.connection.execute(
            """
            UPDATE review_tasks
            SET status = ?, resolution_note = ?, resolved_at = ?
            WHERE task_id = ? AND status = 'pending'
            """,
            (decision, note, resolved_at, task_id),
        )
        if cursor.rowcount != 1:
            self.database.connection.rollback()
            raise KeyError("未找到待处理审核任务")
        self.database.connection.commit()

    @staticmethod
    def _water_from_row(row: Any) -> dict[str, Any]:
        return {
            "observed_at": row["observed_at"],
            "temperature_c": row["temperature_c"],
            "salinity_ppt": row["salinity_ppt"],
            "ph": row["ph"],
            "dissolved_oxygen_mg_l": row["dissolved_oxygen_mg_l"],
            "conductivity_ms_cm": row["conductivity_ms_cm"],
            "tds_mg_l": row["tds_mg_l"],
        }

    def fetch_dashboard_water(
        self, run_id: str, tank_id: str
    ) -> dict[str, Any] | None:
        row = self.database.connection.execute(
            """
            SELECT i.observed_at, w.temperature_c, w.salinity_ppt, w.ph,
                   w.dissolved_oxygen_mg_l, w.conductivity_ms_cm, w.tds_mg_l
            FROM ingest_records i
            JOIN water_observations w ON w.record_id = i.record_id
            WHERE i.record_type = 'water' AND i.run_id = ? AND i.tank_id = ?
            ORDER BY i.observed_at DESC, i.record_id DESC
            LIMIT 1
            """,
            (run_id, tank_id),
        ).fetchone()
        return self._water_from_row(row) if row is not None else None

    def fetch_water_series(
        self,
        run_id: str,
        tank_id: str,
        start: datetime,
        end: datetime,
    ) -> list[dict[str, Any]]:
        require_utc(start, "start")
        require_utc(end, "end")
        if start >= end:
            raise ValueError("start必须早于end")
        rows = self.database.connection.execute(
            """
            SELECT i.observed_at, w.temperature_c, w.salinity_ppt, w.ph,
                   w.dissolved_oxygen_mg_l, w.conductivity_ms_cm, w.tds_mg_l
            FROM ingest_records i
            JOIN water_observations w ON w.record_id = i.record_id
            WHERE i.record_type = 'water' AND i.run_id = ? AND i.tank_id = ?
              AND i.observed_at >= ? AND i.observed_at < ?
            ORDER BY i.observed_at, i.record_id
            """,
            (run_id, tank_id, utc_text(start), utc_text(end)),
        ).fetchall()
        return [self._water_from_row(row) for row in rows]

    def fetch_latest_heart_channels(
        self, run_id: str, tank_id: str
    ) -> list[dict[str, Any]]:
        record = self.database.connection.execute(
            """
            SELECT record_id, observed_at
            FROM ingest_records
            WHERE record_type = 'heart' AND run_id = ? AND tank_id = ?
            ORDER BY observed_at DESC, record_id DESC
            LIMIT 1
            """,
            (run_id, tank_id),
        ).fetchone()
        if record is None:
            return []
        channels = self.database.fetch_heart_observations(record["record_id"])
        return [dict(channel, observed_at=record["observed_at"]) for channel in channels]

    def fetch_heart_series(
        self,
        run_id: str,
        tank_id: str,
        start: datetime,
        end: datetime,
    ) -> list[dict[str, Any]]:
        require_utc(start, "start")
        require_utc(end, "end")
        if start >= end:
            raise ValueError("start必须早于end")
        rows = self.database.connection.execute(
            """
            SELECT i.observed_at, h.oyster_id, h.sensor_channel, h.bpm,
                   h.signal_quality, h.status, h.flags_json
            FROM ingest_records i
            JOIN heart_observations h ON h.record_id = i.record_id
            WHERE i.record_type = 'heart' AND i.run_id = ? AND i.tank_id = ?
              AND i.observed_at >= ? AND i.observed_at < ?
            ORDER BY i.observed_at, h.oyster_id
            """,
            (run_id, tank_id, utc_text(start), utc_text(end)),
        ).fetchall()
        return [
            {
                "observed_at": row["observed_at"],
                "oyster_id": row["oyster_id"],
                "sensor_channel": row["sensor_channel"],
                "bpm": row["bpm"],
                "signal_quality": row["signal_quality"],
                "status": row["status"],
                "flags": json.loads(row["flags_json"]),
            }
            for row in rows
        ]

    def fetch_latest_minute_start(
        self, run_id: str, tank_id: str
    ) -> datetime | None:
        row = self.database.connection.execute(
            """
            SELECT MAX(minute_start) AS value FROM minute_frames
            WHERE run_id = ? AND tank_id = ?
            """,
            (run_id, tank_id),
        ).fetchone()
        return parse_utc_text(row["value"]) if row and row["value"] else None

    def fetch_latest_model_input(
        self,
        run_id: str,
        tank_id: str,
        data_source: str | None = None,
    ) -> dict[str, Any] | None:
        parameters: list[Any] = [run_id, tank_id]
        source_clause = ""
        if data_source is not None:
            if data_source not in {"live", "replay"}:
                raise ValueError("data_source必须是live或replay")
            source_clause = " AND data_source = ?"
            parameters.append(data_source)
        row = self.database.connection.execute(
            """
            SELECT payload_json FROM model_inputs
            WHERE run_id = ? AND tank_id = ?
            """
            + source_clause
            + """
            ORDER BY window_start DESC, window_id DESC
            LIMIT 1
            """,
            parameters,
        ).fetchone()
        return json.loads(row["payload_json"]) if row is not None else None

    def fetch_latest_window_start(
        self, run_id: str, tank_id: str
    ) -> datetime | None:
        row = self.database.connection.execute(
            """
            SELECT MAX(window_start) AS value FROM ten_minute_windows
            WHERE run_id = ? AND tank_id = ?
            """,
            (run_id, tank_id),
        ).fetchone()
        return parse_utc_text(row["value"]) if row and row["value"] else None

    def fetch_latest_model_input_window_start(
        self,
        run_id: str,
        tank_id: str,
        data_source: str | None = None,
    ) -> datetime | None:
        parameters: list[Any] = [run_id, tank_id]
        source_clause = ""
        if data_source is not None:
            if data_source not in {"live", "replay"}:
                raise ValueError("data_source必须是live或replay")
            source_clause = " AND data_source = ?"
            parameters.append(data_source)
        row = self.database.connection.execute(
            """
            SELECT MAX(window_start) AS value FROM model_inputs
            WHERE run_id = ? AND tank_id = ?
            """
            + source_clause,
            parameters,
        ).fetchone()
        return parse_utc_text(row["value"]) if row and row["value"] else None
