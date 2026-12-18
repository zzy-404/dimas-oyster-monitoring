from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.contracts import parse_water_record
from server.dimas_server.dashboard_service import (
    AnalysisNotReadyError,
    DashboardService,
    DashboardServiceConfig,
)
from server.dimas_server.database import DimasDatabase
from server.dimas_server.processing import ProcessingConfig, WindowProcessingService
from server.dimas_server.replay_catalog import ReplayCatalog
from server.dimas_server.service_repository import ServiceRepository
from tests.server.test_contracts import make_water_payload
from tests.server.test_result_contract import valid_result


MANIFEST = Path("demo_data/B6_v1.6/manifest.json")
UTC = timezone.utc


class FakeDifyClient:
    def __init__(self, *, needs_review: bool = False, memory: bool = False) -> None:
        self.calls: list[dict] = []
        self.needs_review = needs_review
        self.memory = memory

    def run_workflow(self, payload: dict) -> dict:
        self.calls.append(copy.deepcopy(payload))
        result = valid_result()
        result.update(
            {
                "window_id": payload["window_id"],
                "analysis_route": "FIRST_PASS_FINAL",
                "status": "warning",
                "risk_type": "water_quality_shift",
                "summary": "溶解氧持续下降，建议复核。",
                "action": "检查水质与设备状态。",
                "needs_human_review": self.needs_review,
            }
        )
        result["processing"]["llm_invoked"] = True
        result["processing"]["llm_call_count"] = 4
        if self.memory:
            result["memory_candidate"] = {
                "candidate_id": f"case:{payload['window_id']}",
                "case_type": "water_quality_shift",
                "pattern": "溶解氧下降",
                "evidence_window_ids": [payload["window_id"]],
                "review_status": "pending",
            }
        return result


class DashboardServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = DimasDatabase(Path(self.temp_dir.name) / "dashboard.sqlite3")
        self.database.initialize()
        self.repository = ServiceRepository(self.database)
        self.catalog = ReplayCatalog(MANIFEST)
        self.now = datetime(2026, 7, 31, 1, 0, tzinfo=UTC)

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def build_service(self, client: FakeDifyClient | None) -> DashboardService:
        return DashboardService(
            self.database,
            self.repository,
            self.catalog,
            client,
            DashboardServiceConfig(
                run_id="run_001",
                tank_id="tank01",
                workflow_version="oyster-monitoring-workflow-v1.6.1",
            ),
            clock=lambda: self.now,
        )

    def test_replay_warning_creates_alert_and_success_is_reused(self) -> None:
        client = FakeDifyClient()
        service = self.build_service(client)

        first = service.run_analysis(mode="replay", case_id="C10_DO_DECLINE_6")
        second = service.run_analysis(mode="replay", case_id="C10_DO_DECLINE_6")

        self.assertFalse(first.reused)
        self.assertTrue(second.reused)
        self.assertEqual(1, len(client.calls))
        self.assertEqual("succeeded", first.run.status)
        self.assertEqual(1, len(self.repository.list_open_alerts("run_001", "tank01")))
        self.assertEqual(
            0,
            service.build_dashboard(mode="live", now_utc=self.now)["alerts"]["open_count"],
        )
        self.assertEqual(
            1,
            service.build_dashboard(mode="replay", now_utc=self.now)["alerts"]["open_count"],
        )

    def test_review_and_memory_candidate_create_two_distinct_tasks(self) -> None:
        service = self.build_service(FakeDifyClient(needs_review=True, memory=True))

        service.run_analysis(mode="replay", case_id="C08_DO_DECLINE_4")

        tasks = self.repository.list_pending_review_tasks("run_001", "tank01")
        self.assertEqual({"human_review", "memory_candidate"}, {task.task_type for task in tasks})
        self.assertEqual(
            0,
            service.build_dashboard(mode="live", now_utc=self.now)["review_tasks"]["pending_count"],
        )
        self.assertEqual(
            2,
            service.build_dashboard(mode="replay", now_utc=self.now)["review_tasks"]["pending_count"],
        )

    def test_live_analysis_is_blocked_when_real_heart_is_not_ready(self) -> None:
        start = datetime(2026, 7, 31, 0, 0, tzinfo=UTC)
        for index in range(10):
            observed = start + timedelta(minutes=index, seconds=5)
            payload = copy.deepcopy(make_water_payload())
            payload.update(
                {
                    "record_id": f"live-water:{index}",
                    "run_id": "run_001",
                    "observed_at": observed.isoformat().replace("+00:00", "Z"),
                    "received_at": (observed + timedelta(seconds=1))
                    .isoformat()
                    .replace("+00:00", "Z"),
                    "sequence_number": index,
                }
            )
            self.database.ingest_water(parse_water_record(payload))
        WindowProcessingService(
            self.database,
            self.repository,
            ProcessingConfig("run_001", "tank01", start),
        ).process_due(start + timedelta(minutes=12))
        client = FakeDifyClient()

        with self.assertRaises(AnalysisNotReadyError) as raised:
            self.build_service(client).run_analysis(mode="live")

        self.assertEqual("heart_data_not_ready", raised.exception.category)
        self.assertEqual([], client.calls)

    def test_missing_dify_key_degrades_analysis_without_breaking_service(self) -> None:
        with self.assertRaises(AnalysisNotReadyError) as raised:
            self.build_service(None).run_analysis(
                mode="replay", case_id="C13_AFTER_DO_RECOVERY"
            )

        self.assertEqual("dify_not_configured", raised.exception.category)


if __name__ == "__main__":
    unittest.main()
