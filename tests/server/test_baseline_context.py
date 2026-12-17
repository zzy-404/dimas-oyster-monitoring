from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest

from server.dimas_server.context import (
    BaselinePolicy,
    ContextError,
    build_baseline_snapshot,
    enrich_aggregate_with_baseline,
)


ROOT = Path(__file__).resolve().parents[2]


class BaselineContextTests(unittest.TestCase):
    def setUp(self) -> None:
        self.start = datetime(2026, 7, 27, 0, 0, tzinfo=timezone.utc)
        self.template = json.loads(
            (ROOT / "tests" / "fixtures" / "dimas_window_v2_normal.json").read_text(
                encoding="utf-8"
            )
        )

    def make_payload(
        self,
        index: int,
        *,
        temperature: float = 25.0,
        bpm_base: float = 30.0,
    ) -> dict:
        payload = copy.deepcopy(self.template)
        window_start = self.start + timedelta(minutes=10 * index)
        window_end = window_start + timedelta(minutes=10)
        token = window_start.strftime("%Y%m%dT%H%M%SZ")
        payload.update(
            {
                "window_id": f"formal_30d_01:tank01:{token}",
                "run_id": "formal_30d_01",
                "tank_id": "tank01",
                "generated_at": window_end.isoformat().replace("+00:00", "Z"),
            }
        )
        payload["window"]["window_start"] = window_start.isoformat().replace("+00:00", "Z")
        payload["window"]["window_end"] = window_end.isoformat().replace("+00:00", "Z")
        payload["water_quality"]["temperature_c"].update(
            {
                "mean": temperature,
                "baseline_robust_z": 0.0,
                "change_flag": "stable",
            }
        )
        for oyster_index, individual in enumerate(payload["heart_rate"]["individuals"]):
            individual.update(
                {
                    "bpm_mean": bpm_base + oyster_index,
                    "quality_flag": "good",
                    "robust_z": 0.0,
                    "direction": "stable",
                    "abnormal": False,
                }
            )
        payload["heart_rate"].update(
            {
                "valid_oyster_count": 8,
                "abnormal_oyster_count": 0,
                "abnormal_ratio": 0.0,
                "group_direction": "stable",
                "baseline_ready": True,
            }
        )
        payload["data_quality"].update(
            {
                "window_valid": True,
                "water_quality_valid": True,
                "heart_rate_valid": True,
                "flags": [],
            }
        )
        payload["event_context"] = {
            "present": False,
            "visible_to_agents": False,
            "event_id": None,
            "event_type": "none",
            "phase": "none",
            "event_start": None,
            "event_end": None,
            "note": "",
        }
        return payload

    def make_aggregate(self, current_index: int) -> dict:
        payload = self.make_payload(current_index)
        return {
            "schema_version": "dimas.aggregate.v1",
            "aggregation_version": "server-aggregation-0.2",
            "window_id": payload["window_id"],
            "run_id": payload["run_id"],
            "tank_id": payload["tank_id"],
            "window": copy.deepcopy(payload["window"]),
            "minute_ids": [f"minute-{index}" for index in range(10)],
            "water_quality": copy.deepcopy(payload["water_quality"]),
            "heart_rate": copy.deepcopy(payload["heart_rate"]),
            "data_quality": copy.deepcopy(payload["data_quality"]),
        }

    def test_default_baseline_requires_24_hours_and_116_candidates(self) -> None:
        previous = [self.make_payload(index) for index in range(144)]
        current_start = self.start + timedelta(hours=24)

        ready = build_baseline_snapshot(
            previous,
            current_start,
            "current-window",
            "formal_30d_01",
            "tank01",
        )
        too_early = build_baseline_snapshot(
            previous,
            self.start + timedelta(hours=23, minutes=50),
            "early-window",
            "formal_30d_01",
            "tank01",
        )
        insufficient = copy.deepcopy(previous)
        for payload in insufficient[:29]:
            payload["data_quality"]["heart_rate_valid"] = False
            payload["data_quality"]["water_quality_valid"] = False
        insufficient_snapshot = build_baseline_snapshot(
            insufficient,
            current_start,
            "insufficient-window",
            "formal_30d_01",
            "tank01",
        )

        self.assertTrue(ready["heart_rate"]["baseline_ready"])
        self.assertEqual(144, ready["heart_rate"]["individuals"][0]["candidate_count"])
        self.assertFalse(too_early["heart_rate"]["baseline_ready"])
        self.assertFalse(insufficient_snapshot["heart_rate"]["baseline_ready"])
        self.assertEqual(
            115,
            insufficient_snapshot["heart_rate"]["individuals"][0]["candidate_count"],
        )

    def test_policy_rejects_non_positive_heart_mad_floor(self) -> None:
        with self.assertRaisesRegex(ContextError, "心率MAD下限"):
            BaselinePolicy(heart_mad_floor_bpm=0.0)

    def test_current_future_and_older_than_seven_days_never_enter_baseline(self) -> None:
        policy = BaselinePolicy(
            policy_version="test-short",
            rolling_horizon_hours=2,
            initial_span_hours=1,
            minimum_candidate_windows=5,
        )
        current_start = self.start + timedelta(hours=10)
        in_range = [self.make_payload(48 + index, temperature=25.0) for index in range(6)]
        old = self.make_payload(0, temperature=100.0)
        current = self.make_payload(60, temperature=200.0)
        future = self.make_payload(61, temperature=300.0)

        snapshot = build_baseline_snapshot(
            [future, old, *in_range, current],
            current_start,
            "current-window",
            "formal_30d_01",
            "tank01",
            policy,
        )

        temperature = snapshot["water_quality"]["temperature_c"]
        self.assertEqual(6, temperature["candidate_count"])
        self.assertEqual(25.0, temperature["baseline_median"])

    def test_event_low_quality_and_prior_abnormal_windows_are_excluded(self) -> None:
        policy = BaselinePolicy(
            policy_version="test-short",
            rolling_horizon_hours=3,
            initial_span_hours=1,
            minimum_candidate_windows=5,
        )
        previous = [self.make_payload(index) for index in range(8)]
        previous[0]["event_context"].update(
            {
                "present": True,
                "event_id": "event-1",
                "event_type": "feeding",
                "phase": "during",
                "event_start": previous[0]["window"]["window_start"],
            }
        )
        previous[1]["water_quality"]["temperature_c"]["quality_flag"] = "poor"
        previous[2]["heart_rate"]["individuals"][0]["abnormal"] = True
        previous[2]["heart_rate"]["individuals"][0]["direction"] = "elevated"
        previous[2]["heart_rate"]["individuals"][0]["robust_z"] = 3.5

        snapshot = build_baseline_snapshot(
            previous,
            self.start + timedelta(minutes=80),
            "current-window",
            "formal_30d_01",
            "tank01",
            policy,
        )

        self.assertEqual(6, snapshot["water_quality"]["temperature_c"]["candidate_count"])
        self.assertEqual(6, snapshot["heart_rate"]["individuals"][0]["candidate_count"])
        self.assertEqual(7, snapshot["heart_rate"]["individuals"][1]["candidate_count"])

    def test_mad_floor_and_current_enrichment_are_finite_and_quality_gated(self) -> None:
        policy = BaselinePolicy(
            policy_version="test-short",
            rolling_horizon_hours=3,
            initial_span_hours=1,
            minimum_candidate_windows=5,
        )
        previous = [self.make_payload(index, temperature=25.0, bpm_base=30.0) for index in range(7)]
        current_start = self.start + timedelta(minutes=70)
        aggregate = self.make_aggregate(7)
        snapshot = build_baseline_snapshot(
            previous,
            current_start,
            aggregate["window_id"],
            "formal_30d_01",
            "tank01",
            policy,
        )
        aggregate["water_quality"]["temperature_c"]["mean"] = 26.0
        aggregate["heart_rate"]["individuals"][0]["bpm_mean"] = 35.0
        aggregate["heart_rate"]["individuals"][1]["bpm_mean"] = 36.0
        aggregate["heart_rate"]["individuals"][7].update(
            {
                "quality_flag": "poor",
                "bpm_mean": 99.0,
            }
        )

        enriched = enrich_aggregate_with_baseline(aggregate, snapshot, policy)

        temperature_snapshot = snapshot["water_quality"]["temperature_c"]
        self.assertEqual(0.0, temperature_snapshot["baseline_mad"])
        self.assertEqual(0.1, temperature_snapshot["effective_mad"])
        self.assertGreater(
            enriched["water_quality"]["temperature_c"]["baseline_robust_z"],
            3.0,
        )
        self.assertEqual(
            "shift",
            enriched["water_quality"]["temperature_c"]["change_flag"],
        )

        heart = enriched["heart_rate"]
        self.assertTrue(heart["baseline_ready"])
        self.assertEqual(7, heart["valid_oyster_count"])
        self.assertEqual(2, heart["abnormal_oyster_count"])
        self.assertAlmostEqual(2 / 7, heart["abnormal_ratio"], places=6)
        self.assertEqual("elevated", heart["individuals"][0]["direction"])
        self.assertTrue(heart["individuals"][0]["abnormal"])
        self.assertEqual(0.0, heart["individuals"][0]["baseline_mad"])
        self.assertEqual("unknown", heart["individuals"][7]["direction"])
        self.assertFalse(heart["individuals"][7]["abnormal"])
        self.assertIsNone(heart["individuals"][7]["robust_z"])

    def test_current_quality_threshold_is_independent_of_baseline_ready_threshold(self) -> None:
        policy = BaselinePolicy(
            policy_version="test-seven-baselines",
            rolling_horizon_hours=3,
            initial_span_hours=1,
            minimum_candidate_windows=5,
            minimum_ready_oysters=7,
        )
        previous = [self.make_payload(index) for index in range(7)]
        aggregate = self.make_aggregate(7)
        for individual in aggregate["heart_rate"]["individuals"][6:]:
            individual["quality_flag"] = "poor"
        snapshot = build_baseline_snapshot(
            previous,
            self.start + timedelta(minutes=70),
            aggregate["window_id"],
            "formal_30d_01",
            "tank01",
            policy,
        )

        enriched = enrich_aggregate_with_baseline(aggregate, snapshot, policy)

        self.assertTrue(enriched["heart_rate"]["baseline_ready"])
        self.assertEqual(6, enriched["heart_rate"]["valid_oyster_count"])
        self.assertTrue(enriched["data_quality"]["heart_rate_valid"])
        self.assertTrue(enriched["data_quality"]["window_valid"])

    def test_baseline_readiness_uses_independent_span_for_each_field_and_oyster(self) -> None:
        policy = BaselinePolicy(
            policy_version="test-independent-spans",
            rolling_horizon_hours=4,
            initial_span_hours=2,
            minimum_candidate_windows=3,
        )
        previous = [self.make_payload(index) for index in range(24)]

        # 盐度和 O01 只有最近三个候选值；候选数达到下限，但实际时间跨度不足两小时。
        for payload in previous[:21]:
            payload["water_quality"]["salinity_ppt"]["quality_flag"] = "poor"
            for individual in payload["heart_rate"]["individuals"]:
                if individual["oyster_id"] == "O01":
                    individual["quality_flag"] = "poor"

        current_start = self.start + timedelta(hours=4)
        snapshot = build_baseline_snapshot(
            previous,
            current_start,
            "current-window",
            "formal_30d_01",
            "tank01",
            policy,
        )

        temperature = snapshot["water_quality"]["temperature_c"]
        salinity = snapshot["water_quality"]["salinity_ppt"]
        oysters = {
            item["oyster_id"]: item
            for item in snapshot["heart_rate"]["individuals"]
        }

        self.assertTrue(temperature["ready"])
        self.assertFalse(salinity["ready"])
        self.assertTrue(oysters["O02"]["ready"])
        self.assertFalse(oysters["O01"]["ready"])
        self.assertEqual(4.0, temperature["history_span_hours"])
        self.assertEqual(0.5, salinity["history_span_hours"])
        self.assertEqual(0.5, oysters["O01"]["history_span_hours"])


if __name__ == "__main__":
    unittest.main()
