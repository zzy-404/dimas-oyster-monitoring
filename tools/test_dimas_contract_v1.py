from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "tests" / "fixtures"
WINDOW_SCHEMA_PATH = ROOT / "schemas" / "dimas_window_v1.schema.json"
RESULT_SCHEMA_PATH = ROOT / "schemas" / "dimas_result_v1.schema.json"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class DimasContractV1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools.dimas_contract_v1 import build_fixture_variants

        cls.normal = load_json(FIXTURE_DIR / "dimas_window_normal.json")
        cls.variants = build_fixture_variants(cls.normal)
        cls.window_validator = Draft202012Validator(
            load_json(WINDOW_SCHEMA_PATH),
            format_checker=FormatChecker(),
        )
        cls.result_validator = Draft202012Validator(
            load_json(RESULT_SCHEMA_PATH),
            format_checker=FormatChecker(),
        )

    def assert_schema_valid(self, validator: Draft202012Validator, value: dict) -> None:
        errors = sorted(validator.iter_errors(value), key=lambda item: list(item.path))
        self.assertEqual([], [error.message for error in errors])

    def test_normal_fixture_matches_window_schema(self) -> None:
        self.assert_schema_valid(self.window_validator, self.normal)

    def test_all_scenario_variants_match_window_schema(self) -> None:
        self.assertEqual(
            {
                "dimas_window_do_shift.json",
                "dimas_window_heart_rate_shift.json",
                "dimas_window_sensor_fault.json",
                "dimas_window_missing.json",
                "dimas_window_event_hidden.json",
                "dimas_window_event_visible.json",
            },
            set(self.variants),
        )
        for value in self.variants.values():
            self.assert_schema_valid(self.window_validator, value)

    def test_fixture_writer_creates_six_deterministic_files(self) -> None:
        from tools.dimas_contract_v1 import write_fixture_variants

        with tempfile.TemporaryDirectory() as tmp:
            generated = write_fixture_variants(self.normal, Path(tmp))
            self.assertEqual(set(self.variants), {path.name for path in generated})
            for path in generated:
                self.assertEqual(self.variants[path.name], load_json(path))

    def test_normal_window_uses_fast_path_without_llm(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        decision = evaluate_window(self.normal)
        self.assertEqual("FAST_PATH_NORMAL", decision["analysis_route"])
        self.assertEqual("normal", decision["status"])
        self.assertFalse(decision["full_analysis_required"])
        self.assertEqual([], decision["trigger_reasons"])

    def test_do_shift_enters_water_analysis(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        decision = evaluate_window(self.variants["dimas_window_do_shift.json"])
        self.assertEqual("FULL_ANALYSIS_WATER", decision["analysis_route"])
        self.assertTrue(decision["full_analysis_required"])
        self.assertIn("dissolved_oxygen_mg_l:shift", decision["trigger_reasons"])

    def test_group_heart_rate_shift_enters_physio_analysis(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        decision = evaluate_window(self.variants["dimas_window_heart_rate_shift.json"])
        self.assertEqual("FULL_ANALYSIS_PHYSIO", decision["analysis_route"])
        self.assertTrue(decision["full_analysis_required"])
        self.assertIn("heart_rate:abnormal_ratio", decision["trigger_reasons"])

    def test_sensor_fault_enters_sensor_analysis(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        decision = evaluate_window(self.variants["dimas_window_sensor_fault.json"])
        self.assertEqual("FULL_ANALYSIS_SENSOR", decision["analysis_route"])
        self.assertTrue(decision["full_analysis_required"])
        self.assertIn("data_quality:salinity_conductivity_inconsistent", decision["trigger_reasons"])

    def test_missing_channels_are_not_misclassified_as_physiological_stress(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        decision = evaluate_window(self.variants["dimas_window_missing.json"])
        self.assertEqual("FULL_ANALYSIS_SENSOR", decision["analysis_route"])
        self.assertNotIn("heart_rate:abnormal_ratio", decision["trigger_reasons"])

    def test_baseline_not_ready_without_other_evidence_stays_out_of_llm(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        payload = copy.deepcopy(self.normal)
        payload["heart_rate"]["baseline_ready"] = False
        for item in payload["heart_rate"]["individuals"]:
            item["baseline_bpm"] = None
            item["baseline_mad"] = None
            item["deviation_pct"] = None
            item["robust_z"] = None
        decision = evaluate_window(payload)
        self.assertEqual("BASELINE_BUILDING", decision["analysis_route"])
        self.assertEqual("not_assessed", decision["status"])
        self.assertFalse(decision["full_analysis_required"])

    def test_hidden_event_never_appears_in_agent_contexts_or_rag_queries(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        payload = self.variants["dimas_window_event_hidden.json"]
        decision = evaluate_window(payload)
        serialized_context = json.dumps(
            {"contexts": decision["contexts"], "rag_queries": decision["rag_queries"]},
            ensure_ascii=False,
        )
        self.assertNotIn("freshwater_addition", serialized_context)
        self.assertNotIn("隐藏事件说明_不可泄漏", serialized_context)
        self.assertFalse(decision["event_context_used"])
        self.assertTrue(decision["eligible_for_detection_metric"])

    def test_visible_event_is_explanation_only(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        payload = self.variants["dimas_window_event_visible.json"]
        decision = evaluate_window(payload)
        self.assertEqual("FULL_ANALYSIS_FORCED", decision["analysis_route"])
        self.assertIn("partial_water_change", decision["contexts"]["water_quality"])
        self.assertTrue(decision["event_context_used"])
        self.assertFalse(decision["eligible_for_detection_metric"])

    def test_live_and_replay_have_identical_routing(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        live = copy.deepcopy(self.variants["dimas_window_do_shift.json"])
        replay = copy.deepcopy(live)
        replay["data_source"] = "replay"
        self.assertEqual(
            evaluate_window(live)["analysis_route"],
            evaluate_window(replay)["analysis_route"],
        )
        self.assertEqual(
            evaluate_window(live)["trigger_reasons"],
            evaluate_window(replay)["trigger_reasons"],
        )

    def test_force_full_analysis_is_explicit_and_does_not_create_risk_label(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        payload = copy.deepcopy(self.normal)
        payload["force_full_analysis"] = True
        decision = evaluate_window(payload)
        self.assertEqual("FULL_ANALYSIS_FORCED", decision["analysis_route"])
        self.assertEqual("not_assessed", decision["status"])
        self.assertEqual(["control:force_full_analysis"], decision["trigger_reasons"])

    def test_unknown_top_level_field_is_rejected(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        payload = copy.deepcopy(self.normal)
        payload["weather"] = {"label": "rainstorm"}
        decision = evaluate_window(payload)
        self.assertEqual("INPUT_ERROR", decision["analysis_route"])
        self.assertIn("未知顶层字段", decision["summary"])

    def test_window_duration_must_match_timestamps(self) -> None:
        from tools.dimas_contract_v1 import evaluate_window

        payload = copy.deepcopy(self.normal)
        payload["window"]["window_end"] = "2026-07-20T02:09:00Z"
        decision = evaluate_window(payload)
        self.assertEqual("INPUT_ERROR", decision["analysis_route"])
        self.assertIn("600秒", decision["summary"])

    def test_quick_result_matches_result_schema(self) -> None:
        from tools.dimas_contract_v1 import build_quick_result, evaluate_window

        result = build_quick_result(self.normal, evaluate_window(self.normal))
        self.assert_schema_valid(self.result_validator, result)
        self.assertFalse(result["processing"]["llm_invoked"])
        self.assertEqual(0, result["processing"]["llm_call_count"])

    def test_dify_main_returns_six_visible_outputs(self) -> None:
        from tools.dimas_contract_v1 import main

        output = main(json.dumps(self.normal, ensure_ascii=False))
        self.assertEqual(
            {"window_id", "analysis_route", "status", "summary", "action", "result_json"},
            set(output),
        )
        self.assert_schema_valid(self.result_validator, json.loads(output["result_json"]))


if __name__ == "__main__":
    unittest.main()
