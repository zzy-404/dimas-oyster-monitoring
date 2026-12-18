from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.contracts import parse_water_record
from server.dimas_server.database import DimasDatabase
from server.dimas_server.service_repository import (
    AnalysisRun,
    ExperimentEvent,
    ServiceRepository,
)
from tests.server.test_contracts import make_water_payload


class ServiceRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = DimasDatabase(Path(self.temp_dir.name) / "service.sqlite3")
        self.database.initialize()
        self.repository = ServiceRepository(self.database)

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def test_schema_v5_creates_service_tables_and_indexes(self) -> None:
        objects = self.database.list_schema_objects()

        self.assertEqual(5, self.database.get_schema_version())
        self.assertTrue(
            {
                "experiment_events",
                "analysis_runs",
                "alerts",
                "review_tasks",
            }
            <= objects["tables"]
        )
        self.assertIn("idx_events_run_start", objects["indexes"])
        self.assertIn("idx_analysis_run_started", objects["indexes"])

    def test_event_is_queryable_and_converted_to_window_context(self) -> None:
        event = ExperimentEvent(
            event_id="event-001",
            run_id="run_001",
            tank_id="tank01",
            event_type="feeding",
            phase="during",
            visible_to_agents=True,
            event_start="2026-07-31T00:05:00Z",
            event_end="2026-07-31T00:12:00Z",
            note="常规投喂",
            created_at="2026-07-31T00:04:00Z",
        )

        self.repository.create_event(event)
        events = self.repository.list_events(
            "run_001",
            "tank01",
            datetime(2026, 7, 31, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 7, 31, 1, 0, tzinfo=timezone.utc),
        )
        context = self.repository.event_context_for_window(
            "run_001",
            "tank01",
            datetime(2026, 7, 31, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 7, 31, 0, 10, tzinfo=timezone.utc),
        )

        self.assertEqual([event], events)
        self.assertEqual(
            {
                "present": True,
                "visible_to_agents": True,
                "event_id": "event-001",
                "event_type": "feeding",
                "phase": "during",
                "event_start": "2026-07-31T00:05:00Z",
                "event_end": "2026-07-31T00:12:00Z",
                "note": "常规投喂",
            },
            context,
        )

    def test_overlapping_events_return_an_auditable_conflict_context(self) -> None:
        for event_id, event_start, event_end in (
            ("event-001", "2026-07-31T00:02:00Z", "2026-07-31T00:08:00Z"),
            ("event-002", "2026-07-31T00:05:00Z", "2026-07-31T00:12:00Z"),
        ):
            self.repository.create_event(
                ExperimentEvent(
                    event_id=event_id,
                    run_id="run_001",
                    tank_id="tank01",
                    event_type="other",
                    phase="during",
                    visible_to_agents=True,
                    event_start=event_start,
                    event_end=event_end,
                    note=f"登记{event_id}",
                    created_at="2026-07-31T00:01:00Z",
                )
            )

        start = datetime(2026, 7, 31, 0, 0, tzinfo=timezone.utc)
        context = self.repository.event_context_for_window(
            "run_001", "tank01", start, start + timedelta(minutes=10)
        )
        repeated = self.repository.event_context_for_window(
            "run_001", "tank01", start, start + timedelta(minutes=10)
        )

        self.assertIsNotNone(context)
        assert context is not None
        self.assertEqual("other", context["event_type"])
        self.assertEqual("during", context["phase"])
        self.assertTrue(context["visible_to_agents"])
        self.assertEqual("2026-07-31T00:02:00Z", context["event_start"])
        self.assertEqual("2026-07-31T00:12:00Z", context["event_end"])
        self.assertIn("event-001", context["note"])
        self.assertIn("event-002", context["note"])
        self.assertNotEqual("event-002", context["event_id"])
        self.assertEqual(context, repeated)

    def test_analysis_lifecycle_and_success_reuse_are_persisted(self) -> None:
        running = AnalysisRun(
            analysis_id="analysis-001",
            window_id="window-001",
            run_id="run_001",
            tank_id="tank01",
            data_source="replay",
            workflow_version="oyster-monitoring-workflow-v1.6.1",
            status="running",
            started_at="2026-07-31T00:20:00Z",
            finished_at=None,
            latency_ms=None,
            request_sha256="a" * 64,
            result=None,
            error_category=None,
        )
        result = {
            "schema_version": "dimas.result.v1",
            "window_id": "window-001",
            "status": "warning",
        }

        self.repository.create_analysis(running)
        self.repository.finish_analysis(
            "analysis-001",
            status="succeeded",
            result=result,
            error_category=None,
            finished_at="2026-07-31T00:20:02Z",
            latency_ms=2000,
        )

        stored = self.repository.find_successful_analysis(
            "window-001", "oyster-monitoring-workflow-v1.6.1"
        )
        self.assertIsNone(
            self.repository.find_successful_analysis(
                "window-001",
                "oyster-monitoring-workflow-v1.6.1",
                data_source="live",
            )
        )
        self.assertEqual(
            stored,
            self.repository.find_successful_analysis(
                "window-001",
                "oyster-monitoring-workflow-v1.6.1",
                data_source="replay",
            ),
        )
        latest = self.repository.fetch_latest_analysis("run_001", "tank01")
        self.assertEqual("succeeded", stored.status)
        self.assertEqual(result, stored.result)
        self.assertEqual(stored, latest)
        with self.assertRaises(ValueError):
            self.repository.fetch_latest_analysis(
                "run_001", "tank01", data_source="other"
            )

    def test_alerts_and_review_tasks_are_idempotent_and_resolvable(self) -> None:
        analysis = AnalysisRun(
            analysis_id="analysis-002",
            window_id="window-002",
            run_id="run_001",
            tank_id="tank01",
            data_source="replay",
            workflow_version="oyster-monitoring-workflow-v1.6.1",
            status="succeeded",
            started_at="2026-07-31T00:30:00Z",
            finished_at="2026-07-31T00:30:02Z",
            latency_ms=2000,
            request_sha256="b" * 64,
            result={"status": "warning"},
            error_category=None,
        )
        self.repository.create_analysis(analysis)

        first_alert = self.repository.create_alert(
            analysis_id=analysis.analysis_id,
            window_id=analysis.window_id,
            run_id=analysis.run_id,
            tank_id=analysis.tank_id,
            risk_type="water_quality_shift",
            title="水质变化警告",
            summary="溶解氧持续下降",
            created_at="2026-07-31T00:30:02Z",
        )
        second_alert = self.repository.create_alert(
            analysis_id=analysis.analysis_id,
            window_id=analysis.window_id,
            run_id=analysis.run_id,
            tank_id=analysis.tank_id,
            risk_type="water_quality_shift",
            title="水质变化警告",
            summary="溶解氧持续下降",
            created_at="2026-07-31T00:30:02Z",
        )
        first_task = self.repository.create_review_task(
            analysis_id=analysis.analysis_id,
            window_id=analysis.window_id,
            run_id=analysis.run_id,
            tank_id=analysis.tank_id,
            task_type="human_review",
            title="人工复核",
            reason="模型要求人工复核",
            created_at="2026-07-31T00:30:02Z",
        )
        second_task = self.repository.create_review_task(
            analysis_id=analysis.analysis_id,
            window_id=analysis.window_id,
            run_id=analysis.run_id,
            tank_id=analysis.tank_id,
            task_type="human_review",
            title="人工复核",
            reason="模型要求人工复核",
            created_at="2026-07-31T00:30:02Z",
        )

        self.assertEqual(first_alert.alert_id, second_alert.alert_id)
        self.assertEqual(first_task.task_id, second_task.task_id)
        self.assertEqual(1, len(self.repository.list_open_alerts("run_001", "tank01")))
        self.assertEqual(
            1, len(self.repository.list_pending_review_tasks("run_001", "tank01"))
        )

        self.repository.acknowledge_alert(
            first_alert.alert_id, "2026-07-31T00:31:00Z"
        )
        self.repository.resolve_review_task(
            first_task.task_id,
            decision="approved",
            note="已由专家确认",
            resolved_at="2026-07-31T00:32:00Z",
        )
        self.assertEqual([], self.repository.list_open_alerts("run_001", "tank01"))
        self.assertEqual(
            [], self.repository.list_pending_review_tasks("run_001", "tank01")
        )

    def test_dashboard_water_and_series_use_raw_observation_time(self) -> None:
        self.database.ingest_water(parse_water_record(make_water_payload()))

        latest = self.repository.fetch_dashboard_water("pretest_001", "tank01")
        series = self.repository.fetch_water_series(
            "pretest_001",
            "tank01",
            datetime(2026, 7, 26, 23, 0, tzinfo=timezone.utc),
            datetime(2026, 7, 27, 1, 0, tzinfo=timezone.utc),
        )

        self.assertEqual("2026-07-27T00:00:05Z", latest["observed_at"])
        self.assertEqual(25.1, latest["temperature_c"])
        self.assertEqual([latest], series)
        self.assertEqual([], self.repository.fetch_latest_heart_channels("pretest_001", "tank01"))


if __name__ == "__main__":
    unittest.main()
