from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from server.dimas_server.api import create_app
from server.dimas_server.api_config import ApiConfig, ConfigurationError, load_api_config
from server.dimas_server.contracts import parse_water_record
from server.dimas_server.database import DimasDatabase
from tests.server.test_contracts import make_water_payload
from tests.server.test_heart_adapter import make_edge_payload
from tests.server.test_result_contract import valid_result


MANIFEST = Path("demo_data/B6_v1.6/manifest.json")
NOW = datetime(2026, 7, 31, 1, 0, tzinfo=timezone.utc)


class FakeApiDifyClient:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def run_workflow(self, payload: dict) -> dict:
        self.calls.append(copy.deepcopy(payload))
        result = valid_result()
        result.update(
            {
                "window_id": payload["window_id"],
                "analysis_route": "FIRST_PASS_FINAL",
                "status": "warning",
                "risk_type": "water_quality_shift",
                "summary": "溶解氧持续下降，建议人工复核。",
                "action": "检查设备与水质。",
                "needs_human_review": True,
                "memory_candidate": {
                    "candidate_id": f"case:{payload['window_id']}",
                    "case_type": "water_quality_shift",
                    "pattern": "溶解氧下降",
                    "evidence_window_ids": [payload["window_id"]],
                    "review_status": "pending",
                },
            }
        )
        result["processing"]["llm_invoked"] = True
        result["processing"]["llm_call_count"] = 4
        return result


