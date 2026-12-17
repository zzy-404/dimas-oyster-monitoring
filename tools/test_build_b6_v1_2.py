from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

import yaml


class BuildB6V12Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools import build_b6_v1_2 as builder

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

    def test_written_yaml_uses_v12_app_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self.builder.write_workflow(Path(tmp) / "B6-v1.2.yml")
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual("app", loaded["kind"])
        self.assertEqual("0.5.0", loaded["version"])
        self.assertEqual("DI-MAS-B6-v1.2-audited-full-chain", loaded["app"]["name"])

    def test_restores_v04_full_reasoning_skeleton(self) -> None:
        counts: dict[str, int] = {}
        for node in self.nodes:
            node_type = node["data"].get("type", "")
            counts[node_type] = counts.get(node_type, 0) + 1
        self.assertEqual(
            {
                "start": 1,
                "code": 12,
                "if-else": 2,
                "end": 3,
                "knowledge-retrieval": 5,
                "llm": 7,
            },
            counts,
        )
        self.assertEqual(30, len(self.nodes))

    def test_five_retrievals_join_only_through_rag_organizer(self) -> None:
        edges = self.named_edges()
        retrieval_titles = {
            "水质知识检索",
            "生理知识检索",
            "传感器知识检索",
            "仲裁规则检索",
            "已审核病例检索",
        }
        for title in retrieval_titles:
            self.assertIn(("是否进入完整分析", "true", title), edges)
            self.assertIn((title, "source", "RAG上下文整理器"), edges)

        organizer = self.by_title["RAG上下文整理器"]["data"]
        self.assertEqual(5, len(organizer["variables"]))
        self.assertIn("rag_trace_json", organizer["outputs"])
        for node in self.nodes:
            if node["data"].get("type") != "llm":
                continue
            prompt = "\n".join(item.get("text", "") for item in node["data"].get("prompt_template", []))
            for retrieval_id in (
                self.by_title[title]["id"] for title in retrieval_titles
            ):
                self.assertNotIn(f"{{{{#{retrieval_id}.result#}}}}", prompt)

        memory = self.by_title["已审核病例检索"]["data"]
        gate_id = self.by_title["DI-MAS入口门控"]["id"]
        self.assertEqual([gate_id, "memory_rag_query"], memory["query_variable_selector"])
        self.assertIn("memory_rag_query", self.by_title["DI-MAS入口门控"]["data"]["outputs"])

    def test_every_reasoning_llm_has_its_own_json_parser(self) -> None:
        expected = {
            "水质背景智能体": "解析水质背景JSON",
            "生理证据智能体": "解析生理证据JSON",
            "传感器可信性智能体": "解析传感器可信性JSON",
            "首轮跨域仲裁智能体": "解析首轮仲裁JSON",
            "水质二审智能体": "解析水质二审JSON",
            "生理二审智能体": "解析生理二审JSON",
            "最终仲裁智能体": "解析最终仲裁JSON",
        }
        edges = self.named_edges()
        for llm_title, parser_title in expected.items():
            self.assertIn((llm_title, "source", parser_title), edges)
            parser = self.by_title[parser_title]["data"]
            self.assertEqual("code", parser["type"])
            self.assertIn("agent_json", parser["outputs"])
            self.assertIn("validation_json", parser["outputs"])
            self.assertIn("parse_ok", parser["outputs"])
        self.assertNotIn("领域输出规范化", self.by_title)
        self.assertNotIn("二审输出规范化", self.by_title)

    def test_three_initial_parsers_rejoin_at_first_adjudicator(self) -> None:
        edges = self.named_edges()
        self.assertIn(("RAG上下文整理器", "source", "水质背景智能体"), edges)
        self.assertIn(("RAG上下文整理器", "source", "生理证据智能体"), edges)
        self.assertIn(("RAG上下文整理器", "source", "传感器可信性智能体"), edges)
        for parser in ("解析水质背景JSON", "解析生理证据JSON", "解析传感器可信性JSON"):
            self.assertIn((parser, "source", "首轮跨域仲裁智能体"), edges)

    def test_second_pass_fans_out_and_rejoins_after_independent_parsing(self) -> None:
        edges = self.named_edges()
        required = {
            ("首轮跨域仲裁智能体", "source", "解析首轮仲裁JSON"),
            ("解析首轮仲裁JSON", "source", "二审触发判定"),
            ("二审触发判定", "source", "是否进入双领域二审"),
            ("是否进入双领域二审", "false", "首轮终审输出"),
            ("是否进入双领域二审", "true", "水质二审智能体"),
            ("是否进入双领域二审", "true", "生理二审智能体"),
            ("解析水质二审JSON", "source", "最终仲裁智能体"),
            ("解析生理二审JSON", "source", "最终仲裁智能体"),
            ("最终仲裁智能体", "source", "解析最终仲裁JSON"),
            ("解析最终仲裁JSON", "source", "二审终审输出"),
        }
        self.assertTrue(required.issubset(edges), required - edges)

    def test_second_pass_trigger_does_not_use_model_confidence(self) -> None:
        code = self.by_title["二审触发判定"]["data"]["code"].lower()
        self.assertIn("should_second_pass", code)
        self.assertNotIn("confidence", code)
        self.assertNotIn("tau_conf", code)

    def test_three_end_nodes_have_identical_six_outputs(self) -> None:
        expected = ["window_id", "analysis_route", "status", "summary", "action", "result_json"]
        ends = [node for node in self.nodes if node["data"].get("type") == "end"]
        self.assertEqual(3, len(ends))
        for node in ends:
            self.assertEqual(expected, [item["variable"] for item in node["data"]["outputs"]])

    def test_all_nodes_are_reachable_acyclic_and_selectors_resolve(self) -> None:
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
                selectors.extend(
                    (title, source, output)
                    for source, output in re.findall(
                        r"\{\{#([^.]+)\.([^#]+)#\}\}",
                        prompt.get("text", ""),
                    )
                )
        invalid = [
            f"{title}: {source}.{output}"
            for title, source, output in selectors
            if source not in outputs or output not in outputs[source]
        ]
        self.assertEqual([], invalid)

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

    def test_removes_obsolete_external_nodes_and_terms(self) -> None:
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
            "CNY70",
            "STM32",
            "critical",
            "production",
            "experiment",
        ):
            self.assertNotIn(forbidden, serialized)
        self.assertNotIn("confidence", serialized.lower())

    def test_model_call_counts_are_four_and_seven(self) -> None:
        first_code = self.by_title["首轮终审输出"]["data"]["code"]
        second_code = self.by_title["二审终审输出"]["data"]["code"]
        self.assertIn("LLM_CALL_COUNT = 4", first_code)
        self.assertIn("LLM_CALL_COUNT = 7", second_code)

    def test_result_schema_still_accepts_full_chain_routes(self) -> None:
        root = Path(__file__).resolve().parents[1]
        schema = json.loads((root / "schemas" / "dimas_result_v1.schema.json").read_text(encoding="utf-8"))
        routes = schema["properties"]["analysis_route"]["enum"]
        self.assertIn("FIRST_PASS_FINAL", routes)
        self.assertIn("SECOND_PASS_FINAL", routes)
        self.assertEqual(7, schema["properties"]["processing"]["properties"]["llm_call_count"]["maximum"])


if __name__ == "__main__":
    unittest.main()
