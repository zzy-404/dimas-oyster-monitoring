from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
BUILDER_PATH = ROOT / "tools" / "build_b6_v1_6.py"


def _load_main(code: str):
    namespace: dict[str, object] = {}
    exec(code, namespace)
    return namespace["main"]


class BuildB6V16BootstrapTest(unittest.TestCase):
    def test_v16_builder_exists(self) -> None:
        self.assertTrue(BUILDER_PATH.exists(), "缺少 B6 v1.6 构建器")


class BuildB6V16BehaviorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools import build_b6_v1_5_1 as previous
        from tools import build_b6_v1_6 as builder

        cls.builder = builder
        cls.workflow = builder.build_workflow()
        cls.previous = previous.build_workflow()
        cls.nodes = cls.workflow["workflow"]["graph"]["nodes"]
        cls.edges = cls.workflow["workflow"]["graph"]["edges"]
        cls.by_title = {node["data"].get("title", ""): node for node in cls.nodes}

    def test_v16_preserves_v151_topology(self) -> None:
        previous_graph = self.previous["workflow"]["graph"]
        self.assertEqual(len(previous_graph["nodes"]), len(self.nodes))
        self.assertEqual(len(previous_graph["edges"]), len(self.edges))
        self.assertEqual(
            {node["id"] for node in previous_graph["nodes"]},
            {node["id"] for node in self.nodes},
        )

    def test_gate_embeds_v2_contract_and_routes_progressive_history(self) -> None:
        from tools.test_dimas_contract_v2 import build_normal_v2

        gate = self.by_title["DI-MAS入口门控"]["data"]
        self.assertIn('SCHEMA_VERSION = "dimas.window.v2"', gate["code"])
        self.assertIn("history_60m", gate["code"])
        payload = build_normal_v2()
        payload["history_60m"]["water_quality"]["dissolved_oxygen_mg_l"].update(
            {
                "window_means": [6.9, 6.6, 6.3, 6.0, 5.7, 5.4],
                "slope_per_hour": -1.5,
                "temporal_pattern": "progressive_fall",
                "consecutive_shift_windows": 4,
            }
        )
        result = _load_main(gate["code"])(json.dumps(payload, ensure_ascii=False))
        self.assertEqual("FULL_ANALYSIS_WATER", result["analysis_route"])
        self.assertIn("history_60m", result["water_context"])
        self.assertIn("progressive_fall", result["water_rag_query"])

    def test_start_node_declares_v2_server_payload(self) -> None:
        start = self.by_title["开始"]["data"]
        text = start["desc"] + " " + start["variables"][0]["hint"]
        self.assertIn("dimas.window.v2", text)
        self.assertIn("历史60分钟", text)

    def test_first_adjudication_query_maps_temporal_trigger_reasons(self) -> None:
        code = self.by_title["首轮仲裁查询构造器"]["data"]["code"]
        result = _load_main(code)(
            analysis_route="FULL_ANALYSIS_COMBINED",
            trigger_reasons_json=json.dumps(
                [
                    "history_60m:dissolved_oxygen_mg_l:progressive_fall",
                    "history_60m:heart_rate:persistent_elevated",
                ],
                ensure_ascii=False,
            ),
            adjudication_context="{}",
            sensor_context=json.dumps({"data_quality": {"flags": []}}),
            water_json=json.dumps({"status": "watch", "pattern": "do_shift"}),
            physiological_json=json.dumps(
                {"status": "watch", "pattern": "group_elevated"}
            ),
            sensor_json=json.dumps(
                {
                    "status": "reliable",
                    "pattern": "none",
                    "block_ecological_interpretation": False,
                }
            ),
        )
        components = json.loads(result["query_components_json"])
        self.assertIn("前一小时溶解氧渐进下降", components)
        self.assertIn("前一小时群体心率持续升高", components)

    def test_all_seven_llm_nodes_receive_temporal_evidence_rules(self) -> None:
        titles = (
            "水质背景智能体",
            "生理证据智能体",
            "传感器可信性智能体",
            "首轮跨域仲裁智能体",
            "水质二审智能体",
            "生理二审智能体",
            "最终仲裁智能体",
        )
        for title in titles:
            node = self.by_title[title]
            prompts = "\n".join(
                str(item.get("text", "")) for item in node["data"]["prompt_template"]
            )
            self.assertIn("前60分钟", prompts, title)
            self.assertIn("时间先后不等于因果", prompts, title)
            if title != "传感器可信性智能体":
                self.assertIn("current_vs_previous", prompts, title)
            self.assertEqual(0.0, node["data"]["model"]["completion_params"]["temperature"])

    def test_gate_exposes_current_window_reversals_separately_from_history(self) -> None:
        from tools.generate_b6_v1_6_continuous import build_continuous_cases

        gate = _load_main(self.by_title["DI-MAS入口门控"]["data"]["code"])
        cases = {item["case_id"]: item for item in build_continuous_cases()}

        do_case = gate(json.dumps(cases["C11_DO_RECOVERY_1"]["payload"], ensure_ascii=False))
        do_context = json.loads(do_case["adjudication_context"])
        do_transition = do_context["current_vs_previous"]["water_quality"]["dissolved_oxygen_mg_l"]
        self.assertEqual(4.8, do_transition["previous_mean"])
        self.assertEqual(5.5, do_transition["current_mean"])
        self.assertEqual("rise", do_transition["current_direction"])
        self.assertEqual("reverses_history", do_transition["relation_to_history"])

        heart_case = gate(json.dumps(cases["C19_RECOVERY_1"]["payload"], ensure_ascii=False))
        heart_context = json.loads(heart_case["adjudication_context"])
        heart_transition = heart_context["current_vs_previous"]["heart_rate"]
        self.assertEqual(0.5, heart_transition["previous_abnormal_ratio"])
        self.assertEqual(0.125, heart_transition["current_abnormal_ratio"])
        self.assertEqual("recovering", heart_transition["current_direction"])
        self.assertEqual("reverses_history", heart_transition["relation_to_history"])

    def test_domain_parsers_guarantee_one_history_observation_when_history_is_ready(self) -> None:
        from tools.test_dimas_contract_v2 import build_normal_v2

        gate = _load_main(self.by_title["DI-MAS入口门控"]["data"]["code"])
        payload = build_normal_v2()
        gated = gate(json.dumps(payload, ensure_ascii=False))
        cases = (
            (
                "解析水质背景JSON",
                "water_context",
                {
                    "agent": "water_quality",
                    "status": "normal",
                    "pattern": "none",
                    "observations": [],
                    "event_context_consistency": "not_used",
                    "evidence_strength": "high",
                    "summary": "当前水质稳定。",
                    "unsupported_claims": [],
                    "domain_violations": [],
                },
            ),
            (
                "解析生理证据JSON",
                "physiological_context",
                {
                    "agent": "physiological",
                    "status": "normal",
                    "pattern": "stable",
                    "valid_oyster_count": 8,
                    "abnormal_oyster_count": 0,
                    "observations": [],
                    "evidence_strength": "high",
                    "summary": "当前心率稳定。",
                    "unsupported_claims": [],
                    "domain_violations": [],
                },
            ),
            (
                "解析传感器可信性JSON",
                "sensor_context",
                {
                    "agent": "sensor",
                    "status": "reliable",
                    "pattern": "none",
                    "suspect_variables": [],
                    "observations": [],
                    "block_ecological_interpretation": False,
                    "evidence_strength": "high",
                    "summary": "当前数据可信。",
                    "unsupported_claims": [],
                    "domain_violations": [],
                },
            ),
        )
        for title, context_name, llm_output in cases:
            node = self.by_title[title]["data"]
            self.assertIn("domain_context", {item["variable"] for item in node["variables"]})
            result = _load_main(node["code"])(
                json.dumps(llm_output, ensure_ascii=False),
                gated[context_name],
            )
            normalized = json.loads(result["agent_json"])
            self.assertTrue(
                any(
                    "history_60m" in str(item.get("evidence_source", ""))
                    for item in normalized["observations"]
                ),
                title,
            )

    def test_domain_parser_canonicalizes_combined_history_source(self) -> None:
        from tools.test_dimas_contract_v2 import build_normal_v2

        gate = _load_main(self.by_title["DI-MAS入口门控"]["data"]["code"])
        gated = gate(json.dumps(build_normal_v2(), ensure_ascii=False))
        parser = _load_main(self.by_title["解析水质背景JSON"]["data"]["code"])
        llm_output = {
            "agent": "water_quality",
            "status": "normal",
            "pattern": "none",
            "observations": [
                {
                    "variable": "temperature_c",
                    "observation": "当前窗口与前60分钟水温均稳定。",
                    "evidence_source": "window|history_60m",
                }
            ],
            "event_context_consistency": "not_used",
            "evidence_strength": "high",
            "summary": "当前水质稳定。",
            "unsupported_claims": [],
            "domain_violations": [],
        }

        result = parser(
            json.dumps(llm_output, ensure_ascii=False),
            gated["water_context"],
        )
        normalized = json.loads(result["agent_json"])

        assert normalized["observations"][0]["evidence_source"] == "history_60m"

    def test_first_adjudication_parser_fills_action_and_translates_temporal_enum(self) -> None:
        parser = _load_main(self.by_title["解析首轮仲裁JSON"]["data"]["code"])
        llm_output = {
            "agent": "first_cross_domain_adjudicator",
            "adjudication_status": "final",
            "status": "warning",
            "risk_type": "physiological_deviation",
            "evidence_strength": "high",
            "evidence": [
                {
                    "source": "deterministic",
                    "variable": "heart_rate",
                    "observation": "persistent_elevated",
                    "supports": "physiological_deviation",
                    "reliability": "high",
                }
            ],
            "conflicts_detected": [],
            "summary": "前一小时群体心率持续升高。",
            "action": "",
            "needs_human_review": False,
            "unsupported_claims": [],
            "domain_violations": [],
            "memory_candidate": None,
        }
        result = parser(json.dumps(llm_output, ensure_ascii=False))
        normalized = json.loads(result["agent_json"])
        self.assertEqual("继续复核当前窗口。", normalized["action"])
        self.assertEqual("前一小时群体心率持续升高", normalized["evidence"][0]["observation"])

    def test_initial_domain_prompts_require_explicit_history_observation(self) -> None:
        for title in ("水质背景智能体", "生理证据智能体", "传感器可信性智能体"):
            prompts = "\n".join(
                str(item.get("text", ""))
                for item in self.by_title[title]["data"]["prompt_template"]
            )
            self.assertIn("必须至少输出一条", prompts, title)
            self.assertIn("history_60m", prompts, title)

    def test_recovering_is_a_valid_physiological_pattern_across_both_passes(self) -> None:
        initial_prompt = "\n".join(
            str(item.get("text", ""))
            for item in self.by_title["生理证据智能体"]["data"]["prompt_template"]
        )
        review_prompt = "\n".join(
            str(item.get("text", ""))
            for item in self.by_title["生理二审智能体"]["data"]["prompt_template"]
        )
        self.assertIn("mixed|recovering|insufficient_valid_individuals", initial_prompt)
        self.assertIn("mixed|recovering|sensor_artifact_possible", review_prompt)

        initial_parser = _load_main(self.by_title["解析生理证据JSON"]["data"]["code"])
        initial_output = {
            "agent": "physiological",
            "status": "watch",
            "pattern": "recovering",
            "valid_oyster_count": 8,
            "abnormal_oyster_count": 1,
            "observations": [
                {
                    "oyster_ids": ["O01"],
                    "observation": "异常个体数较上一窗口下降，群体正在恢复。",
                    "evidence_source": "history_60m",
                }
            ],
            "evidence_strength": "moderate",
            "summary": "群体心率偏离正在缓解。",
            "unsupported_claims": [],
            "domain_violations": [],
        }
        initial_result = initial_parser(
            json.dumps(initial_output, ensure_ascii=False),
            json.dumps({"history_60m": {"history_ready": False}}, ensure_ascii=False),
        )
        self.assertEqual(0, initial_result["issue_count"])
        self.assertEqual("recovering", json.loads(initial_result["agent_json"])["pattern"])

        review_parser = _load_main(self.by_title["解析生理二审JSON"]["data"]["code"])
        review_output = {
            "agent": "physiological_second_pass",
            "review_status": "resolved",
            "revised_pattern": "recovering",
            "evidence_strength": "moderate",
            "supporting_evidence": [],
            "evidence_gaps": [],
            "summary": "群体异常比例下降，恢复模式成立。",
            "unsupported_claims": [],
            "domain_violations": [],
        }
        review_result = review_parser(json.dumps(review_output, ensure_ascii=False))
        self.assertEqual(0, review_result["issue_count"])
        self.assertEqual("recovering", json.loads(review_result["agent_json"])["revised_pattern"])

        query_builder = _load_main(self.by_title["首轮仲裁查询构造器"]["data"]["code"])
        query = query_builder(
            analysis_route="FULL_ANALYSIS_PHYSIO",
            trigger_reasons_json=json.dumps(["history_60m:heart_rate:persistent_elevated"]),
            adjudication_context="{}",
            sensor_context=json.dumps({"data_quality": {"flags": []}}),
            water_json=json.dumps({"status": "normal", "pattern": "none"}),
            physiological_json=json.dumps({"status": "watch", "pattern": "recovering"}),
            sensor_json=json.dumps(
                {
                    "status": "reliable",
                    "pattern": "none",
                    "block_ecological_interpretation": False,
                }
            ),
        )
        self.assertIn("群体心率恢复", json.loads(query["query_components_json"]))

    def test_finalizers_cap_history_only_warning_at_watch(self) -> None:
        final_source = {
            "status": "warning",
            "risk_type": "water_quality_shift",
            "evidence_strength": "high",
            "summary": "前一小时溶解氧渐进下降。",
            "action": "继续监测。",
            "needs_human_review": False,
            "evidence": [
                {
                    "source": "deterministic",
                    "variable": "dissolved_oxygen_mg_l",
                    "observation": "前一小时溶解氧渐进下降",
                    "supports": "water_quality_shift",
                    "reliability": "high",
                }
            ],
            "unsupported_claims": [],
            "domain_violations": [],
            "memory_candidate": None,
        }
        bundle = {
            "water_second_pass": {"review_status": "resolved"},
            "physiological_second_pass": {"review_status": "resolved"},
            "review_normalization": {"issue_count": 0},
        }
        for title in ("首轮终审输出", "二审终审输出"):
            main = _load_main(self.by_title[title]["data"]["code"])
            output = main(
                window_id="B6TEST_HISTORY_ONLY",
                entry_route="FULL_ANALYSIS_WATER",
                data_source="replay",
                force_full_analysis=False,
                event_context_used=False,
                eligible_for_detection_metric=True,
                trigger_reasons_json=json.dumps(
                    ["history_60m:dissolved_oxygen_mg_l:progressive_fall"]
                ),
                agent_bundle_json=json.dumps(bundle),
                final_source_json=json.dumps(final_source, ensure_ascii=False),
            )
            result = json.loads(output["result_json"])
            self.assertEqual("watch", result["status"], title)
            self.assertEqual("water_quality_shift", result["risk_type"], title)

    def test_finalizers_deterministically_correct_reversal_wording(self) -> None:
        final_source = {
            "status": "warning",
            "risk_type": "water_quality_shift",
            "evidence_strength": "high",
            "summary": "溶解氧持续下降至5.5 mg/L。",
            "action": "继续监测。",
            "needs_human_review": False,
            "evidence": [],
            "unsupported_claims": [],
            "domain_violations": [],
            "memory_candidate": None,
        }
        adjudication_context = {
            "current_vs_previous": {
                "water_quality": {
                    "dissolved_oxygen_mg_l": {
                        "previous_mean": 4.8,
                        "current_mean": 5.5,
                        "current_direction": "rise",
                        "history_pattern": "progressive_fall",
                        "relation_to_history": "reverses_history",
                    }
                },
                "heart_rate": {
                    "relation_to_history": "not_applicable",
                    "current_direction": "stable",
                },
            }
        }
        for title in ("首轮终审输出", "二审终审输出"):
            data = self.by_title[title]["data"]
            self.assertIn("adjudication_context", {item["variable"] for item in data["variables"]})
            output = _load_main(data["code"])(
                window_id="B6TEST_REVERSAL",
                entry_route="FULL_ANALYSIS_WATER",
                data_source="replay",
                force_full_analysis=False,
                event_context_used=False,
                eligible_for_detection_metric=True,
                trigger_reasons_json=json.dumps(
                    ["history_60m:dissolved_oxygen_mg_l:progressive_fall"]
                ),
                agent_bundle_json="{}",
                final_source_json=json.dumps(final_source, ensure_ascii=False),
                adjudication_context=json.dumps(adjudication_context, ensure_ascii=False),
            )
            result = json.loads(output["result_json"])
            self.assertIn("由上一窗口4.8 mg/L回升至当前5.5 mg/L", result["summary"], title)
            self.assertNotIn("持续下降至5.5", result["summary"], title)
            self.assertTrue(result["agent_outputs"]["temporal_transition_guard"]["applied"], title)

    def test_written_yaml_is_v16_and_loadable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self.builder.write_workflow(Path(tmp) / "B6-v1.6.yml")
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual("DI-MAS-B6-v1.6-temporal-context", loaded["app"]["name"])
        self.assertEqual("app", loaded["kind"])
        self.assertEqual("0.5.0", loaded["version"])


if __name__ == "__main__":
    unittest.main()
