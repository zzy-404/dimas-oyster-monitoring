from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "tools" / "dimas_contract_v2.py"
SCHEMA_PATH = ROOT / "schemas" / "dimas_window_v2.schema.json"
V1_NORMAL_PATH = ROOT / "tests" / "fixtures" / "dimas_window_normal.json"


WATER_HISTORY_VARIABLES = (
    "temperature_c",
    "salinity_ppt",
    "ph",
    "dissolved_oxygen_mg_l",
)


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build_complete_history() -> dict:
    window_ids = [f"tank01_20260720T{hour:02d}{minute:02d}00Z" for hour, minute in [(1, 0), (1, 10), (1, 20), (1, 30), (1, 40), (1, 50)]]
    window_end_times = [
        "2026-07-20T01:10:00Z",
        "2026-07-20T01:20:00Z",
        "2026-07-20T01:30:00Z",
        "2026-07-20T01:40:00Z",
        "2026-07-20T01:50:00Z",
        "2026-07-20T02:00:00Z",
    ]
    water_series = {
        "temperature_c": [25.0, 25.0, 25.1, 25.0, 25.1, 25.1],
        "salinity_ppt": [25.0, 25.1, 25.0, 25.0, 24.9, 25.0],
        "ph": [8.05, 8.04, 8.06, 8.05, 8.04, 8.05],
        "dissolved_oxygen_mg_l": [6.9, 6.8, 6.9, 6.8, 6.8, 6.8],
    }
    water_quality = {
        name: {
            "window_means": values,
            "valid_window_count": 6,
            "slope_per_hour": 0.0,
            "temporal_pattern": "stable",
            "consecutive_shift_windows": 0,
        }
        for name, values in water_series.items()
    }
    baseline_bpms = [29.8, 29.1, 30.9, 28.0, 31.7, 29.5, 30.2, 32.7]
    individuals = []
    for index, baseline in enumerate(baseline_bpms, start=1):
        individuals.append(
            {
                "oyster_id": f"O{index:02d}",
                "bpm_means": [baseline - 0.2, baseline, baseline + 0.1, baseline - 0.1, baseline + 0.2, baseline],
                "valid_window_count": 6,
                "slope_bpm_per_hour": 0.0,
                "temporal_pattern": "stable",
                "consecutive_abnormal_windows": 0,
            }
        )
    return {
        "history_start": "2026-07-20T01:00:00Z",
        "history_end": "2026-07-20T02:00:00Z",
        "expected_window_count": 6,
        "valid_window_count": 6,
        "coverage_ratio": 1.0,
        "history_ready": True,
        "window_ids": window_ids,
        "window_end_times": window_end_times,
        "water_quality": water_quality,
        "heart_rate": {
            "group_median_bpms": [30.0, 30.1, 30.0, 30.2, 30.1, 30.0],
            "group_abnormal_ratios": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            "valid_oyster_counts": [8, 8, 8, 8, 8, 8],
            "temporal_pattern": "stable",
            "consecutive_abnormal_windows": 0,
            "individuals": individuals,
        },
        "data_quality": {
            "window_valid_flags": [True, True, True, True, True, True],
            "water_quality_valid_flags": [True, True, True, True, True, True],
            "heart_rate_valid_flags": [True, True, True, True, True, True],
            "aggregated_flags": [],
        },
    }


def build_normal_v2() -> dict:
    payload = load_json(V1_NORMAL_PATH)
    payload["schema_version"] = "dimas.window.v2"
    payload["history_60m"] = build_complete_history()
    return payload


class DimasContractV2BootstrapTest(unittest.TestCase):
    def test_v2_contract_files_exist(self) -> None:
        self.assertTrue(CONTRACT_PATH.exists(), "缺少 v2 Python 输入契约")
        self.assertTrue(SCHEMA_PATH.exists(), "缺少 v2 JSON Schema")


