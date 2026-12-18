import json
from datetime import datetime, timezone
from pathlib import Path
import unittest
from unittest.mock import Mock

from server.dimas_server.dashboard_service import DashboardService, DashboardServiceConfig


NOW = datetime(2026, 8, 1, 1, 0, tzinfo=timezone.utc)
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "dimas_window_v2_normal.json"


class DashboardHeartProfilesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = Mock()
        self.service = DashboardService(
            database=Mock(),
            repository=self.repository,
            replay_catalog=Mock(),
            dify_client=None,
            config=DashboardServiceConfig(
                run_id="formal_30d_01",
                tank_id="tank01",
                workflow_version="oyster-monitoring-workflow-v1.6.1",
            ),
        )

    def test_empty_profiles_keep_eight_named_slots(self) -> None:
        self.repository.fetch_latest_model_input.return_value = None

        result = self.service.build_heart_profiles(now_utc=NOW)

        self.assertEqual("2026-08-01T01:00:00Z", result["generated_at"])
        self.assertIsNone(result["window_id"])
        self.assertFalse(result["baseline_ready"])
        self.assertEqual(0, result["valid_oyster_count"])
        self.assertEqual(8, result["expected_oyster_count"])
        self.assertEqual(6, result["minimum_valid_oyster_count"])
        self.assertEqual(
            [f"O{index:02d}" for index in range(1, 9)],
            [item["oyster_id"] for item in result["individuals"]],
        )
        self.assertTrue(all(item["bpm_mean"] is None for item in result["individuals"]))
        self.assertTrue(all(item["robust_z"] is None for item in result["individuals"]))

    def test_live_profiles_map_only_latest_heart_window_fields(self) -> None:
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.repository.fetch_latest_model_input.return_value = payload

        result = self.service.build_heart_profiles(now_utc=NOW)

        heart = payload["heart_rate"]
        self.assertEqual(payload["window_id"], result["window_id"])
        self.assertEqual(payload["window"]["window_start"], result["window_start"])
        self.assertEqual(payload["window"]["window_end"], result["window_end"])
        for key in (
            "expected_oyster_count",
            "minimum_valid_oyster_count",
            "valid_oyster_count",
            "abnormal_oyster_count",
            "abnormal_ratio",
            "median_robust_z",
            "group_direction",
            "baseline_ready",
        ):
            self.assertEqual(heart[key], result[key])
        self.assertEqual(heart["individuals"], result["individuals"])
        self.assertNotIn("history_60m", result)
        self.assertNotIn("water_quality", result)

    def test_replay_payload_is_not_exposed_as_live_profiles(self) -> None:
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        payload["data_source"] = "replay"
        self.repository.fetch_latest_model_input.return_value = payload

        result = self.service.build_heart_profiles(now_utc=NOW)

        self.assertIsNone(result["window_id"])
        self.assertFalse(result["baseline_ready"])
        self.assertEqual(0, result["valid_oyster_count"])
        self.assertTrue(all(item["bpm_mean"] is None for item in result["individuals"]))

    def test_replay_profiles_expose_explicit_software_demo_heart_data(self) -> None:
        result = self.service.build_heart_profiles(mode="replay", now_utc=NOW)

        self.assertEqual("replay", result["data_source"])
        self.assertTrue(result["synthetic"])
        self.assertTrue(result["baseline_ready"])
        self.assertEqual(8, result["valid_oyster_count"])
        self.assertEqual(2, result["abnormal_oyster_count"])
        self.assertEqual(8, len(result["individuals"]))
        self.assertTrue(all(item["bpm_mean"] is not None for item in result["individuals"]))
        self.assertTrue(any(item["abnormal"] for item in result["individuals"]))

    def test_replay_series_contains_eight_time_aligned_heart_channels(self) -> None:
        self.repository.fetch_water_series.return_value = []
        result = self.service.build_series(mode="replay", hours=1, now_utc=NOW)

        self.assertEqual(7 * 8, len(result["heart_rate"]))
        self.assertEqual(
            {f"O{index:02d}" for index in range(1, 9)},
            {item["oyster_id"] for item in result["heart_rate"]},
        )
        self.assertTrue(all(item["bpm"] is not None for item in result["heart_rate"]))
        self.assertEqual([], result["water"])


if __name__ == "__main__":
    unittest.main()
