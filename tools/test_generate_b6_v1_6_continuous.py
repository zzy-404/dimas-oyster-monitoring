from __future__ import annotations

import json
import statistics
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "dimas_window_v2.schema.json"


class ContinuousB6V16SuiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools import generate_b6_v1_6_continuous as generator

        cls.generator = generator
        cls.schema = Draft202012Validator(
            json.loads(SCHEMA_PATH.read_text(encoding="utf-8")),
            format_checker=FormatChecker(),
        )
        cls.cases = generator.build_continuous_cases()

    def test_sequence_contains_all_required_operating_phases(self) -> None:
        routes = [case["expected_route"] for case in self.cases]
        for route in (
            "BASELINE_BUILDING",
            "FAST_PATH_NORMAL",
            "FULL_ANALYSIS_WATER",
            "FULL_ANALYSIS_PHYSIO",
            "FULL_ANALYSIS_COMBINED",
            "FULL_ANALYSIS_SENSOR",
            "FULL_ANALYSIS_FORCED",
            "FULL_ANALYSIS_EVENT",
        ):
            self.assertIn(route, routes, route)

    def test_each_window_is_schema_valid_and_history_is_previous_six_slots(self) -> None:
        for index, case in enumerate(self.cases):
            payload = case["payload"]
            errors = sorted(self.schema.iter_errors(payload), key=lambda error: list(error.path))
            self.assertEqual([], [error.message for error in errors], case["case_id"])
            current_start = datetime.fromisoformat(payload["window"]["window_start"].replace("Z", "+00:00"))
            history = payload["history_60m"]
            history_start = datetime.fromisoformat(history["history_start"].replace("Z", "+00:00"))
            history_end = datetime.fromisoformat(history["history_end"].replace("Z", "+00:00"))
            self.assertEqual(current_start, history_end, case["case_id"])
            self.assertEqual(current_start - timedelta(hours=1), history_start, case["case_id"])
            self.assertEqual(6, len(history["window_ids"]), case["case_id"])
            self.assertEqual(6, len(history["window_end_times"]), case["case_id"])
            previous_payloads = [item["payload"] for item in self.cases[max(0, index - 6) : index]]
            pad_count = 6 - len(previous_payloads)
            expected_ids = [None] * pad_count + [item["window_id"] for item in previous_payloads]
            expected_end_times = [None] * pad_count + [
                item["window"]["window_end"] for item in previous_payloads
            ]
            self.assertEqual(expected_ids, history["window_ids"], case["case_id"])
            self.assertEqual(expected_end_times, history["window_end_times"], case["case_id"])

    def test_local_contract_matches_independent_expected_oracle(self) -> None:
        for case in self.cases:
            self.assertEqual(case["expected_route"], case["local_route"], case["case_id"])
            self.assertEqual(
                case["expected_trigger_reasons"],
                case["local_trigger_reasons"],
                case["case_id"],
            )

    def test_heart_rate_aggregates_match_individuals_and_history(self) -> None:
        for index, case in enumerate(self.cases):
            heart_rate = case["payload"]["heart_rate"]
            abnormal_count = sum(bool(item["abnormal"]) for item in heart_rate["individuals"])
            self.assertEqual(abnormal_count, heart_rate["abnormal_oyster_count"], case["case_id"])
            self.assertAlmostEqual(
                abnormal_count / heart_rate["valid_oyster_count"],
                heart_rate["abnormal_ratio"],
                places=6,
                msg=case["case_id"],
            )

            previous_payloads = [item["payload"] for item in self.cases[max(0, index - 6) : index]]
            pad_count = 6 - len(previous_payloads)
            history = case["payload"]["history_60m"]["heart_rate"]
            expected_ratios = [None] * pad_count + [
                item["heart_rate"]["abnormal_ratio"] for item in previous_payloads
            ]
            expected_medians = [None] * pad_count + [
                statistics.median(
                    individual["bpm_mean"] for individual in item["heart_rate"]["individuals"]
                )
                for item in previous_payloads
            ]
            self.assertEqual(expected_ratios, history["group_abnormal_ratios"], case["case_id"])
            self.assertEqual(expected_medians, history["group_median_bpms"], case["case_id"])
            for oyster_index, individual_history in enumerate(history["individuals"]):
                expected_bpms = [None] * pad_count + [
                    item["heart_rate"]["individuals"][oyster_index]["bpm_mean"]
                    for item in previous_payloads
                ]
                self.assertEqual(expected_bpms, individual_history["bpm_means"], case["case_id"])

    def test_history_recovery_clears_old_trigger_before_later_event_phase(self) -> None:
        route_by_id = {case["case_id"]: case["expected_route"] for case in self.cases}
        self.assertEqual("FULL_ANALYSIS_WATER", route_by_id["C08_DO_DECLINE_4"])
        self.assertEqual("FAST_PATH_NORMAL", route_by_id["C13_AFTER_DO_RECOVERY"])
        self.assertEqual("FULL_ANALYSIS_EVENT", route_by_id["C25_VISIBLE_EVENT"])
        self.assertEqual("FAST_PATH_NORMAL", route_by_id["C26_POST_EVENT"])

    def test_input_error_cases_are_explicit(self) -> None:
        from tools import generate_b6_v1_6_continuous as generator
        from tools.dimas_contract_v2 import evaluate_window

        for case in generator.build_input_error_cases():
            decision = evaluate_window(case["payload"])
            self.assertEqual("INPUT_ERROR", decision["analysis_route"], case["case_id"])


if __name__ == "__main__":
    unittest.main()
