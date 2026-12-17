from __future__ import annotations

import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import yaml


def _load_main(code: str):
    namespace: dict[str, object] = {}
    exec(code, namespace)
    return namespace["main"]


class BuildB6V15Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools import build_b6_v1_5 as builder

        cls.builder = builder
        cls.workflow = builder.build_workflow()
        cls.nodes = cls.workflow["workflow"]["graph"]["nodes"]
        cls.edges = cls.workflow["workflow"]["graph"]["edges"]
        cls.by_id = {node["id"]: node for node in cls.nodes}
        cls.by_title = {node["data"].get("title", ""): node for node in cls.nodes}
        cls.title_by_id = {
            node["id"]: node["data"].get("title", node["id"])
            for node in cls.nodes
        }

    def named_edges(self) -> set[tuple[str, str, str]]:
        return {
            (
                self.title_by_id[edge["source"]],
                edge["sourceHandle"],
                self.title_by_id[edge["target"]],
            )
            for edge in self.edges
        }

    @staticmethod
    def first_query(**overrides):
        from tools import build_b6_v1_5 as builder

        values = {
            "analysis_route": "FULL_ANALYSIS_WATER",
            "trigger_reasons_json": json.dumps(["temperature_c:shift"], ensure_ascii=False),
            "adjudication_context": json.dumps(
                {"event_context_used": False, "eligible_for_detection_metric": True},
                ensure_ascii=False,
            ),
            "sensor_context": json.dumps(
                {"data_quality": {"flags": []}}, ensure_ascii=False
            ),
            "water_json": json.dumps(
                {"status": "watch", "pattern": "temperature_shift"},
                ensure_ascii=False,
            ),
            "physiological_json": json.dumps(
                {"status": "normal", "pattern": "stable"}, ensure_ascii=False
            ),
            "sensor_json": json.dumps(
                {
                    "status": "reliable",
                    "pattern": "none",
                    "block_ecological_interpretation": False,
                },
                ensure_ascii=False,
            ),
        }
        values.update(overrides)
        return _load_main(builder.FIRST_ADJUDICATION_QUERY_CODE)(**values)

    @staticmethod
    def second_query(conflict_type: str, reasons: list[str] | None = None, block: bool = False):
        from tools import build_b6_v1_5 as builder

        return _load_main(builder.SECOND_ADJUDICATION_QUERY_CODE)(
            first_json=json.dumps(
                {
                    "conflicts_detected": [
                        {
                            "conflict_type": conflict_type,
                            "description": "仅用于测试，不应直接拼入查询。",
                            "severity": "moderate",
                        }
                    ]
                },
                ensure_ascii=False,
            ),
            second_pass_reasons_json=json.dumps(reasons or [], ensure_ascii=False),
            sensor_json=json.dumps(
                {"block_ecological_interpretation": block}, ensure_ascii=False
            ),
        )

    def assert_query_contract(self, result: dict) -> list[str]:
        components = json.loads(result["query_components_json"])
        self.assertIsInstance(components, list)
        self.assertEqual(len(components), len(set(components)))
        self.assertEqual("；".join(components), result["query"])
        self.assertEqual(len(result["query"]), result["query_length"])
        self.assertLessEqual(result["query_length"], 200)
        return components

    def test_written_yaml_uses_v15_app_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self.builder.write_workflow(Path(tmp) / "B6-v1.5.yml")
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual("app", loaded["kind"])
        self.assertEqual("0.5.0", loaded["version"])
        self.assertEqual(
            "DI-MAS-B6-v1.5-dynamic-adjudication-rag",
            loaded["app"]["name"],
        )

    def test_first_query_covers_single_water_and_single_physio_routes(self) -> None:
        water = self.first_query()
        components = self.assert_query_contract(water)
        self.assertIn("水质异常证据分级", components)
        self.assertIn("水温变化", components)

        physio = self.first_query(
            analysis_route="FULL_ANALYSIS_PHYSIO",
            trigger_reasons_json=json.dumps(["heart_rate:abnormal_ratio"]),
            water_json=json.dumps({"status": "normal", "pattern": "none"}),
            physiological_json=json.dumps(
                {"status": "warning", "pattern": "group_depressed"}
            ),
        )
        components = self.assert_query_contract(physio)
        self.assertIn("生理偏离证据分级", components)
        self.assertIn("心率群体异常", components)

    def test_first_query_covers_combined_and_sensor_blocking_routes(self) -> None:
        result = self.first_query(
            analysis_route="FULL_ANALYSIS_COMBINED",
            trigger_reasons_json=json.dumps(
                ["salinity_ppt:shift", "heart_rate:abnormal_ratio"]
            ),
            water_json=json.dumps({"status": "watch", "pattern": "salinity_shift"}),
            physiological_json=json.dumps(
                {"status": "watch", "pattern": "group_elevated"}
            ),
            sensor_json=json.dumps(
                {
                    "status": "fault",
                    "pattern": "cross_sensor_inconsistency",
                    "block_ecological_interpretation": True,
                }
            ),
        )
        components = self.assert_query_contract(result)
        self.assertIn("水质与心率跨域一致性", components)
        self.assertIn("传感器质量门控", components)
        self.assertIn("生态解释阻断", components)
        self.assertIn("人工复核升级", components)

    def test_first_query_uses_only_visible_registered_events(self) -> None:
        hidden = self.first_query(
            adjudication_context=json.dumps(
                {
                    "event_context_used": False,
                    "registered_event_context": {
                        "event_type": "freshwater_addition"
                    },
                }
            )
        )
        self.assertNotIn("模拟暴雨", hidden["query"])
        self.assertNotIn("freshwater_addition", hidden["query"])

        visible = self.first_query(
            analysis_route="FULL_ANALYSIS_EVENT",
            trigger_reasons_json=json.dumps(["context:visible_event"]),
            adjudication_context=json.dumps(
                {
                    "event_context_used": True,
                    "registered_event_context": {
                        "event_type": "freshwater_addition"
                    },
                }
            ),
        )
        self.assertIn("可见事件与观测一致性", visible["query"])
        self.assertIn("模拟暴雨或淡水加入事件", visible["query"])

    def test_second_query_maps_all_five_conflict_types(self) -> None:
        expected = {
            "sensor_plausibility": "传感器可信性冲突",
            "water_physio": "水质与心率跨域冲突",
            "event_water": "可见事件与水质观测不一致",
            "knowledge_conflict": "专家知识与当前观测冲突",
            "memory_conflict": "已审核病例与当前证据冲突",
        }
        for conflict_type, phrase in expected.items():
            result = self.second_query(conflict_type)
            components = self.assert_query_contract(result)
            self.assertIn(phrase, components, conflict_type)
            self.assertNotIn("仅用于测试", result["query"])

    def test_second_query_maps_validation_and_domain_failures(self) -> None:
        result = self.second_query(
            "sensor_plausibility",
            reasons=[
                "first_adjudication_parse_failed",
                "water_quality_unsupported_claim",
                "physiological_domain_violation",
                "first_adjudicator_requests_review",
            ],
            block=True,
        )
        components = self.assert_query_contract(result)
        for phrase in (
            "JSON解析失败与保守裁决",
            "无依据结论",
            "领域越界与领域隔离",
            "人工复核升级",
            "生态解释阻断",
        ):
            self.assertIn(phrase, components)

    def test_all_six_retrieval_nodes_use_weighted_score(self) -> None:
        retrievals = [
            node for node in self.nodes
            if node["data"].get("type") == "knowledge-retrieval"
        ]
        self.assertEqual(6, len(retrievals))
        expected_top_k = {
            "水质知识检索": 5,
            "生理知识检索": 4,
            "传感器知识检索": 4,
            "已审核病例检索": 3,
            "首轮仲裁规则检索": 6,
            "二审专项仲裁规则检索": 6,
        }
        for node in retrievals:
            data = node["data"]
            config = data["multiple_retrieval_config"]
            self.assertEqual("weighted_score", config["reranking_mode"])
            self.assertTrue(config["reranking_enable"])
            self.assertNotIn("reranking_model", config)
            self.assertEqual(0.35, config["score_threshold"])
            self.assertEqual(expected_top_k[data["title"]], config["top_k"])
            vector = config["weights"]["vector_setting"]
            keyword = config["weights"]["keyword_setting"]
            self.assertEqual(0.7, vector["vector_weight"])
            self.assertEqual("langgenius/tongyi/tongyi", vector["embedding_provider_name"])
            self.assertEqual("text-embedding-v4", vector["embedding_model_name"])
            self.assertEqual(0.3, keyword["keyword_weight"])

    def test_domain_retrieval_precedes_agents_and_first_adjudication_is_dynamic(self) -> None:
        edges = self.named_edges()
        for title in (
            "水质知识检索",
            "生理知识检索",
            "传感器知识检索",
            "已审核病例检索",
        ):
            self.assertIn(("是否进入完整分析", "true", title), edges)
            self.assertIn((title, "source", "领域与病例RAG整理器"), edges)
        for title in (
            "水质背景智能体",
            "生理证据智能体",
            "传感器可信性智能体",
        ):
            self.assertIn(("领域与病例RAG整理器", "source", title), edges)
        for title in (
            "解析水质背景JSON",
            "解析生理证据JSON",
            "解析传感器可信性JSON",
        ):
            self.assertIn((title, "source", "首轮仲裁查询构造器"), edges)
        self.assertIn(("首轮仲裁查询构造器", "source", "首轮仲裁规则检索"), edges)
        self.assertIn(("首轮仲裁规则检索", "source", "首轮仲裁规则整理器"), edges)
        self.assertIn(("首轮仲裁规则整理器", "source", "首轮跨域仲裁智能体"), edges)

        retrieval = self.by_title["首轮仲裁规则检索"]["data"]
        self.assertEqual(
            [self.builder.IDS["first_adjudication_query_builder"], "query"],
            retrieval["query_variable_selector"],
        )

    def test_second_pass_adds_specialized_rules_without_crossing_domain_boundaries(self) -> None:
        edges = self.named_edges()
        required = {
            ("是否进入双领域二审", "true", "水质二审智能体"),
            ("是否进入双领域二审", "true", "生理二审智能体"),
            ("是否进入双领域二审", "true", "二审仲裁查询构造器"),
            ("二审仲裁查询构造器", "source", "二审专项仲裁规则检索"),
            ("二审专项仲裁规则检索", "source", "二审仲裁规则整理器"),
            ("二审仲裁规则整理器", "source", "最终仲裁智能体"),
            ("解析水质二审JSON", "source", "最终仲裁智能体"),
            ("解析生理二审JSON", "source", "最终仲裁智能体"),
        }
        self.assertTrue(required.issubset(edges), required - edges)

        specialized_id = self.builder.IDS["second_adjudication_rag_organizer"]
        for title in ("水质二审智能体", "生理二审智能体"):
            prompt = "\n".join(
                item.get("text", "")
                for item in self.by_title[title]["data"]["prompt_template"]
            )
            self.assertNotIn(specialized_id, prompt)

    def test_rag_trace_is_merged_into_first_and_second_agent_bundles(self) -> None:
        second_trigger = self.by_title["二审触发判定"]["data"]
        variables = {
            item["variable"]: item["value_selector"]
            for item in second_trigger["variables"]
        }
        self.assertEqual(
            [self.builder.IDS["rag_organizer"], "rag_trace_json"],
            variables["domain_rag_trace_json"],
        )
        self.assertEqual(
            [self.builder.IDS["first_adjudication_rag_organizer"], "rag_trace_json"],
            variables["first_adjudication_rag_trace_json"],
        )
        self.assertIn('"first_adjudication"', second_trigger["code"])

        final_parser = self.by_title["解析最终仲裁JSON"]["data"]
        final_variables = {
            item["variable"]: item["value_selector"]
            for item in final_parser["variables"]
        }
        self.assertEqual(
            [self.builder.IDS["second_adjudication_rag_organizer"], "rag_trace_json"],
            final_variables["second_adjudication_rag_trace_json"],
        )
        self.assertIn('"second_adjudication"', final_parser["code"])

    def test_all_llm_parsers_accept_markdown_fenced_json(self) -> None:
        parser_keys = (
            "water_parser",
            "physio_parser",
            "sensor_parser",
            "first_parser",
            "water_review_parser",
            "physio_review_parser",
            "final_parser",
        )
        fenced_json = "```json\n{}\n```"

        for key in parser_keys:
            main = _load_main(self.by_id[self.builder.IDS[key]]["data"]["code"])
            if key == "final_parser":
                result = main(
                    llm_output=fenced_json,
                    first_agent_bundle_json="{}",
                    water_review_json="{}",
                    water_validation_json="{}",
                    physiological_review_json="{}",
                    physiological_validation_json="{}",
                    second_adjudication_rag_trace_json="{}",
                )
            else:
                result = main(fenced_json)
            self.assertTrue(result["parse_ok"], key)

    def test_water_parsers_allow_water_quality_robust_z_evidence(self) -> None:
        cases = {
            "water_parser": {
                "agent": "water_quality",
                "status": "warning",
                "pattern": "do_shift",
                "observations": [
                    {
                        "variable": "dissolved_oxygen_mg_l",
                        "observation": "baseline_robust_z=-3.4",
                    }
                ],
                "event_context_consistency": "not_used",
                "evidence_strength": "high",
                "summary": "dissolved oxygen shifted",
                "unsupported_claims": [],
                "domain_violations": [],
            },
            "water_review_parser": {
                "agent": "water_second_pass",
                "review_status": "resolved",
                "revised_pattern": "do_shift",
                "evidence_strength": "high",
                "supporting_evidence": ["baseline_robust_z=-3.4"],
                "evidence_gaps": [],
                "summary": "dissolved oxygen shift confirmed",
                "unsupported_claims": [],
                "domain_violations": [],
            },
        }

        for key, payload in cases.items():
            main = _load_main(self.by_id[self.builder.IDS[key]]["data"]["code"])
            result = main(json.dumps(payload))
            self.assertEqual(0, result["domain_violations_count"], key)
            self.assertNotIn("domain_violation_present", json.loads(result["issues_json"]))

    def test_finalizers_enforce_sensor_safety_floor_for_gross_range(self) -> None:
        bundle = {
            "sensor": {
                "status": "reliable",
                "block_ecological_interpretation": False,
            },
            "water_second_pass": {"review_status": "resolved"},
            "physiological_second_pass": {"review_status": "resolved"},
            "review_normalization": {"issue_count": 0},
        }

        for title in ("首轮终审输出", "二审终审输出"):
            main = _load_main(self.by_title[title]["data"]["code"])
            for model_status, model_risk in (
                ("normal", "none"),
                ("uncertain", "insufficient_evidence"),
            ):
                final_source = {
                    "status": model_status,
                    "risk_type": model_risk,
                    "evidence_strength": "low",
                    "summary": "模型未能确认数据质量问题。",
                    "action": "无需操作。",
                    "needs_human_review": False,
                    "evidence": [],
                    "unsupported_claims": [],
                    "domain_violations": [],
                    "memory_candidate": None,
                }
                output = main(
                    window_id="B6TEST_GROSS_RANGE",
                    entry_route="FULL_ANALYSIS_SENSOR",
                    data_source="replay",
                    force_full_analysis=False,
                    event_context_used=False,
                    eligible_for_detection_metric=True,
                    trigger_reasons_json=json.dumps(["ph:gross_range"]),
                    agent_bundle_json=json.dumps(bundle),
                    final_source_json=json.dumps(final_source),
                )
                result = json.loads(output["result_json"])
                case = f"{title}/{model_status}"
                self.assertEqual("sensor_check", result["status"], case)
                self.assertEqual("sensor_anomaly", result["risk_type"], case)
                self.assertEqual("high", result["evidence_strength"], case)
                self.assertTrue(result["needs_human_review"], case)
                self.assertTrue(result["action"].strip(), case)

    def test_finalizers_replace_blank_summary_and_action(self) -> None:
        final_source = {
            "status": "normal",
            "risk_type": "none",
            "evidence_strength": "high",
            "summary": "",
            "action": "",
            "needs_human_review": False,
            "evidence": [],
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
                window_id="B6TEST_BLANK_TEXT",
                entry_route="FULL_ANALYSIS_FORCED",
                data_source="replay",
                force_full_analysis=True,
                event_context_used=False,
                eligible_for_detection_metric=True,
                trigger_reasons_json=json.dumps(["control:force_full_analysis"]),
                agent_bundle_json=json.dumps(bundle),
                final_source_json=json.dumps(final_source),
            )
            result = json.loads(output["result_json"])
            self.assertTrue(result["summary"].strip(), title)
            self.assertTrue(result["action"].strip(), title)

    def test_finalizers_preserve_clean_standalone_physio_deviation(self) -> None:
        final_source = {
            "status": "uncertain",
            "risk_type": "insufficient_evidence",
            "evidence_strength": "low",
            "summary": "当前水质未解释心率变化。",
            "action": "人工复核。",
            "needs_human_review": True,
            "evidence": [],
            "unsupported_claims": [],
            "domain_violations": [],
            "memory_candidate": None,
        }
        clean_validation = {
            "parse_ok": True,
            "issue_count": 0,
            "unsupported_claims_count": 0,
            "domain_violations_count": 0,
        }
        bundle = {
            "water_quality": {"status": "normal", "pattern": "none"},
            "physiological": {
                "status": "warning",
                "pattern": "group_elevated",
                "evidence_strength": "high",
                "summary": "四只牡蛎相对各自基线出现同步心率升高。",
            },
            "sensor": {
                "status": "reliable",
                "pattern": "none",
                "block_ecological_interpretation": False,
            },
            "validation": {
                "physiological": clean_validation,
                "sensor": clean_validation,
            },
            "water_second_pass": {"review_status": "resolved"},
            "physiological_second_pass": {"review_status": "resolved"},
            "review_normalization": {"issue_count": 0},
        }

        for title in ("首轮终审输出", "二审终审输出"):
            main = _load_main(self.by_title[title]["data"]["code"])
            output = main(
                window_id="B6TEST_PHYSIO_ONLY",
                entry_route="FULL_ANALYSIS_PHYSIO",
                data_source="replay",
                force_full_analysis=False,
                event_context_used=False,
                eligible_for_detection_metric=True,
                trigger_reasons_json=json.dumps(["heart_rate:abnormal_ratio"]),
                agent_bundle_json=json.dumps(bundle),
                final_source_json=json.dumps(final_source),
            )
            result = json.loads(output["result_json"])
            self.assertEqual("warning", result["status"], title)
            self.assertEqual("physiological_deviation", result["risk_type"], title)
            self.assertFalse(result["needs_human_review"], title)
            self.assertIn("心率", result["summary"], title)
            self.assertTrue(result["action"].strip(), title)

    def test_second_trigger_ignores_clean_single_domain_nonresponse(self) -> None:
        main = _load_main(self.by_title["二审触发判定"]["data"]["code"])
        validation = json.dumps(
            {
                "parse_ok": True,
                "issue_count": 0,
                "unsupported_claims_count": 0,
                "domain_violations_count": 0,
            }
        )
        output = main(
            first_json=json.dumps(
                {
                    "adjudication_status": "final",
                    "status": "warning",
                    "risk_type": "water_quality_shift",
                    "evidence": [{"source": "water_quality_agent"}],
                    "conflicts_detected": [
                        {
                            "conflict_type": "water_physio",
                            "description": "水质变化而心率稳定",
                            "severity": "moderate",
                        }
                    ],
                    "needs_human_review": False,
                }
            ),
            first_validation_json=validation,
            water_json=json.dumps({"status": "warning", "pattern": "do_shift"}),
            water_validation_json=validation,
            physiological_json=json.dumps({"status": "normal", "pattern": "stable"}),
            physiological_validation_json=validation,
            sensor_json=json.dumps(
                {
                    "status": "reliable",
                    "pattern": "none",
                    "block_ecological_interpretation": False,
                }
            ),
            sensor_validation_json=validation,
            domain_rag_trace_json="{}",
            first_adjudication_rag_trace_json="{}",
        )
        self.assertFalse(output["should_second_pass"])
        self.assertEqual([], json.loads(output["second_pass_reasons_json"]))

    def test_second_trigger_drops_review_request_caused_only_by_clean_physio_nonresponse(self) -> None:
        main = _load_main(self.by_title["二审触发判定"]["data"]["code"])
        validation = json.dumps(
            {
                "parse_ok": True,
                "issue_count": 0,
                "unsupported_claims_count": 0,
                "domain_violations_count": 0,
            }
        )
        output = main(
            first_json=json.dumps(
                {
                    "adjudication_status": "second_pass_required",
                    "status": "uncertain",
                    "risk_type": "insufficient_evidence",
                    "evidence": [{"source": "physiological_agent"}],
                    "conflicts_detected": [
                        {
                            "conflict_type": "water_physio",
                            "description": "心率升高但水质稳定",
                            "severity": "moderate",
                        }
                    ],
                    "needs_human_review": True,
                }
            ),
            first_validation_json=validation,
            water_json=json.dumps({"status": "normal", "pattern": "stable"}),
            water_validation_json=validation,
            physiological_json=json.dumps(
                {"status": "warning", "pattern": "group_elevated"}
            ),
            physiological_validation_json=validation,
            sensor_json=json.dumps(
                {
                    "status": "reliable",
                    "pattern": "none",
                    "block_ecological_interpretation": False,
                }
            ),
            sensor_validation_json=validation,
            domain_rag_trace_json="{}",
            first_adjudication_rag_trace_json="{}",
        )
        self.assertFalse(output["should_second_pass"])
        self.assertEqual([], json.loads(output["second_pass_reasons_json"]))

    def test_second_trigger_keeps_material_combined_conflict(self) -> None:
        main = _load_main(self.by_title["二审触发判定"]["data"]["code"])
        validation = json.dumps(
            {
                "parse_ok": True,
                "issue_count": 0,
                "unsupported_claims_count": 0,
                "domain_violations_count": 0,
            }
        )
        output = main(
            first_json=json.dumps(
                {
                    "adjudication_status": "final",
                    "status": "warning",
                    "risk_type": "combined_anomaly",
                    "evidence": [{"source": "water_quality_agent"}],
                    "conflicts_detected": [
                        {
                            "conflict_type": "water_physio",
                            "description": "两域异常的综合解释仍冲突",
                            "severity": "moderate",
                        }
                    ],
                    "needs_human_review": False,
                }
            ),
            first_validation_json=validation,
            water_json=json.dumps({"status": "warning", "pattern": "do_shift"}),
            water_validation_json=validation,
            physiological_json=json.dumps(
                {"status": "warning", "pattern": "group_elevated"}
            ),
            physiological_validation_json=validation,
            sensor_json=json.dumps(
                {
                    "status": "reliable",
                    "pattern": "none",
                    "block_ecological_interpretation": False,
                }
            ),
            sensor_validation_json=validation,
            domain_rag_trace_json="{}",
            first_adjudication_rag_trace_json="{}",
        )
        self.assertTrue(output["should_second_pass"])
        self.assertIn(
            "first_conflict_present",
            json.loads(output["second_pass_reasons_json"]),
        )

    def test_llm_prompts_require_chinese_and_use_zero_temperature(self) -> None:
        llm_nodes = [node for node in self.nodes if node["data"].get("type") == "llm"]
        self.assertEqual(7, len(llm_nodes))
        for node in llm_nodes:
            prompt = "\n".join(
                item.get("text", "") for item in node["data"]["prompt_template"]
            )
            self.assertIn("所有自由文本字段必须使用简体中文", prompt)
            self.assertEqual(0.0, node["data"]["model"]["completion_params"]["temperature"])

    def test_empty_retrieval_is_explicit_and_segment_ids_are_traceable(self) -> None:
        organizer = self.by_title["首轮仲裁规则整理器"]["data"]
        main = _load_main(organizer["code"])
        empty = main(
            retrieval=None,
            query="证据不足",
            query_components_json=json.dumps(["证据不足"]),
        )
        self.assertIn("NO_RETRIEVAL_RESULT", empty["rag_context"])
        self.assertEqual([], json.loads(empty["segment_ids_json"]))

        hit = main(
            retrieval=[
                {
                    "content": "[SEGMENT_ID]: ARB-003\n规则正文",
                    "score": 0.81,
                    "document_id": "doc-1",
                }
            ],
            query="领域隔离",
            query_components_json=json.dumps(["领域隔离"]),
        )
        self.assertEqual(["ARB-003"], json.loads(hit["segment_ids_json"]))
        trace = json.loads(hit["rag_trace_json"])
        self.assertEqual("first_adjudication", trace["stage"])
        self.assertEqual(["ARB-003"], trace["segment_ids"])
        self.assertEqual([0.81], trace["scores"])

    def test_preserves_quick_path_pending_memory_human_review_and_single_output(self) -> None:
        edges = self.named_edges()
        required = {
            ("是否进入完整分析", "false", "统一终审结果聚合器"),
            ("首轮终审输出", "source", "首轮待审核病例构建器"),
            ("首轮是否写入草稿本", "true", "写入草稿本知识库（首轮）"),
            ("二审终审输出", "source", "二审待审核病例构建器"),
            ("二审是否写入草稿本", "true", "写入草稿本知识库（二审）"),
            ("二审草稿写入结果整理", "source", "二审后是否转人工审核"),
            ("二审后是否转人工审核", "true", "统一终审结果聚合器"),
            ("统一终审结果聚合器", "source", "统一结果输出"),
        }
        self.assertTrue(required.issubset(edges), required - edges)
        ends = [node for node in self.nodes if node["data"].get("type") == "end"]
        self.assertEqual(1, len(ends))
        self.assertEqual(
            list(self.builder.base.VISIBLE_OUTPUTS),
            [item["variable"] for item in ends[0]["data"]["outputs"]],
        )

    def test_graph_is_reachable_acyclic_and_selectors_resolve(self) -> None:
        counts = Counter(node["data"].get("type", "") for node in self.nodes)
        self.assertEqual(
            {
                "start": 1,
                "code": 20,
                "if-else": 5,
                "end": 1,
                "knowledge-retrieval": 6,
                "llm": 7,
                "http-request": 2,
                "variable-aggregator": 1,
            },
            dict(counts),
        )
        self.assertEqual(43, len(self.nodes))

        start = next(node["id"] for node in self.nodes if node["data"].get("type") == "start")
        reachable = {start}
        changed = True
        while changed:
            changed = False
            for edge in self.edges:
                self.assertIn(edge["source"], self.by_id)
                self.assertIn(edge["target"], self.by_id)
                if edge["source"] in reachable and edge["target"] not in reachable:
                    reachable.add(edge["target"])
                    changed = True
        self.assertEqual(set(self.by_id), reachable)

        indegree = {node_id: 0 for node_id in self.by_id}
        adjacency = {node_id: [] for node_id in self.by_id}
        for edge in self.edges:
            indegree[edge["target"]] += 1
            adjacency[edge["source"]].append(edge["target"])
        queue = [node_id for node_id, count in indegree.items() if count == 0]
        visited = 0
        while queue:
            current = queue.pop()
            visited += 1
            for target in adjacency[current]:
                indegree[target] -= 1
                if indegree[target] == 0:
                    queue.append(target)
        self.assertEqual(len(self.nodes), visited)

        outputs: dict[str, set[str]] = {}
        for node in self.nodes:
            node_type = node["data"].get("type")
            if node_type == "start":
                outputs[node["id"]] = {
                    item["variable"] for item in node["data"].get("variables", [])
                }
            elif node_type == "code":
                outputs[node["id"]] = set(node["data"].get("outputs", {}))
            elif node_type == "llm":
                outputs[node["id"]] = {"text"}
            elif node_type == "knowledge-retrieval":
                outputs[node["id"]] = {"result"}
            elif node_type == "http-request":
                outputs[node["id"]] = {"body", "status_code", "headers", "files"}
            else:
                outputs[node["id"]] = set()

        for node in self.nodes:
            for variable in node["data"].get("variables", []):
                if "value_selector" not in variable:
                    continue
                source, output = variable["value_selector"][:2]
                self.assertIn(source, outputs, node["data"].get("title"))
                self.assertIn(output, outputs[source], node["data"].get("title"))
            selector = node["data"].get("query_variable_selector")
            if selector:
                self.assertIn(selector[0], outputs)
                self.assertIn(selector[1], outputs[selector[0]])


if __name__ == "__main__":
    unittest.main()