class DimasContractV2BehaviorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.normal = build_normal_v2()
        cls.schema_validator = Draft202012Validator(
            load_json(SCHEMA_PATH),
            format_checker=FormatChecker(),
        )

    def assert_schema_valid(self, payload: dict) -> None:
        errors = sorted(self.schema_validator.iter_errors(payload), key=lambda item: list(item.path))
        self.assertEqual([], [error.message for error in errors])

    def test_v2_schema_and_python_contract_accept_complete_history(self) -> None:
        from tools.dimas_contract_v2 import evaluate_window

        self.assert_schema_valid(self.normal)
        decision = evaluate_window(self.normal)
        self.assertEqual("FAST_PATH_NORMAL", decision["analysis_route"])
        self.assertEqual([], decision["trigger_reasons"])

    def test_history_must_end_at_current_window_start(self) -> None:
        from tools.dimas_contract_v2 import evaluate_window

        payload = copy.deepcopy(self.normal)
        payload["history_60m"]["history_end"] = "2026-07-20T01:50:00Z"
        decision = evaluate_window(payload)
        self.assertEqual("INPUT_ERROR", decision["analysis_route"])
        self.assertIn("当前窗口开始时间", decision["summary"])

    def test_history_series_must_keep_six_aligned_slots(self) -> None:
        from tools.dimas_contract_v2 import evaluate_window

        payload = copy.deepcopy(self.normal)
        payload["history_60m"]["water_quality"]["ph"]["window_means"].pop()
        decision = evaluate_window(payload)
        self.assertEqual("INPUT_ERROR", decision["analysis_route"])
        self.assertIn("六个时间槽位", decision["summary"])

    def test_history_counts_and_ready_flag_must_be_consistent(self) -> None:
        from tools.dimas_contract_v2 import evaluate_window

        payload = copy.deepcopy(self.normal)
        payload["history_60m"]["valid_window_count"] = 4
        payload["history_60m"]["coverage_ratio"] = 4 / 6
        decision = evaluate_window(payload)
        self.assertEqual("INPUT_ERROR", decision["analysis_route"])
        self.assertIn("history_ready", decision["summary"])

    def test_progressive_do_history_enters_water_analysis(self) -> None:
        from tools.dimas_contract_v2 import evaluate_window

        payload = copy.deepcopy(self.normal)
        history = payload["history_60m"]["water_quality"]["dissolved_oxygen_mg_l"]
        history.update(
            {
                "window_means": [6.9, 6.6, 6.3, 6.0, 5.7, 5.4],
                "slope_per_hour": -1.5,
                "temporal_pattern": "progressive_fall",
                "consecutive_shift_windows": 4,
            }
        )
        decision = evaluate_window(payload)
        self.assertEqual("FULL_ANALYSIS_WATER", decision["analysis_route"])
        self.assertIn(
            "history_60m:dissolved_oxygen_mg_l:progressive_fall",
            decision["trigger_reasons"],
        )

    def test_persistent_group_heart_history_enters_physio_analysis(self) -> None:
        from tools.dimas_contract_v2 import evaluate_window

        payload = copy.deepcopy(self.normal)
        payload["history_60m"]["heart_rate"].update(
            {
                "group_abnormal_ratios": [0.0, 0.0, 0.25, 0.375, 0.5, 0.5],
                "temporal_pattern": "persistent_elevated",
                "consecutive_abnormal_windows": 4,
            }
        )
        decision = evaluate_window(payload)
        self.assertEqual("FULL_ANALYSIS_PHYSIO", decision["analysis_route"])
        self.assertIn(
            "history_60m:heart_rate:persistent_elevated",
            decision["trigger_reasons"],
        )

    def test_water_and_heart_history_enter_combined_analysis(self) -> None:
        from tools.dimas_contract_v2 import evaluate_window

        payload = copy.deepcopy(self.normal)
        payload["history_60m"]["water_quality"]["temperature_c"].update(
            {
                "window_means": [25.0, 25.4, 25.8, 26.2, 26.7, 27.1],
                "slope_per_hour": 2.1,
                "temporal_pattern": "progressive_rise",
                "consecutive_shift_windows": 3,
            }
        )
        payload["history_60m"]["heart_rate"].update(
            {
                "group_abnormal_ratios": [0.0, 0.0, 0.0, 0.25, 0.375, 0.375],
                "temporal_pattern": "persistent_elevated",
                "consecutive_abnormal_windows": 3,
            }
        )
        decision = evaluate_window(payload)
        self.assertEqual("FULL_ANALYSIS_COMBINED", decision["analysis_route"])

    def test_incomplete_history_does_not_create_anomaly(self) -> None:
        from tools.dimas_contract_v2 import evaluate_window

        payload = copy.deepcopy(self.normal)
        history = payload["history_60m"]
        history.update(
            {
                "valid_window_count": 4,
                "coverage_ratio": 4 / 6,
                "history_ready": False,
            }
        )
        history["window_ids"][0:2] = [None, None]
        history["window_end_times"][0:2] = [None, None]
        for statistic in history["water_quality"].values():
            statistic["window_means"][0:2] = [None, None]
            statistic["valid_window_count"] = 4
            statistic["temporal_pattern"] = "insufficient_history"
            statistic["consecutive_shift_windows"] = 0
        heart = history["heart_rate"]
        heart["group_median_bpms"][0:2] = [None, None]
        heart["group_abnormal_ratios"][0:2] = [None, None]
        heart["valid_oyster_counts"][0:2] = [None, None]
        heart["temporal_pattern"] = "insufficient_history"
        heart["consecutive_abnormal_windows"] = 0
        for individual in heart["individuals"]:
            individual["bpm_means"][0:2] = [None, None]
            individual["valid_window_count"] = 4
            individual["temporal_pattern"] = "insufficient_history"
            individual["consecutive_abnormal_windows"] = 0
        quality = history["data_quality"]
        quality["window_valid_flags"][0:2] = [None, None]
        quality["water_quality_valid_flags"][0:2] = [None, None]
        quality["heart_rate_valid_flags"][0:2] = [None, None]
        quality["aggregated_flags"] = ["history_low_coverage"]

        decision = evaluate_window(payload)
        self.assertEqual("FAST_PATH_NORMAL", decision["analysis_route"])
        self.assertEqual([], decision["trigger_reasons"])

    def test_domain_contexts_receive_only_allowed_history(self) -> None:
        from tools.dimas_contract_v2 import evaluate_window

        decision = evaluate_window(self.normal)
        water_context = decision["contexts"]["water_quality"]
        physiological_context = decision["contexts"]["physiological"]
        sensor_context = decision["contexts"]["sensor"]
        self.assertIn("history_60m", water_context)
        self.assertIn("dissolved_oxygen_mg_l", water_context)
        self.assertNotIn("group_abnormal_ratios", water_context)
        self.assertIn("history_60m", physiological_context)
        self.assertIn("group_abnormal_ratios", physiological_context)
        self.assertNotIn("dissolved_oxygen_mg_l", physiological_context)
        self.assertIn("history_60m", sensor_context)
        self.assertIn("window_valid_flags", sensor_context)
        self.assertNotIn("group_median_bpms", sensor_context)

    def test_dynamic_queries_include_temporal_patterns(self) -> None:
        from tools.dimas_contract_v2 import evaluate_window

        payload = copy.deepcopy(self.normal)
        payload["history_60m"]["water_quality"]["salinity_ppt"].update(
            {
                "temporal_pattern": "progressive_fall",
                "consecutive_shift_windows": 3,
                "slope_per_hour": -2.0,
            }
        )
        decision = evaluate_window(payload)
        self.assertIn("progressive_fall", decision["rag_queries"]["water_quality"])
        self.assertIn("短期时间模式", decision["rag_queries"]["adjudication"])


if __name__ == "__main__":
    unittest.main()
