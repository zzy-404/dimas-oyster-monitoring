from __future__ import annotations

import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]


def node_by_title(workflow: dict, title: str) -> dict:
    return next(node for node in workflow["workflow"]["graph"]["nodes"] if node["data"].get("title") == title)


def run_code(workflow: dict, title: str, **kwargs: object) -> dict:
    namespace: dict[str, object] = {}
    exec(node_by_title(workflow, title)["data"]["code"], namespace)
    return namespace["main"](**kwargs)


class B6RuntimeV11Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools.build_b6_v1_1 import build_workflow

        cls.workflow = build_workflow()
        cls.do_payload = json.loads((ROOT / "tests" / "fixtures" / "dimas_window_do_shift.json").read_text(encoding="utf-8"))
        cls.result_validator = Draft202012Validator(
            json.loads((ROOT / "schemas" / "dimas_result_v1.schema.json").read_text(encoding="utf-8")),
            format_checker=FormatChecker(),
        )

    def test_all_six_code_nodes_compile(self) -> None:
        code_nodes = [node for node in self.workflow["workflow"]["graph"]["nodes"] if node["data"].get("type") == "code"]
        self.assertEqual(6, len(code_nodes))
        for node in code_nodes:
            compile(node["data"]["code"], node["data"]["title"], "exec")

    def test_first_parser_can_finalize_without_second_pass(self) -> None:
        bundle = {
            "water_quality": {"status": "normal", "pattern": "none"},
            "physiological": {"status": "normal", "pattern": "stable"},
            "sensor": {"status": "reliable", "pattern": "none", "block_ecological_interpretation": False},
        }
        first = {
            "adjudication_status": "final",
            "status": "normal",
            "risk_type": "none",
            "evidence_strength": "high",
            "evidence": [],
            "conflicts_detected": [],
            "summary": "证据一致",
            "action": "保持监测",
            "needs_human_review": False,
            "unsupported_claims": [],
            "domain_violations": [],
            "memory_candidate": None,
        }
        result = run_code(
            self.workflow,
            "首轮仲裁解析与二审判定",
            first_text=json.dumps(first, ensure_ascii=False),
            agent_bundle_json=json.dumps(bundle, ensure_ascii=False),
            normalization_issue_count=0,
            unsupported_claim_count=0,
            domain_violation_count=0,
        )
        self.assertFalse(result["should_second_pass"])
        self.assertEqual([], json.loads(result["second_pass_reasons_json"]))

    def test_first_parser_triggers_dual_review_for_sensor_conflict(self) -> None:
        bundle = {
            "water_quality": {"status": "warning", "pattern": "do_shift"},
            "physiological": {"status": "normal", "pattern": "stable"},
            "sensor": {"status": "suspected_fault", "pattern": "drift", "block_ecological_interpretation": True, "summary": "DO通道可疑"},
        }
        first = {
            "adjudication_status": "final",
            "status": "warning",
            "risk_type": "water_quality_shift",
            "evidence_strength": "moderate",
            "evidence": [{"source": "water_quality_agent"}],
            "conflicts_detected": [],
            "summary": "DO变化",
            "action": "复核",
            "needs_human_review": False,
            "unsupported_claims": [],
            "domain_violations": [],
            "memory_candidate": None,
        }
        result = run_code(
            self.workflow,
            "首轮仲裁解析与二审判定",
            first_text=json.dumps(first, ensure_ascii=False),
            agent_bundle_json=json.dumps(bundle, ensure_ascii=False),
            normalization_issue_count=0,
            unsupported_claim_count=0,
            domain_violation_count=0,
        )
        self.assertTrue(result["should_second_pass"])
        self.assertIn("sensor_block_conflicts_with_first_adjudication", result["second_pass_reasons_json"])

    def test_review_briefs_do_not_cross_domain_boundaries(self) -> None:
        bundle = {
            "water_quality": {"status": "watch", "pattern": "do_shift", "secret_water_marker": "WATER_ONLY"},
            "physiological": {"status": "watch", "pattern": "group_elevated", "secret_physio_marker": "PHYSIO_ONLY"},
            "sensor": {"status": "reliable", "pattern": "none", "block_ecological_interpretation": False},
        }
        first = {
            "adjudication_status": "second_pass_required",
            "status": "uncertain",
            "risk_type": "combined_anomaly",
            "evidence_strength": "moderate",
            "evidence": [],
            "conflicts_detected": [{"conflict_type": "water_physio", "description": "不一致"}],
            "summary": "需要二审",
            "action": "复核",
            "needs_human_review": False,
            "unsupported_claims": [],
            "domain_violations": [],
            "memory_candidate": None,
        }
        result = run_code(
            self.workflow,
            "首轮仲裁解析与二审判定",
            first_text=json.dumps(first, ensure_ascii=False),
            agent_bundle_json=json.dumps(bundle, ensure_ascii=False),
            normalization_issue_count=0,
            unsupported_claim_count=0,
            domain_violation_count=0,
        )
        water_brief = result["water_review_brief_json"]
        physio_brief = result["physiological_review_brief_json"]
        self.assertIn("WATER_ONLY", water_brief)
        self.assertNotIn("PHYSIO_ONLY", water_brief)
        self.assertIn("PHYSIO_ONLY", physio_brief)
        self.assertNotIn("WATER_ONLY", physio_brief)

    def test_review_normalizer_preserves_two_independent_resolved_reviews(self) -> None:
        water = {"review_status": "resolved", "revised_pattern": "do_shift", "evidence_strength": "moderate", "supporting_evidence": [], "evidence_gaps": [], "summary": "水质变化可信", "unsupported_claims": [], "domain_violations": []}
        physio = {"review_status": "resolved", "revised_pattern": "stable", "evidence_strength": "high", "supporting_evidence": [], "evidence_gaps": [], "summary": "心率稳定", "unsupported_claims": [], "domain_violations": []}
        result = run_code(
            self.workflow,
            "二审输出规范化",
            water_review_text=json.dumps(water, ensure_ascii=False),
            physiological_review_text=json.dumps(physio, ensure_ascii=False),
            first_adjudication_json=json.dumps({"status": "uncertain"}),
            domain_bundle_json=json.dumps({"sensor": {"status": "reliable"}}),
        )
        self.assertEqual(0, result["review_issue_count"])
        bundle = json.loads(result["review_bundle_json"])
        self.assertEqual("do_shift", bundle["water_second_pass"]["revised_pattern"])
        self.assertEqual("stable", bundle["physiological_second_pass"]["revised_pattern"])

    def test_water_review_domain_violation_forces_review_issue(self) -> None:
        water = {"review_status": "resolved", "revised_pattern": "do_shift", "evidence_strength": "high", "supporting_evidence": ["heart_rate increased"], "evidence_gaps": [], "summary": "越界", "unsupported_claims": [], "domain_violations": []}
        physio = {"review_status": "resolved", "revised_pattern": "stable", "evidence_strength": "high", "supporting_evidence": [], "evidence_gaps": [], "summary": "稳定", "unsupported_claims": [], "domain_violations": []}
        result = run_code(
            self.workflow,
            "二审输出规范化",
            water_review_text=json.dumps(water),
            physiological_review_text=json.dumps(physio),
            first_adjudication_json="{}",
            domain_bundle_json="{}",
        )
        self.assertGreater(result["review_issue_count"], 0)

    def test_sensor_check_review_is_valid_and_forces_sensor_check_result(self) -> None:
        water = {"review_status": "sensor_check_required", "revised_pattern": "sensor_artifact_possible", "evidence_strength": "moderate", "supporting_evidence": [], "evidence_gaps": [], "summary": "DO通道需要复核", "unsupported_claims": [], "domain_violations": []}
        physio = {"review_status": "resolved", "revised_pattern": "stable", "evidence_strength": "high", "supporting_evidence": [], "evidence_gaps": [], "summary": "心率稳定", "unsupported_claims": [], "domain_violations": []}
        normalized = run_code(
            self.workflow,
            "二审输出规范化",
            water_review_text=json.dumps(water, ensure_ascii=False),
            physiological_review_text=json.dumps(physio, ensure_ascii=False),
            first_adjudication_json="{}",
            domain_bundle_json="{}",
        )
        self.assertEqual(0, normalized["review_issue_count"])

        gate = run_code(
            self.workflow,
            "DI-MAS入口门控",
            window_payload=json.dumps(self.do_payload, ensure_ascii=False),
        )
        final_source = json.dumps({"status": "warning", "risk_type": "water_quality_shift", "evidence_strength": "high", "summary": "水质警告", "action": "继续监测", "needs_human_review": False, "evidence": [], "unsupported_claims": [], "domain_violations": [], "memory_candidate": None})
        result = run_code(
            self.workflow,
            "二审终审输出",
            window_id=gate["window_id"],
            entry_route=gate["analysis_route"],
            data_source=gate["data_source"],
            force_full_analysis=False,
            event_context_used=False,
            eligible_for_detection_metric=True,
            trigger_reasons_json=gate["trigger_reasons_json"],
            agent_bundle_json=normalized["review_bundle_json"],
            final_source_json=final_source,
        )
        parsed = json.loads(result["result_json"])
        self.assertEqual("sensor_check", parsed["status"])
        self.assertEqual("sensor_anomaly", parsed["risk_type"])

    def test_first_and_second_finalizers_emit_schema_valid_results(self) -> None:
        gate = run_code(
            self.workflow,
            "DI-MAS入口门控",
            window_payload=json.dumps(self.do_payload, ensure_ascii=False),
        )
        final_source = json.dumps({
            "status": "watch",
            "risk_type": "water_quality_shift",
            "evidence_strength": "moderate",
            "summary": "DO出现变化",
            "action": "复核后续窗口",
            "needs_human_review": False,
            "evidence": [],
            "unsupported_claims": [],
            "domain_violations": [],
            "memory_candidate": None,
        }, ensure_ascii=False)
        common = {
            "window_id": gate["window_id"],
            "entry_route": gate["analysis_route"],
            "data_source": gate["data_source"],
            "force_full_analysis": gate["force_full_analysis"],
            "event_context_used": gate["event_context_used"],
            "eligible_for_detection_metric": gate["eligible_for_detection_metric"],
            "trigger_reasons_json": gate["trigger_reasons_json"],
            "final_source_json": final_source,
        }
        first = run_code(self.workflow, "首轮终审输出", agent_bundle_json="{}", **common)
        second_bundle = {"review_normalization": {"issues": [], "issue_count": 0}}
        second = run_code(self.workflow, "二审终审输出", agent_bundle_json=json.dumps(second_bundle), **common)
        for result, route, count in ((first, "FIRST_PASS_FINAL", 4), (second, "SECOND_PASS_FINAL", 7)):
            parsed = json.loads(result["result_json"])
            errors = list(self.result_validator.iter_errors(parsed))
            self.assertEqual([], [error.message for error in errors])
            self.assertEqual(route, parsed["analysis_route"])
            self.assertEqual(count, parsed["processing"]["llm_call_count"])

    def test_unresolved_second_review_is_deterministically_downgraded(self) -> None:
        gate = run_code(
            self.workflow,
            "DI-MAS入口门控",
            window_payload=json.dumps(self.do_payload, ensure_ascii=False),
        )
        final_source = json.dumps({"status": "warning", "risk_type": "water_quality_shift", "evidence_strength": "high", "summary": "警告", "action": "操作", "needs_human_review": False, "evidence": [], "unsupported_claims": [], "domain_violations": [], "memory_candidate": None})
        result = run_code(
            self.workflow,
            "二审终审输出",
            window_id=gate["window_id"],
            entry_route=gate["analysis_route"],
            data_source=gate["data_source"],
            force_full_analysis=False,
            event_context_used=False,
            eligible_for_detection_metric=True,
            trigger_reasons_json=gate["trigger_reasons_json"],
            agent_bundle_json=json.dumps({"review_normalization": {"issues": ["water_second_pass_unresolved"], "issue_count": 1}}),
            final_source_json=final_source,
        )
        parsed = json.loads(result["result_json"])
        self.assertEqual("uncertain", parsed["status"])
        self.assertTrue(parsed["needs_human_review"])


if __name__ == "__main__":
    unittest.main()
