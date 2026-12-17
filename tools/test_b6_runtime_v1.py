from __future__ import annotations

import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
import yaml


ROOT = Path(__file__).resolve().parents[1]
WINDOW_FIXTURE = ROOT / "tests" / "fixtures" / "dimas_window_do_shift.json"
RESULT_SCHEMA = ROOT / "schemas" / "dimas_result_v1.schema.json"


def node_by_title(workflow: dict, title: str) -> dict:
    return next(
        node for node in workflow["workflow"]["graph"]["nodes"] if node["data"].get("title") == title
    )


def run_code(workflow: dict, title: str, **kwargs: object) -> dict:
    node = node_by_title(workflow, title)
    namespace: dict[str, object] = {}
    exec(node["data"]["code"], namespace)
    return namespace["main"](**kwargs)


class B6RuntimeV1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools.build_b6_v1 import build_workflow

        cls.workflow = build_workflow()
        cls.payload = json.loads(WINDOW_FIXTURE.read_text(encoding="utf-8"))
        cls.result_validator = Draft202012Validator(
            json.loads(RESULT_SCHEMA.read_text(encoding="utf-8")),
            format_checker=FormatChecker(),
        )

    def test_gate_code_runs_do_shift_fixture(self) -> None:
        result = run_code(
            self.workflow,
            "DI-MAS入口门控",
            window_payload=json.dumps(self.payload, ensure_ascii=False),
        )
        self.assertEqual("FULL_ANALYSIS_WATER", result["analysis_route"])
        self.assertTrue(result["full_analysis_required"])
        self.assertIn("dissolved_oxygen_mg_l:shift", result["trigger_reasons_json"])

    def test_gate_code_runs_normal_fixture_without_llm(self) -> None:
        normal = json.loads(
            (ROOT / "tests" / "fixtures" / "dimas_window_normal.json").read_text(encoding="utf-8")
        )
        result = run_code(
            self.workflow,
            "DI-MAS入口门控",
            window_payload=json.dumps(normal, ensure_ascii=False),
        )
        self.assertEqual("FAST_PATH_NORMAL", result["analysis_route"])
        quick = json.loads(result["result_json"])
        self.assertFalse(quick["processing"]["llm_invoked"])

    def test_domain_normalizer_handles_valid_agent_json(self) -> None:
        result = run_code(
            self.workflow,
            "领域输出规范化",
            water_text=json.dumps({"agent": "water_quality", "status": "watch", "pattern": "do_shift", "observations": [], "evidence_strength": "moderate", "summary": "DO发生变化", "unsupported_claims": [], "domain_violations": []}, ensure_ascii=False),
            physiological_text=json.dumps({"agent": "physiological", "status": "normal", "pattern": "stable", "valid_oyster_count": 8, "abnormal_oyster_count": 0, "observations": [], "evidence_strength": "high", "summary": "心率稳定", "unsupported_claims": [], "domain_violations": []}, ensure_ascii=False),
            sensor_text=json.dumps({"agent": "sensor", "status": "reliable", "pattern": "none", "suspect_variables": [], "observations": [], "block_ecological_interpretation": False, "evidence_strength": "high", "summary": "数据可信", "unsupported_claims": [], "domain_violations": []}, ensure_ascii=False),
        )
        self.assertEqual(0, result["normalization_issue_count"])
        bundle = json.loads(result["agent_bundle_json"])
        self.assertEqual("do_shift", bundle["water_quality"]["pattern"])

    def test_adjudication_parser_triggers_review_for_sensor_conflict(self) -> None:
        agent_bundle = {
            "sensor": {"block_ecological_interpretation": True},
            "normalization": {"issues": [], "unsupported_claim_count": 0, "domain_violation_count": 0},
        }
        result = run_code(
            self.workflow,
            "仲裁结果规范化与冲突判定",
            adjudication_text=json.dumps({"status": "warning", "risk_type": "water_quality_shift", "evidence_strength": "high", "summary": "水质有变化", "action": "继续监测", "needs_human_review": False, "evidence": [{"source": "adjudicator", "variable": "DO", "observation": "下降", "supports": "water_quality_shift", "reliability": "high"}], "unsupported_claims": [], "domain_violations": [], "memory_candidate": None}, ensure_ascii=False),
            agent_bundle_json=json.dumps(agent_bundle, ensure_ascii=False),
            normalization_issue_count=0,
            unsupported_claim_count=0,
            domain_violation_count=0,
        )
        self.assertTrue(result["should_conflict_review"])
        self.assertIn("sensor_block_conflicts_with_adjudication", result["review_reasons_json"])

    def test_finalizer_emits_schema_valid_six_field_result(self) -> None:
        gate = run_code(
            self.workflow,
            "DI-MAS入口门控",
            window_payload=json.dumps(self.payload, ensure_ascii=False),
        )
        adjudication = json.dumps({
            "status": "watch",
            "risk_type": "water_quality_shift",
            "evidence_strength": "moderate",
            "summary": "DO窗口内出现持续下降，当前仅作为水质变化观察。",
            "action": "复核DO探头和后续窗口，维持常规养殖条件。",
            "needs_human_review": False,
            "evidence": [{"source": "adjudicator", "variable": "dissolved_oxygen_mg_l", "observation": "窗口均值下降", "supports": "water_quality_shift", "reliability": "moderate"}],
            "unsupported_claims": [],
            "domain_violations": [],
            "memory_candidate": {"eligible": True, "case_type": "water_quality_shift", "pattern": "持续DO变化"},
        }, ensure_ascii=False)
        result = run_code(
            self.workflow,
            "完整路径终审输出",
            window_id=gate["window_id"],
            entry_route=gate["analysis_route"],
            data_source=gate["data_source"],
            force_full_analysis=gate["force_full_analysis"],
            event_context_used=gate["event_context_used"],
            eligible_for_detection_metric=gate["eligible_for_detection_metric"],
            trigger_reasons_json=gate["trigger_reasons_json"],
            agent_bundle_json=json.dumps({"water_quality": {}, "physiological": {}, "sensor": {}}, ensure_ascii=False),
            final_source_json=adjudication,
        )
        self.assertEqual({"window_id", "analysis_route", "status", "summary", "action", "result_json"}, set(result))
        parsed = json.loads(result["result_json"])
        errors = list(self.result_validator.iter_errors(parsed))
        self.assertEqual([], [error.message for error in errors])
        self.assertEqual("ADJUDICATED", parsed["analysis_route"])
        self.assertIsNotNone(parsed["memory_candidate"])


if __name__ == "__main__":
    unittest.main()
