from __future__ import annotations

import re
import json
import tempfile
import unittest
from pathlib import Path

import yaml


class BuildB6V11Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools.build_b6_v1_1 import build_workflow, write_workflow

        cls.workflow = build_workflow()
        cls.write_workflow = staticmethod(write_workflow)
        cls.nodes = cls.workflow["workflow"]["graph"]["nodes"]
        cls.edges = cls.workflow["workflow"]["graph"]["edges"]
        cls.by_id = {node["id"]: node for node in cls.nodes}
        cls.by_title = {node["data"].get("title", ""): node for node in cls.nodes}

    def test_written_yaml_uses_dify_app_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_workflow(Path(tmp) / "B6-v1.1.yml")
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual("app", loaded["kind"])
        self.assertEqual("0.5.0", loaded["version"])
        self.assertEqual("DI-MAS-B6-v1.1-dual-review", loaded["app"]["name"])

    def test_restores_two_domain_reviewers_and_independent_final_adjudicator(self) -> None:
        llms = [node for node in self.nodes if node["data"].get("type") == "llm"]
        self.assertEqual(7, len(llms))
        titles = {node["data"]["title"] for node in llms}
        self.assertEqual(
            {
                "水质背景智能体",
                "生理证据智能体",
                "传感器可信性智能体",
                "首轮跨域仲裁智能体",
                "水质二审智能体",
                "生理二审智能体",
                "最终仲裁智能体",
            },
            titles,
        )
        self.assertNotIn("冲突复核智能体", titles)

    def test_second_pass_fans_out_and_rejoins_before_final_adjudication(self) -> None:
        title_by_id = {node["id"]: node["data"].get("title") for node in self.nodes}
        named_edges = {
            (title_by_id[edge["source"]], edge["sourceHandle"], title_by_id[edge["target"]])
            for edge in self.edges
        }
        self.assertIn(("是否进入双领域二审", "true", "水质二审智能体"), named_edges)
        self.assertIn(("是否进入双领域二审", "true", "生理二审智能体"), named_edges)
        self.assertIn(("水质二审智能体", "source", "二审输出规范化"), named_edges)
        self.assertIn(("生理二审智能体", "source", "二审输出规范化"), named_edges)
        self.assertIn(("二审输出规范化", "source", "最终仲裁智能体"), named_edges)
        self.assertIn(("最终仲裁智能体", "source", "二审终审输出"), named_edges)
        self.assertIn(("是否进入双领域二审", "false", "首轮终审输出"), named_edges)

    def test_model_call_counts_are_four_and_seven(self) -> None:
        first_code = self.by_title["首轮终审输出"]["data"]["code"]
        second_code = self.by_title["二审终审输出"]["data"]["code"]
        self.assertIn("LLM_CALL_COUNT = 4", first_code)
        self.assertIn("LLM_CALL_COUNT = 7", second_code)

    def test_second_pass_gate_does_not_use_llm_confidence(self) -> None:
        code = self.by_title["首轮仲裁解析与二审判定"]["data"]["code"]
        self.assertIn("should_second_pass", code)
        self.assertNotIn("confidence", code.lower())
        self.assertNotIn("tau_conf", code.lower())

    def test_three_end_nodes_have_identical_six_outputs(self) -> None:
        ends = [node for node in self.nodes if node["data"].get("type") == "end"]
        self.assertEqual(3, len(ends))
        expected = ["window_id", "analysis_route", "status", "summary", "action", "result_json"]
        for node in ends:
            self.assertEqual(expected, [item["variable"] for item in node["data"]["outputs"]])

    def test_all_nodes_are_reachable_and_selectors_resolve(self) -> None:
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

        outputs: dict[str, set[str]] = {}
        for node in self.nodes:
            node_type = node["data"].get("type")
            if node_type == "start":
                outputs[node["id"]] = {item["variable"] for item in node["data"]["variables"]}
            elif node_type == "code":
                outputs[node["id"]] = set(node["data"]["outputs"])
            elif node_type == "llm":
                outputs[node["id"]] = {"text"}
            elif node_type == "knowledge-retrieval":
                outputs[node["id"]] = {"result"}
            else:
                outputs[node["id"]] = set()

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
            if isinstance(data.get("outputs"), list):
                for output in data["outputs"]:
                    selector = output.get("value_selector")
                    if selector:
                        selectors.append((title, selector[0], selector[1]))
            for prompt in data.get("prompt_template", []):
                for source, output in re.findall(r"\{\{#([^.]+)\.([^#]+)#\}\}", prompt.get("text", "")):
                    selectors.append((title, source, output))
        invalid = [
            f"{title}: {source}.{output}"
            for title, source, output in selectors
            if source not in outputs or output not in outputs[source]
        ]
        self.assertEqual([], invalid)

    def test_removes_only_obsolete_external_and_memory_write_nodes(self) -> None:
        node_types = {node["data"].get("type") for node in self.nodes}
        self.assertNotIn("trigger-webhook", node_types)
        self.assertNotIn("tool", node_types)
        self.assertNotIn("http-request", node_types)
        serialized = yaml.safe_dump(self.workflow, allow_unicode=True, sort_keys=False)
        for forbidden in (
            "host.docker.internal",
            "Bearer ",
            "dataset-",
            "mysql",
            "weather",
            "production",
            "experiment",
            "CNY70",
            "STM32",
            "critical",
            "confidence",
        ):
            self.assertNotIn(forbidden, serialized)

    def test_second_pass_prompts_preserve_domain_isolation(self) -> None:
        water = self.by_title["水质二审智能体"]["data"]["prompt_template"][0]["text"]
        physio = self.by_title["生理二审智能体"]["data"]["prompt_template"][0]["text"]
        final = self.by_title["最终仲裁智能体"]["data"]["prompt_template"][0]["text"]
        self.assertIn("不得读取牡蛎个体心率", water)
        self.assertIn("不得读取水温、盐度、pH或DO", physio)
        self.assertIn("水质二审和生理二审", final)
        self.assertIn("不得把事件标签当作传感器证据", final)

    def test_result_schema_supports_seven_call_dual_review_routes(self) -> None:
        root = Path(__file__).resolve().parents[1]
        schema = json.loads((root / "schemas" / "dimas_result_v1.schema.json").read_text(encoding="utf-8"))
        routes = schema["properties"]["analysis_route"]["enum"]
        self.assertIn("FIRST_PASS_FINAL", routes)
        self.assertIn("SECOND_PASS_FINAL", routes)
        self.assertEqual(7, schema["properties"]["processing"]["properties"]["llm_call_count"]["maximum"])


if __name__ == "__main__":
    unittest.main()
