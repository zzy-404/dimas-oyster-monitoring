from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest

from server.dimas_server.context import BaselinePolicy, assemble_window_v2
from tools.dimas_contract_v2 import evaluate_window


ROOT = Path(__file__).resolve().parents[2]


class WindowV2AssemblyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.start = datetime(2026, 7, 27, 0, 0, tzinfo=timezone.utc)
        self.template = json.loads(
            (ROOT / "tests" / "fixtures" / "dimas_window_v2_normal.json").read_text(
                encoding="utf-8"
            )
        )
        self.short_policy = BaselinePolicy(
            policy_version="test-short",
            rolling_horizon_hours=3,
            initial_span_hours=1,
            minimum_candidate_windows=5,
        )

    def make_payload(
        self,
        index: int,
        *,
        do_mean: float = 6.8,
        bpm_base: float = 30.0,
    ) -> dict:
        payload = copy.deepcopy(self.template)
        start = self.start + timedelta(minutes=10 * index)
        end = start + timedelta(minutes=10)
        token = start.strftime("%Y%m%dT%H%M%SZ")
        payload.update(
            {
                "window_id": f"formal_30d_01:tank01:{token}",
                "run_id": "formal_30d_01",
                "tank_id": "tank01",
                "generated_at": end.isoformat().replace("+00:00", "Z"),
            }
        )
        payload["window"]["window_start"] = start.isoformat().replace("+00:00", "Z")
        payload["window"]["window_end"] = end.isoformat().replace("+00:00", "Z")
        payload["water_quality"]["dissolved_oxygen_mg_l"].update(
            {
                "mean": do_mean,
                "quality_flag": "good",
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

    def make_aggregate(self, index: int, *, bpm_base: float = 30.0) -> dict:
        payload = self.make_payload(index, bpm_base=bpm_base)
        for statistic in payload["water_quality"].values():
            statistic["baseline_robust_z"] = None
            statistic["change_flag"] = "unknown"
        for individual in payload["heart_rate"]["individuals"]:
            individual.update(
                {
                    "baseline_bpm": None,
                    "baseline_mad": None,
                    "deviation_pct": None,
                    "robust_z": None,
                    "direction": "unknown",
                    "abnormal": False,
                }
            )
        payload["heart_rate"].update(
            {
                "abnormal_oyster_count": 0,
                "abnormal_ratio": 0.0,
                "median_robust_z": None,
                "group_direction": "unknown",
                "baseline_ready": False,
            }
        )
        return {
            "schema_version": "dimas.aggregate.v1",
            "aggregation_version": "server-aggregation-0.2",
            "window_id": payload["window_id"],
            "run_id": payload["run_id"],
            "tank_id": payload["tank_id"],
            "window": copy.deepcopy(payload["window"]),
            "minute_ids": [f"minute-{index}-{minute}" for minute in range(10)],
            "water_quality": copy.deepcopy(payload["water_quality"]),
            "heart_rate": copy.deepcopy(payload["heart_rate"]),
            "data_quality": copy.deepcopy(payload["data_quality"]),
        }

    def assert_accepted(self, payload: dict) -> dict:
        decision = evaluate_window(payload)
        self.assertNotEqual("INPUT_ERROR", decision["analysis_route"], decision["summary"])
        return decision

    def test_initial_windows_form_valid_payload_but_stay_in_baseline_building(self) -> None:
        previous = [self.make_payload(index) for index in range(6)]
        aggregate = self.make_aggregate(6)

        assembly = assemble_window_v2(
            aggregate,
            previous,
            self.start + timedelta(minutes=70),
            data_source="replay",
        )

        decision = self.assert_accepted(assembly.payload)
        self.assertEqual("dimas.window.v2", assembly.payload["schema_version"])
        self.assertTrue(assembly.payload["history_60m"]["history_ready"])
        self.assertFalse(assembly.payload["heart_rate"]["baseline_ready"])
        self.assertEqual("BASELINE_BUILDING", decision["analysis_route"])

    def test_ready_stable_baseline_uses_fast_path(self) -> None:
        previous = [self.make_payload(index) for index in range(7)]
        aggregate = self.make_aggregate(7)

        assembly = assemble_window_v2(
            aggregate,
            previous,
            self.start + timedelta(minutes=80),
            data_source="replay",
            policy=self.short_policy,
        )

        decision = self.assert_accepted(assembly.payload)
        self.assertTrue(assembly.payload["heart_rate"]["baseline_ready"])
        self.assertEqual("FAST_PATH_NORMAL", decision["analysis_route"])

    def test_two_valid_individual_shifts_trigger_physiological_route(self) -> None:
        previous = [self.make_payload(index) for index in range(7)]
        aggregate = self.make_aggregate(7)
        aggregate["heart_rate"]["individuals"][0]["bpm_mean"] = 35.0
        aggregate["heart_rate"]["individuals"][1]["bpm_mean"] = 36.0

        assembly = assemble_window_v2(
            aggregate,
            previous,
            self.start + timedelta(minutes=80),
            data_source="replay",
            policy=self.short_policy,
        )

        decision = self.assert_accepted(assembly.payload)
        self.assertEqual(2, assembly.payload["heart_rate"]["abnormal_oyster_count"])
        self.assertEqual(0.25, assembly.payload["heart_rate"]["abnormal_ratio"])
        self.assertEqual("FULL_ANALYSIS_PHYSIO", decision["analysis_route"])

    def test_progressive_water_history_can_trigger_before_baseline_is_ready(self) -> None:
        previous = [
            self.make_payload(index, do_mean=7.0 - 0.2 * index)
            for index in range(6)
        ]
        aggregate = self.make_aggregate(6)

        assembly = assemble_window_v2(
            aggregate,
            previous,
            self.start + timedelta(minutes=70),
            data_source="replay",
        )

        decision = self.assert_accepted(assembly.payload)
        self.assertFalse(assembly.payload["heart_rate"]["baseline_ready"])
        self.assertEqual(
            "progressive_fall",
            assembly.payload["history_60m"]["water_quality"]["dissolved_oxygen_mg_l"]["temporal_pattern"],
        )
        self.assertEqual("FULL_ANALYSIS_WATER", decision["analysis_route"])

    def test_hidden_event_is_preserved_without_becoming_agent_context(self) -> None:
        previous = [self.make_payload(index) for index in range(7)]
        aggregate = self.make_aggregate(7)
        event = {
            "present": True,
            "visible_to_agents": False,
            "event_id": "feeding-001",
            "event_type": "feeding",
            "phase": "during",
            "event_start": aggregate["window"]["window_start"],
            "event_end": None,
            "note": "常规喂食",
        }

        assembly = assemble_window_v2(
            aggregate,
            previous,
            self.start + timedelta(minutes=80),
            data_source="replay",
            event_context=event,
            policy=self.short_policy,
        )

        decision = self.assert_accepted(assembly.payload)
        self.assertEqual(event, assembly.payload["event_context"])
        self.assertFalse(decision["event_context_used"])
        self.assertEqual("FAST_PATH_NORMAL", decision["analysis_route"])


if __name__ == "__main__":
    unittest.main()
