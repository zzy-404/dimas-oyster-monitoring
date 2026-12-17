from __future__ import annotations

import importlib
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


class BuildB6V14Test(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.builder = importlib.import_module("tools.build_b6_v1_4")
        except ModuleNotFoundError as exc:
            self.fail(f"缺少 Dify 1.16 兼容生成器：{exc}")

        self.workflow = self.builder.build_workflow()
        self.graph = self.workflow["workflow"]["graph"]
        self.nodes = self.graph["nodes"]
        self.edges = self.graph["edges"]
        self.by_id = {node["id"]: node for node in self.nodes}
        self.title_by_id = {
            node["id"]: node["data"].get("title", node["id"])
            for node in self.nodes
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

    def test_written_yaml_uses_v14_app_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self.builder.write_workflow(Path(tmp) / "B6-v1.4.yml")
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))

        self.assertEqual("app", loaded["kind"])
        self.assertEqual("0.5.0", loaded["version"])
        self.assertEqual(
            "DI-MAS-B6-v1.4-dify-1.16-compatible",
            loaded["app"]["name"],
        )

    def test_has_one_end_node_and_globally_unique_output_names(self) -> None:
        end_nodes = [node for node in self.nodes if node["data"].get("type") == "end"]
        self.assertEqual(1, len(end_nodes))

        output_names = [
            output["variable"]
            for node in end_nodes
            for output in node["data"].get("outputs", [])
        ]
        self.assertEqual(list(self.builder.base.VISIBLE_OUTPUTS), output_names)
        self.assertEqual(len(output_names), len(set(output_names)))

        removed_end_ids = {
            self.builder.IDS["quick_end"],
            self.builder.IDS["first_end"],
            self.builder.IDS["second_end"],
            self.builder.IDS["first_written_end"],
            self.builder.IDS["second_written_end"],
            self.builder.IDS["human_end"],
        }
        self.assertTrue(removed_end_ids.isdisjoint(self.by_id))

    def test_grouped_aggregator_preserves_the_six_field_contract(self) -> None:
        aggregator = self.by_id[self.builder.IDS["terminal_aggregator"]]["data"]
        self.assertEqual("variable-aggregator", aggregator["type"])
        self.assertTrue(aggregator["advanced_settings"]["group_enabled"])

        groups = aggregator["advanced_settings"]["groups"]
        self.assertEqual(list(self.builder.base.VISIBLE_OUTPUTS), [group["group_name"] for group in groups])

        expected_sources = [
            self.builder.IDS["second_write_result"],
            self.builder.IDS["second_case_builder"],
            self.builder.IDS["first_write_result"],
            self.builder.IDS["first_case_builder"],
            self.builder.IDS["gate"],
        ]
        for group in groups:
            self.assertEqual("string", group["output_type"])
            self.assertEqual(
                [[source, group["group_name"]] for source in expected_sources],
                group["variables"],
            )

        end_node = self.by_id[self.builder.IDS["unified_end"]]["data"]
        self.assertEqual(
            [
                {
                    "value_selector": [
                        self.builder.IDS["terminal_aggregator"],
                        output,
                        "output",
                    ],
                    "value_type": "string",
                    "variable": output,
                }
                for output in self.builder.base.VISIBLE_OUTPUTS
            ],
            end_node["outputs"],
        )

    def test_all_six_terminal_routes_converge_on_the_aggregator(self) -> None:
        expected = {
            ("是否进入完整分析", "false", "统一终审结果聚合器"),
            ("首轮是否写入草稿本", "false", "统一终审结果聚合器"),
            ("首轮草稿写入结果整理", "source", "统一终审结果聚合器"),
            ("二审是否写入草稿本", "false", "统一终审结果聚合器"),
            ("二审后是否转人工审核", "false", "统一终审结果聚合器"),
            ("二审后是否转人工审核", "true", "统一终审结果聚合器"),
            ("统一终审结果聚合器", "source", "统一结果输出"),
        }
        self.assertTrue(expected.issubset(self.named_edges()), expected - self.named_edges())

        incoming = [
            edge
            for edge in self.edges
            if edge["target"] == self.builder.IDS["terminal_aggregator"]
        ]
        self.assertEqual(6, len(incoming))

    def test_aggregation_priority_selects_the_deepest_executed_result(self) -> None:
        aggregator = self.by_id[self.builder.IDS["terminal_aggregator"]]["data"]
        candidate_sources = [source for source, _ in aggregator["advanced_settings"]["groups"][0]["variables"]]
        scenarios = {
            "快速路径": (
                {self.builder.IDS["gate"]},
                self.builder.IDS["gate"],
            ),
            "首轮不写草稿": (
                {
                    self.builder.IDS["gate"],
                    self.builder.IDS["first_case_builder"],
                },
                self.builder.IDS["first_case_builder"],
            ),
            "首轮已尝试写草稿": (
                {
                    self.builder.IDS["gate"],
                    self.builder.IDS["first_case_builder"],
                    self.builder.IDS["first_write_result"],
                },
                self.builder.IDS["first_write_result"],
            ),
            "二审不写草稿": (
                {
                    self.builder.IDS["gate"],
                    self.builder.IDS["second_case_builder"],
                },
                self.builder.IDS["second_case_builder"],
            ),
            "二审已尝试写草稿或转人工": (
                {
                    self.builder.IDS["gate"],
                    self.builder.IDS["second_case_builder"],
                    self.builder.IDS["second_write_result"],
                },
                self.builder.IDS["second_write_result"],
            ),
        }
        for label, (available_sources, expected_source) in scenarios.items():
            selected = next(source for source in candidate_sources if source in available_sources)
            self.assertEqual(expected_source, selected, label)

    def test_v13_non_end_nodes_are_not_rewritten(self) -> None:
        v13_workflow = self.builder.v13.build_workflow()
        v13_nodes = {
            node["id"]: node
            for node in v13_workflow["workflow"]["graph"]["nodes"]
            if node["data"].get("type") != "end"
        }
        for node_id, old_node in v13_nodes.items():
            self.assertEqual(old_node, self.by_id[node_id], self.title_by_id[node_id])

    def test_graph_is_reachable_acyclic_and_selectors_resolve(self) -> None:
        counts = Counter(node["data"].get("type", "") for node in self.nodes)
        self.assertEqual(
            {
                "start": 1,
                "code": 16,
                "if-else": 5,
                "end": 1,
                "knowledge-retrieval": 5,
                "llm": 7,
                "http-request": 2,
                "variable-aggregator": 1,
            },
            dict(counts),
        )
        self.assertEqual(38, len(self.nodes))
        self.assertEqual(49, len(self.edges))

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

        aggregator = self.by_id[self.builder.IDS["terminal_aggregator"]]["data"]
        for group in aggregator["advanced_settings"]["groups"]:
            for source, output in group["variables"]:
                self.assertIn(source, self.by_id)
                self.assertIn(output, self.by_id[source]["data"].get("outputs", {}))

        for output in self.by_id[self.builder.IDS["unified_end"]]["data"]["outputs"]:
            selector = output["value_selector"]
            self.assertEqual(self.builder.IDS["terminal_aggregator"], selector[0])
            self.assertIn(selector[1], self.builder.base.VISIBLE_OUTPUTS)
            self.assertEqual("output", selector[2])


if __name__ == "__main__":
    unittest.main()
