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


class B6RuntimeV12Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools.build_b6_v1_2 import build_workflow

        cls.workflow = build_workflow()
        cls.do_payload = json.loads((ROOT / "tests" / "fixtures" / "dimas_window_do_shift.json").read_text(encoding="utf-8"))
        cls.result_validator = Draft202012Validator(
            json.loads((ROOT / "schemas" / "dimas_result_v1.schema.json").read_text(encoding="utf-8")),
            format_checker=FormatChecker(),
        )

    def parser(self, title: str, payload: dict | str) -> dict:
        value = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        return run_code(self.workflow, title, llm_output=value)

    def test_all_twelve_code_nodes_compile(self) -> None:
        code_nodes = [node for node in self.workflow["workflow"]["graph"]["nodes"] if node["data"].get("type") == "code"]
        self.assertEqual(12, len(code_nodes))
        for node in code_nodes:
            compile(node["data"]["code"], node["data"]["title"], "exec")

    def test_rag_organizer_normalizes_and_isolates_five_sources(self) -> None:
        def item(source: str) -> list[dict]:
            return [{"content": f"{source}-evidence", "document_id": f"{source}-doc", "score": 0.88}]

        result = run_code(
            self.workflow,
            "RAG上下文整理器",
            water_retrieval=item("water"),
            physiological_retrieval=item("physio"),
            sensor_retrieval=item("sensor"),
            adjudication_retrieval=item("adjudication"),
            memory_retrieval=item("memory"),
        )
        self.assertIn("WATER_RAG_CONTEXT_START", result["water_rag_context"])
        self.assertIn("water-evidence", result["water_rag_context"])
        self.assertNotIn("physio-evidence", result["water_rag_context"])
        self.assertIn("physio-evidence", result["physiological_rag_context"])
        self.assertEqual(["water-doc"], json.loads(result["water_doc_ids_json"]))
        trace = json.loads(result["rag_trace_json"])
        self.assertEqual(1, trace["water"]["hit_count"])
        self.assertEqual(["memory-doc"], trace["verified_memory"]["document_ids"])

    def test_memory_query_is_pattern_specific_and_respects_event_visibility(self) -> None:
        hidden_payload = json.loads((ROOT / "tests" / "fixtures" / "dimas_window_event_hidden.json").read_text(encoding="utf-8"))
        hidden = run_code(
            self.workflow,
            "DI-MAS入口门控",
            window_payload=json.dumps(hidden_payload, ensure_ascii=False),
        )
        self.assertIn("salinity_ppt", hidden["memory_rag_query"])
        self.assertNotIn("freshwater_addition", hidden["memory_rag_query"])
        self.assertNotIn("EVT-HIDDEN-001", hidden["memory_rag_query"])

        visible_payload = json.loads((ROOT / "tests" / "fixtures" / "dimas_window_event_visible.json").read_text(encoding="utf-8"))
        visible = run_code(
            self.workflow,
            "DI-MAS入口门控",
            window_payload=json.dumps(visible_payload, ensure_ascii=False),
        )
        self.assertIn("partial_water_change", visible["memory_rag_query"])

    def test_each_initial_parser_validates_its_own_schema(self) -> None:
        water = self.parser(
            "解析水质背景JSON",
            {
                "agent": "water_quality",
                "status": "watch",
                "pattern": "do_shift",
                "observations": [],
                "event_context_consistency": "not_used",
                "evidence_strength": "moderate",
                "summary": "DO出现变化",
                "unsupported_claims": [],
                "domain_violations": [],
            },
        )
        physio = self.parser(
            "解析生理证据JSON",
            {
                "agent": "physiological",
                "status": "normal",
                "pattern": "stable",
                "valid_oyster_count": 8,
                "abnormal_oyster_count": 0,
                "observations": [],
                "evidence_strength": "high",
                "summary": "群体心率稳定",
                "unsupported_claims": [],
                "domain_violations": [],
            },
        )
        sensor = self.parser(
            "解析传感器可信性JSON",
            {
                "agent": "sensor",
                "status": "reliable",
                "pattern": "none",
                "suspect_variables": [],
                "observations": [],
                "block_ecological_interpretation": False,
                "evidence_strength": "high",
                "summary": "质量合格",
                "unsupported_claims": [],
                "domain_violations": [],
            },
        )
        self.assertTrue(water["parse_ok"])
        self.assertEqual("do_shift", water["pattern"])
        self.assertEqual(0, water["issue_count"])
        self.assertTrue(physio["parse_ok"])
        self.assertEqual("stable", physio["pattern"])
        self.assertTrue(sensor["parse_ok"])
        self.assertFalse(sensor["block_ecological_interpretation"])

    def test_parser_failure_and_domain_violation_are_local(self) -> None:
        malformed = self.parser("解析水质背景JSON", "not-json")
        self.assertFalse(malformed["parse_ok"])
        self.assertGreater(malformed["issue_count"], 0)

        water_violation = self.parser(
            "解析水质背景JSON",
            {
                "agent": "water_quality",
                "status": "watch",
                "pattern": "do_shift",
                "observations": [{"variable": "heart_rate", "observation": "30 bpm"}],
                "event_context_consistency": "not_used",
                "evidence_strength": "moderate",
                "summary": "越界使用心率",
                "unsupported_claims": [],
                "domain_violations": [],
            },
        )
        self.assertTrue(water_violation["parse_ok"])
        self.assertGreater(water_violation["domain_violations_count"], 0)
        self.assertGreater(water_violation["issue_count"], 0)

    def test_first_parser_and_trigger_finalize_clean_case(self) -> None:
        water = self._valid_water()
        physio = self._valid_physio()
        sensor = self._valid_sensor()
        first = self.parser(
            "解析首轮仲裁JSON",
            {
                "agent": "first_cross_domain_adjudicator",
                "adjudication_status": "final",
                "status": "normal",
                "risk_type": "none",
                "evidence_strength": "high",
                "evidence": [],
                "conflicts_detected": [],
                "summary": "三领域证据一致",
                "action": "保持监测",
                "needs_human_review": False,
                "unsupported_claims": [],
                "domain_violations": [],
                "memory_candidate": None,
            },
        )
        trigger = self._run_trigger(first, water, physio, sensor)
        self.assertFalse(trigger["should_second_pass"])
        self.assertEqual([], json.loads(trigger["second_pass_reasons_json"]))
        bundle = json.loads(trigger["first_agent_bundle_json"])
        self.assertEqual("normal", bundle["water_quality"]["status"])
        self.assertEqual("stable", bundle["physiological"]["pattern"])

    def test_trigger_detects_sensor_conflict_without_cross_domain_brief_leakage(self) -> None:
        water = self._valid_water(extra={"summary": "WATER_ONLY"})
        physio = self._valid_physio(extra={"summary": "PHYSIO_ONLY"})
        sensor = self._valid_sensor(
            extra={
                "status": "suspected_fault",
                "pattern": "drift",
                "block_ecological_interpretation": True,
                "summary": "质量证据要求阻断解释",
            }
        )
        first = self.parser(
            "解析首轮仲裁JSON",
            {
                "agent": "first_cross_domain_adjudicator",
                "adjudication_status": "final",
                "status": "warning",
                "risk_type": "water_quality_shift",
                "evidence_strength": "moderate",
                "evidence": [{"source": "water_quality_agent"}],
                "conflicts_detected": [],
                "summary": "水质变化",
                "action": "复核",
                "needs_human_review": False,
                "unsupported_claims": [],
                "domain_violations": [],
                "memory_candidate": None,
            },
        )
        trigger = self._run_trigger(first, water, physio, sensor)
        self.assertTrue(trigger["should_second_pass"])
        self.assertIn("sensor_block_conflicts_with_first_adjudication", trigger["second_pass_reasons_json"])
        self.assertIn("WATER_ONLY", trigger["water_review_brief_json"])
        self.assertNotIn("PHYSIO_ONLY", trigger["water_review_brief_json"])
        self.assertIn("PHYSIO_ONLY", trigger["physiological_review_brief_json"])
        self.assertNotIn("WATER_ONLY", trigger["physiological_review_brief_json"])

    def test_second_pass_briefs_do_not_expose_cross_domain_sensor_patterns(self) -> None:
        water = self._valid_water()
        physio = self._valid_physio()
        sensor = self._valid_sensor(
            extra={
                "status": "suspected_fault",
                "pattern": "heart_rate_signal_quality",
                "block_ecological_interpretation": True,
            }
        )
        first = self.parser(
            "解析首轮仲裁JSON",
            {
                "agent": "first_cross_domain_adjudicator",
                "adjudication_status": "second_pass_required",
                "status": "uncertain",
                "risk_type": "insufficient_evidence",
                "evidence_strength": "low",
                "evidence": [],
                "conflicts_detected": [],
                "summary": "需要复核",
                "action": "复核",
                "needs_human_review": True,
                "unsupported_claims": [],
                "domain_violations": [],
                "memory_candidate": None,
            },
        )
        trigger = self._run_trigger(first, water, physio, sensor)
        self.assertNotIn("heart_rate_signal_quality", trigger["water_review_brief_json"])

        sensor = self._valid_sensor(
            extra={
                "status": "suspected_fault",
                "pattern": "cross_sensor_inconsistency",
                "block_ecological_interpretation": True,
            }
        )
        trigger = self._run_trigger(first, water, physio, sensor)
        self.assertNotIn("cross_sensor_inconsistency", trigger["physiological_review_brief_json"])

    def test_first_parser_flags_inconsistent_sensor_route(self) -> None:
        parsed = self.parser(
            "解析首轮仲裁JSON",
            {
                "agent": "first_cross_domain_adjudicator",
                "adjudication_status": "sensor_check_required",
                "status": "sensor_check",
                "risk_type": "water_quality_shift",
                "evidence_strength": "moderate",
                "evidence": [],
                "conflicts_detected": [],
                "summary": "字段组合不一致",
                "action": "检查传感器",
                "needs_human_review": False,
                "unsupported_claims": [],
                "domain_violations": [],
                "memory_candidate": None,
            },
        )
        self.assertGreater(parsed["issue_count"], 0)
        self.assertIn("sensor_check_requires_sensor_anomaly", parsed["issues_json"])

    def test_final_parser_preserves_two_independent_reviews(self) -> None:
        water_review = self.parser(
            "解析水质二审JSON",
            {
                "agent": "water_second_pass",
                "review_status": "resolved",
                "revised_pattern": "do_shift",
                "evidence_strength": "moderate",
                "supporting_evidence": [],
                "evidence_gaps": [],
                "summary": "水质变化可信",
                "unsupported_claims": [],
                "domain_violations": [],
            },
        )
        physio_review = self.parser(
            "解析生理二审JSON",
            {
                "agent": "physiological_second_pass",
                "review_status": "resolved",
                "revised_pattern": "stable",
                "evidence_strength": "high",
                "supporting_evidence": [],
                "evidence_gaps": [],
                "summary": "心率稳定",
                "unsupported_claims": [],
                "domain_violations": [],
            },
        )
        final = run_code(
            self.workflow,
            "解析最终仲裁JSON",
            llm_output=json.dumps(
                {
                    "agent": "final_cross_domain_adjudicator",
                    "status": "watch",
                    "risk_type": "water_quality_shift",
                    "evidence_strength": "moderate",
                    "evidence": [],
                    "conflicts_resolved": ["water_physio"],
                    "conflicts_remaining": [],
                    "summary": "二审完成",
                    "action": "继续观察",
                    "needs_human_review": False,
                    "unsupported_claims": [],
                    "domain_violations": [],
                    "memory_candidate": None,
                },
                ensure_ascii=False,
            ),
            first_agent_bundle_json=json.dumps({"first_adjudication": {"status": "uncertain"}}),
            water_review_json=water_review["agent_json"],
            water_validation_json=water_review["validation_json"],
            physiological_review_json=physio_review["agent_json"],
            physiological_validation_json=physio_review["validation_json"],
        )
        self.assertTrue(final["parse_ok"])
        self.assertEqual(0, final["review_issue_count"])
        bundle = json.loads(final["agent_bundle_json"])
        self.assertEqual("do_shift", bundle["water_second_pass"]["revised_pattern"])
        self.assertEqual("stable", bundle["physiological_second_pass"]["revised_pattern"])

    def test_remaining_final_conflict_forces_uncertain_result(self) -> None:
        water_review = self.parser(
            "解析水质二审JSON",
            {
                "agent": "water_second_pass",
                "review_status": "resolved",
                "revised_pattern": "do_shift",
                "evidence_strength": "moderate",
                "supporting_evidence": [],
                "evidence_gaps": [],
                "summary": "水质复核完成",
                "unsupported_claims": [],
                "domain_violations": [],
            },
        )
        physio_review = self.parser(
            "解析生理二审JSON",
            {
                "agent": "physiological_second_pass",
                "review_status": "resolved",
                "revised_pattern": "stable",
                "evidence_strength": "high",
                "supporting_evidence": [],
                "evidence_gaps": [],
                "summary": "生理复核完成",
                "unsupported_claims": [],
                "domain_violations": [],
            },
        )
        final = run_code(
            self.workflow,
            "解析最终仲裁JSON",
            llm_output=json.dumps(
                {
                    "agent": "final_cross_domain_adjudicator",
                    "status": "warning",
                    "risk_type": "water_quality_shift",
                    "evidence_strength": "high",
                    "evidence": [{"source": "water_quality_agent"}],
                    "conflicts_resolved": [],
                    "conflicts_remaining": ["sensor_plausibility"],
                    "summary": "仍有冲突",
                    "action": "继续观察",
                    "needs_human_review": False,
                    "unsupported_claims": [],
                    "domain_violations": [],
                    "memory_candidate": None,
                },
                ensure_ascii=False,
            ),
            first_agent_bundle_json="{}",
            water_review_json=water_review["agent_json"],
            water_validation_json=water_review["validation_json"],
            physiological_review_json=physio_review["agent_json"],
            physiological_validation_json=physio_review["validation_json"],
        )
        normalized = json.loads(final["agent_json"])
        self.assertEqual("uncertain", normalized["status"])
        self.assertEqual("insufficient_evidence", normalized["risk_type"])
        self.assertTrue(normalized["needs_human_review"])

    def test_first_and_second_finalizers_emit_schema_valid_results(self) -> None:
        gate = run_code(
            self.workflow,
            "DI-MAS入口门控",
            window_payload=json.dumps(self.do_payload, ensure_ascii=False),
        )
        source = {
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
        }
        common = {
            "window_id": gate["window_id"],
            "entry_route": gate["analysis_route"],
            "data_source": gate["data_source"],
            "force_full_analysis": gate["force_full_analysis"],
            "event_context_used": gate["event_context_used"],
            "eligible_for_detection_metric": gate["eligible_for_detection_metric"],
            "trigger_reasons_json": gate["trigger_reasons_json"],
        }
        first = run_code(
            self.workflow,
            "首轮终审输出",
            agent_bundle_json="{}",
            final_source_json=json.dumps(source, ensure_ascii=False),
            **common,
        )
        second = run_code(
            self.workflow,
            "二审终审输出",
            agent_bundle_json=json.dumps({"review_normalization": {"issues": [], "issue_count": 0}}),
            final_source_json=json.dumps(source, ensure_ascii=False),
            **common,
        )
        for result, route, count in ((first, "FIRST_PASS_FINAL", 4), (second, "SECOND_PASS_FINAL", 7)):
            parsed = json.loads(result["result_json"])
            errors = list(self.result_validator.iter_errors(parsed))
            self.assertEqual([], [error.message for error in errors])
            self.assertEqual(route, parsed["analysis_route"])
            self.assertEqual(count, parsed["processing"]["llm_call_count"])

    def _valid_water(self, extra: dict | None = None) -> dict:
        payload = {
            "agent": "water_quality",
            "status": "normal",
            "pattern": "none",
            "observations": [],
            "event_context_consistency": "not_used",
            "evidence_strength": "high",
            "summary": "水质稳定",
            "unsupported_claims": [],
            "domain_violations": [],
        }
        payload.update(extra or {})
        return self.parser("解析水质背景JSON", payload)

    def _valid_physio(self, extra: dict | None = None) -> dict:
        payload = {
            "agent": "physiological",
            "status": "normal",
            "pattern": "stable",
            "valid_oyster_count": 8,
            "abnormal_oyster_count": 0,
            "observations": [],
            "evidence_strength": "high",
            "summary": "群体心率稳定",
            "unsupported_claims": [],
            "domain_violations": [],
        }
        payload.update(extra or {})
        return self.parser("解析生理证据JSON", payload)

    def _valid_sensor(self, extra: dict | None = None) -> dict:
        payload = {
            "agent": "sensor",
            "status": "reliable",
            "pattern": "none",
            "suspect_variables": [],
            "observations": [],
            "block_ecological_interpretation": False,
            "evidence_strength": "high",
            "summary": "质量合格",
            "unsupported_claims": [],
            "domain_violations": [],
        }
        payload.update(extra or {})
        return self.parser("解析传感器可信性JSON", payload)

    def _run_trigger(self, first: dict, water: dict, physio: dict, sensor: dict) -> dict:
        return run_code(
            self.workflow,
            "二审触发判定",
            first_json=first["agent_json"],
            first_validation_json=first["validation_json"],
            water_json=water["agent_json"],
            water_validation_json=water["validation_json"],
            physiological_json=physio["agent_json"],
            physiological_validation_json=physio["validation_json"],
            sensor_json=sensor["agent_json"],
            sensor_validation_json=sensor["validation_json"],
            rag_trace_json="{}",
        )


if __name__ == "__main__":
    unittest.main()