class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "api.sqlite3"
        self.config = ApiConfig(
            database_path=self.database_path,
            run_id="run_001",
            tank_id="tank01",
            water_source_id="mordeniot-1001",
            dify_base_url="http://127.0.0.1/v1",
            dify_api_key="test-key",
            workflow_version="oyster-monitoring-workflow-v1.6.1",
            replay_manifest=MANIFEST,
            host="127.0.0.1",
            port=8000,
            cors_origins=("http://127.0.0.1:5173",),
            heart_device_id="esp32-heart-01",
            heart_ingest_token="heart-ingest-secret",
        )
        self.dify = FakeApiDifyClient()
        self.app = create_app(
            self.config, dify_client=self.dify, clock=lambda: NOW
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_config_requires_run_id_and_hides_dify_key(self) -> None:
        environment = {
            "DIMAS_DATABASE_PATH": str(self.database_path),
            "DIMAS_REPLAY_MANIFEST": str(MANIFEST),
        }
        with self.assertRaisesRegex(ConfigurationError, "DIMAS_RUN_ID"):
            load_api_config(environment)

        loaded = load_api_config(
            dict(
                environment,
                DIMAS_RUN_ID="run_001",
                DIMAS_DIFY_API_KEY="secret",
                DIMAS_HEART_INGEST_TOKEN="heart-secret",
            )
        )
        self.assertNotIn("secret", repr(loaded))

    def test_config_enables_ten_minute_live_scheduler_by_default(self) -> None:
        loaded = load_api_config(
            {
                "DIMAS_RUN_ID": "run_001",
                "DIMAS_DIFY_API_KEY": "secret",
            }
        )

        self.assertTrue(loaded.live_analysis_enabled)
        self.assertEqual(600, loaded.live_analysis_interval_seconds)

    def test_config_can_disable_or_tune_live_scheduler(self) -> None:
        loaded = load_api_config(
            {
                "DIMAS_RUN_ID": "run_001",
                "DIMAS_DIFY_API_KEY": "secret",
                "DIMAS_LIVE_ANALYSIS_ENABLED": "false",
                "DIMAS_LIVE_ANALYSIS_INTERVAL_SECONDS": "30",
            }
        )

        self.assertFalse(loaded.live_analysis_enabled)
        self.assertEqual(30, loaded.live_analysis_interval_seconds)

    def test_health_and_empty_dashboard_have_stable_heart_slots(self) -> None:
        with TestClient(self.app) as client:
            health = client.get("/api/v1/health")
            dashboard = client.get("/api/v1/dashboard")

        self.assertEqual(200, health.status_code)
        self.assertEqual("0.7", health.json()["service_version"])
        self.assertEqual(5, health.json()["database_schema_version"])
        self.assertTrue(health.json()["dify_configured"])
        self.assertTrue(health.json()["heart_ingest_configured"])
        body = dashboard.json()
        self.assertEqual("empty", body["water"]["status"])
        self.assertEqual("not_connected", body["heart_rate"]["status"])
        self.assertEqual(8, len(body["heart_rate"]["channels"]))
        self.assertTrue(all(item["bpm"] is None for item in body["heart_rate"]["channels"]))
        self.assertFalse(body["capabilities"]["live_analysis_ready"])
        self.assertTrue(body["capabilities"]["replay_analysis_ready"])

    def test_heart_result_ingest_requires_token_and_writes_canonical_record(self) -> None:
        payload = make_edge_payload()
        payload.update(
            {
                "result_id": "minute-20260731T005900Z-000012",
                "observed_at": "2026-07-31T00:59:00Z",
            }
        )
        with TestClient(self.app) as client:
            missing = client.post("/api/v1/ingest/heart-results", json=payload)
            wrong = client.post(
                "/api/v1/ingest/heart-results",
                json=payload,
                headers={"X-DIMAS-Heart-Token": "wrong"},
            )
            inserted = client.post(
                "/api/v1/ingest/heart-results",
                json=payload,
                headers={"X-DIMAS-Heart-Token": "heart-ingest-secret"},
            )
            duplicate = client.post(
                "/api/v1/ingest/heart-results",
                json=payload,
                headers={"X-DIMAS-Heart-Token": "heart-ingest-secret"},
            )

        self.assertEqual(401, missing.status_code)
        self.assertEqual(401, wrong.status_code)
        self.assertEqual(201, inserted.status_code)
        self.assertEqual("inserted", inserted.json()["status"])
        self.assertEqual(200, duplicate.status_code)
        self.assertEqual("duplicate", duplicate.json()["status"])
        with DimasDatabase(self.database_path) as database:
            stored = database.fetch_record(inserted.json()["record_id"])
        assert stored is not None
        self.assertEqual("run_001", stored["run_id"])
        self.assertEqual("tank01", stored["tank_id"])
        self.assertEqual("2026-07-31T01:00:00Z", stored["received_at"])

    def test_heart_result_ingest_rejects_raw_optical_payload(self) -> None:
        payload = make_edge_payload()
        payload["schema_version"] = "dimas.heart.optical-frame.v1"
        payload["channels"][0]["prox_raw"] = 1234

        with TestClient(self.app) as client:
            response = client.post(
                "/api/v1/ingest/heart-results",
                json=payload,
                headers={"X-DIMAS-Heart-Token": "heart-ingest-secret"},
            )

        self.assertEqual(422, response.status_code)

    def test_heart_result_ingest_conflict_is_reported(self) -> None:
        payload = make_edge_payload()
        with TestClient(self.app) as client:
            first = client.post(
                "/api/v1/ingest/heart-results",
                json=payload,
                headers={"X-DIMAS-Heart-Token": "heart-ingest-secret"},
            )
            changed = copy.deepcopy(payload)
            changed["channels"][0]["bpm"] = 99.0
            conflict = client.post(
                "/api/v1/ingest/heart-results",
                json=changed,
                headers={"X-DIMAS-Heart-Token": "heart-ingest-secret"},
            )

        self.assertEqual(201, first.status_code)
        self.assertEqual(409, conflict.status_code)
        self.assertEqual("heart_result_conflict", conflict.json()["detail"])

    def test_heart_result_ingest_is_disabled_without_server_token(self) -> None:
        config = copy.copy(self.config)
        object.__setattr__(config, "heart_ingest_token", None)
        app = create_app(config, dify_client=self.dify, clock=lambda: NOW)

        with TestClient(app) as client:
            health = client.get("/api/v1/health")
            response = client.post(
                "/api/v1/ingest/heart-results",
                json=make_edge_payload(),
                headers={"X-DIMAS-Heart-Token": "heart-ingest-secret"},
            )

        self.assertFalse(health.json()["heart_ingest_configured"])
        self.assertEqual(503, response.status_code)
        self.assertEqual("heart_ingest_not_configured", response.json()["detail"])

    def test_dashboard_exposes_live_auto_analysis_status(self) -> None:
        with TestClient(self.app) as client:
            dashboard = client.get("/api/v1/dashboard")

        automatic = dashboard.json()["automatic_analysis"]
        self.assertTrue(automatic["enabled"])
        self.assertEqual("waiting", automatic["state"])
        self.assertEqual(600, automatic["interval_seconds"])
        self.assertEqual("live_window_not_found", automatic["last_error_category"])

    def test_heart_profiles_are_read_only_and_empty_without_live_input(self) -> None:
        with TestClient(self.app) as client:
            response = client.get("/api/v1/heart-profiles")

        self.assertEqual(200, response.status_code)
        body = response.json()
        self.assertIsNone(body["window_id"])
        self.assertFalse(body["baseline_ready"])
        self.assertEqual(0, body["valid_oyster_count"])
        self.assertEqual(8, len(body["individuals"]))
        self.assertTrue(all(item["bpm_mean"] is None for item in body["individuals"]))

    def test_replay_dashboard_and_heart_archive_use_explicit_demo_source(self) -> None:
        with TestClient(self.app) as client:
            dashboard = client.get("/api/v1/dashboard", params={"mode": "replay"})
            profiles = client.get("/api/v1/heart-profiles", params={"mode": "replay"})
            series = client.get(
                "/api/v1/series",
                params={"hours": 1, "mode": "replay"},
            )

        self.assertEqual("available", dashboard.json()["heart_rate"]["status"])
        self.assertTrue(
            all(item["bpm"] is not None for item in dashboard.json()["heart_rate"]["channels"])
        )
        self.assertEqual("replay", profiles.json()["data_source"])
        self.assertTrue(profiles.json()["synthetic"])
        self.assertEqual(8, profiles.json()["valid_oyster_count"])
        self.assertEqual(56, len(series.json()["heart_rate"]))

    def test_dashboard_and_series_show_persisted_water_without_secrets(self) -> None:
        with DimasDatabase(self.database_path) as database:
            payload = make_water_payload()
            payload.update(
                {
                    "run_id": "run_001",
                    "observed_at": "2026-07-31T00:00:05Z",
                    "received_at": "2026-07-31T00:00:06Z",
                }
            )
            database.ingest_water(parse_water_record(payload))
        with TestClient(self.app) as client:
            dashboard = client.get("/api/v1/dashboard")
            series = client.get("/api/v1/series", params={"hours": 6})
            invalid = client.get("/api/v1/series", params={"hours": 2})

        self.assertEqual(25.1, dashboard.json()["water"]["metrics"]["temperature_c"])
        self.assertEqual(1, len(series.json()["water"]))
        self.assertEqual([], series.json()["heart_rate"])
        self.assertEqual(422, invalid.status_code)
        serialized = json.dumps(dashboard.json(), ensure_ascii=False)
        self.assertNotIn("test-key", serialized)
        self.assertNotIn(str(self.database_path), serialized)

    def test_replay_analysis_is_idempotent_and_exposes_alerts_and_tasks(self) -> None:
        with TestClient(self.app) as client:
            cases = client.get("/api/v1/replay-cases")
            first = client.post(
                "/api/v1/analysis/run",
                json={"mode": "replay", "case_id": "C10_DO_DECLINE_6"},
            )
            second = client.post(
                "/api/v1/analysis/run",
                json={"mode": "replay", "case_id": "C10_DO_DECLINE_6"},
            )
            alerts = client.get("/api/v1/alerts")
            tasks = client.get("/api/v1/review-tasks")

            alert_id = alerts.json()["items"][0]["alert_id"]
            task_id = tasks.json()["items"][0]["task_id"]
            acknowledged = client.patch(f"/api/v1/alerts/{alert_id}/acknowledge")
            resolved = client.patch(
                f"/api/v1/review-tasks/{task_id}",
                json={"decision": "approved", "note": "专家已复核"},
            )

        self.assertEqual(8, len(cases.json()["items"]))
        self.assertEqual(200, first.status_code)
        self.assertFalse(first.json()["reused"])
        self.assertTrue(second.json()["reused"])
        self.assertEqual(1, len(self.dify.calls))
        self.assertEqual(1, alerts.json()["open_count"])
        self.assertEqual(2, tasks.json()["pending_count"])
        self.assertEqual(200, acknowledged.status_code)
        self.assertEqual(200, resolved.status_code)

    def test_live_analysis_without_heart_returns_conflict(self) -> None:
        with TestClient(self.app) as client:
            response = client.post(
                "/api/v1/analysis/run", json={"mode": "live"}
            )

        self.assertEqual(409, response.status_code)
        self.assertEqual("live_window_not_found", response.json()["detail"])

    def test_event_can_be_registered_and_queried(self) -> None:
        with TestClient(self.app) as client:
            created = client.post(
                "/api/v1/events",
                json={
                    "event_type": "feeding",
                    "phase": "during",
                    "visible_to_agents": True,
                    "event_start": "2026-07-31T00:30:00Z",
                    "event_end": "2026-07-31T00:40:00Z",
                    "note": "常规投喂",
                },
            )
            listed = client.get("/api/v1/events", params={"hours": 24})

        self.assertEqual(201, created.status_code)
        self.assertEqual("feeding", created.json()["event_type"])
        self.assertEqual(1, len(listed.json()["items"]))

    def test_missing_dify_key_does_not_break_dashboard(self) -> None:
        config = copy.copy(self.config)
        object.__setattr__(config, "dify_api_key", None)
        app = create_app(config, dify_client=None, clock=lambda: NOW)

        with TestClient(app) as client:
            dashboard = client.get("/api/v1/dashboard")
            analysis = client.post(
                "/api/v1/analysis/run",
                json={"mode": "replay", "case_id": "C13_AFTER_DO_RECOVERY"},
            )

        self.assertEqual(200, dashboard.status_code)
        self.assertFalse(dashboard.json()["capabilities"]["replay_analysis_ready"])
        self.assertEqual(409, analysis.status_code)
        self.assertEqual("dify_not_configured", analysis.json()["detail"])

    def test_frontend_static_site_keeps_api_routes_higher_priority(self) -> None:
        frontend_dist = Path(self.temp_dir.name) / "frontend"
        frontend_dist.mkdir()
        (frontend_dist / "index.html").write_text(
            "<!doctype html><html><body><div id='app'>DI-MAS</div></body></html>",
            encoding="utf-8",
        )
        app = create_app(
            self.config,
            dify_client=self.dify,
            clock=lambda: NOW,
            frontend_dist=frontend_dist,
        )

        with TestClient(app) as client:
            home = client.get("/")
            health = client.get("/api/v1/health")

        self.assertEqual(200, home.status_code)
        self.assertIn("text/html", home.headers["content-type"])
        self.assertIn("DI-MAS", home.text)
        self.assertEqual(200, health.status_code)
        self.assertEqual("ok", health.json()["status"])


if __name__ == "__main__":
    unittest.main()
