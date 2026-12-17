from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import re

import yaml


class BuildB6V1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools.build_b6_v1 import build_workflow, write_workflow

        cls.build_workflow = staticmethod(build_workflow)
        cls.write_workflow = staticmethod(write_workflow)
        cls.workflow = build_workflow()
        cls.nodes = cls.workflow["workflow"]["graph"]["nodes"]
        cls.edges = cls.workflow["workflow"]["graph"]["edges"]
        cls.by_id = {node["id"]: node for node in cls.nodes}
        cls.by_title = {node["data"].get("title", ""): node for node in cls.nodes}

    def test_workflow_round_trips_as_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_workflow(Path(tmp) / "B6.yml")
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual("app", loaded["kind"])
        self.assertEqual("0.5.0", loaded["version"])

    def test_has_one_standard_start_node_with_one_json_input(self) -> None:
        starts = [node for node in self.nodes if node["data"].get("type") == "start"]
        self.assertEqual(1, len(starts))
        data = starts[0]["data"]
        self.assertEqual("paragraph", data["variables"][0]["type"])
        self.assertEqual("window_payload", data["variables"][0]["variable"])
        self.assertTrue(data["variables"][0]["required"])

    def test_removes_legacy_triggers_tools_and_http_writes(self) -> None:
        node_types = {node["data"].get("type") for node in self.nodes}
        self.assertNotIn("trigger-webhook", node_types)
        self.assertNotIn("tool", node_types)
        self.assertNotIn("http-request", node_types)
        serialized = yaml.safe_dump(self.workflow, allow_unicode=True, sort_keys=False)
        for forbidden in (
            "host.docker.internal",
            "Bearer ",
            "dataset-",
            "password",
            "mysql",
            "weather",
            "production",
            "experiment",
            "CNY70",
            "STM32",
            "trigger-webhook",
            "http-request",
        ):
            self.assertNotIn(forbidden, serialized)

    def test_has_exactly_five_llm_nodes_and_deepseek_model(self) -> None:
        llms = [node for node in self.nodes if node["data"].get("type") == "llm"]
        self.assertEqual(5, len(llms))
        for node in llms:
            model = node["data"]["model"]
            self.assertEqual("deepseek-v3", model["name"])
            self.assertEqual("langgenius/tongyi/tongyi", model["provider"])
            self.assertEqual("json_object", model["completion_params"]["response_format"])

    def test_has_three_domain_agents_one_adjudicator_and_one_optional_reviewer(self) -> None:
        titles = set(self.by_title)
        self.assertIn("水质背景智能体", titles)
        self.assertIn("生理证据智能体", titles)
        self.assertIn("传感器可信性智能体", titles)
        self.assertIn("领域仲裁智能体", titles)
        self.assertIn("冲突复核智能体", titles)

    def test_has_five_retrieval_nodes_and_no_external_data_retrieval(self) -> None:
        retrieval = [node for node in self.nodes if node["data"].get("type") == "knowledge-retrieval"]
        self.assertEqual(5, len(retrieval))
        titles = {node["data"].get("title") for node in retrieval}
        self.assertEqual(
            {"水质知识检索", "生理知识检索", "传感器知识检索", "仲裁规则检索", "已审核病例检索"},
            titles,
        )

    def test_has_three_end_nodes_with_identical_six_outputs(self) -> None:
        ends = [node for node in self.nodes if node["data"].get("type") == "end"]
        self.assertEqual(3, len(ends))
        expected = [
            "window_id",
            "analysis_route",
            "status",
            "summary",
            "action",
            "result_json",
        ]
        for node in ends:
            self.assertEqual(expected, [item["variable"] for item in node["data"]["outputs"]])

    def test_all_edges_reference_existing_nodes_and_all_nodes_are_reachable(self) -> None:
        for edge in self.edges:
            self.assertIn(edge["source"], self.by_id)
            self.assertIn(edge["target"], self.by_id)
        start_id = next(node["id"] for node in self.nodes if node["data"].get("type") == "start")
        reachable = {start_id}
        changed = True
        while changed:
            changed = False
            for edge in self.edges:
                if edge["source"] in reachable and edge["target"] not in reachable:
                    reachable.add(edge["target"])
                    changed = True
        self.assertEqual(set(self.by_id), reachable)

    def test_all_variable_selectors_and_prompt_references_target_real_outputs(self) -> None:
        outputs_by_id: dict[str, set[str]] = {}
        for node in self.nodes:
            node_type = node["data"].get("type")
            if node_type == "start":
                outputs_by_id[node["id"]] = {item["variable"] for item in node["data"]["variables"]}
            elif node_type == "code":
                outputs_by_id[node["id"]] = set(node["data"]["outputs"])
            elif node_type == "llm":
                outputs_by_id[node["id"]] = {"text"}
            elif node_type == "knowledge-retrieval":
                outputs_by_id[node["id"]] = {"result"}
            else:
                outputs_by_id[node["id"]] = set()

        selectors: list[tuple[str, str, str]] = []
        for node in self.nodes:
            data = node["data"]
            title = data.get("title", node["id"])
            for variable in data.get("variables", []):
                selector = variable.get("value_selector")
                if selector:
                    selectors.append((title, selector[0], selector[1]))
            for case in data.get("cases", []):
                for condition in case.get("conditions", []):
                    selector = condition.get("variable_selector")
                    if selector:
                        selectors.append((title, selector[0], selector[1]))
            selector = data.get("query_variable_selector")
            if selector:
                selectors.append((title, selector[0], selector[1]))
            for output in data.get("outputs", []) if isinstance(data.get("outputs"), list) else []:
                selector = output.get("value_selector")
                if selector:
                    selectors.append((title, selector[0], selector[1]))
            for prompt in data.get("prompt_template", []):
                for source, output in re.findall(r"\{\{#([^.]+)\.([^#]+)#\}\}", prompt.get("text", "")):
                    selectors.append((title, source, output))

        invalid = [
            f"{title}: {source}.{output}"
            for title, source, output in selectors
            if source not in outputs_by_id or output not in outputs_by_id[source]
        ]
        self.assertEqual([], invalid)

    def test_gate_and_branch_contract_are_explicit(self) -> None:
        gate = self.by_title["DI-MAS入口门控"]
        branch = self.by_title["是否进入完整分析"]
        gate_outputs = set(gate["data"]["outputs"])
        self.assertIn("full_analysis_required", gate_outputs)
        self.assertIn("window_id", gate_outputs)
        self.assertIn("event_context_used", gate_outputs)
        cases = branch["data"]["cases"]
        self.assertEqual(1, len(cases))
        self.assertEqual("full_analysis_required", cases[0]["conditions"][0]["variable_selector"][1])
        self.assertIs(cases[0]["conditions"][0]["value"], True)

    def test_input_gate_code_contains_contract_and_no_event_leakage_rule(self) -> None:
        gate = self.by_title["DI-MAS入口门控"]
        code = gate["data"]["code"]
        self.assertIn("dimas.window.v1", code)
        self.assertIn("force_full_analysis", code)
        self.assertIn("visible_to_agents", code)
        self.assertIn("event_context_used", code)
        self.assertIn("eligible_for_detection_metric", code)

    def test_agent_prompts_define_domain_boundaries(self) -> None:
        prompts = "\n".join(
            prompt["text"]
            for node in self.nodes
            if node["data"].get("type") == "llm"
            for prompt in node["data"].get("prompt_template", [])
        )
        for required in ("不得诊断疾病", "不得把事件标签当作传感器证据", "只输出一个JSON对象", "DO"):
            self.assertIn(required, prompts)

    def test_no_visible_output_node_has_legacy_output_names(self) -> None:
        serialized = yaml.safe_dump(self.workflow, allow_unicode=True, sort_keys=False)
        for forbidden in ("输出 2", "输出 3", "输出 5", "final_route", "risk_level", "confidence"):
            self.assertNotIn(f"variable: {forbidden}", serialized)


if __name__ == "__main__":
    unittest.main()
