from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]


class BuildB6V13Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools import build_b6_v1_3 as builder

        cls.builder = builder
        cls.workflow = builder.build_workflow()
        cls.graph = cls.workflow["workflow"]["graph"]
        cls.nodes = cls.graph["nodes"]
        cls.edges = cls.graph["edges"]
        cls.by_id = {node["id"]: node for node in cls.nodes}
        cls.by_title = {node["data"].get("title", ""): node for node in cls.nodes}
        cls.title_by_id = {
            node["id"]: node["data"].get("title", node["id"])
            for node in cls.nodes
        }
        schema = json.loads((ROOT / "schemas" / "dimas_result_v1.schema.json").read_text(encoding="utf-8"))
        cls.result_validator = Draft202012Validator(schema)

    def named_edges(self) -> set[tuple[str, str, str]]:
        return {
            (
                self.title_by_id[edge["source"]],
                edge["sourceHandle"],
                self.title_by_id[edge["target"]],
            )
            for edge in self.edges
        }

    def run_code(self, title: str, **kwargs: object) -> dict:
        namespace: dict[str, object] = {}
        exec(self.by_title[title]["data"]["code"], namespace)
        return namespace["main"](**kwargs)

    @staticmethod
    def result_payload(
        *,
        status: str = "normal",
        risk_type: str = "none",
        needs_human_review: bool = False,
        memory_candidate: dict | None = None,
    ) -> dict:
        return {
            "schema_version": "dimas.result.v1",
            "window_id": "RUN-001:2026-07-22T10:00:00+08:00",
            "analysis_route": "SECOND_PASS_FINAL",
            "status": status,
            "risk_type": risk_type,
            "evidence_strength": "low" if status == "uncertain" else "moderate",
            "summary": "测试窗口摘要",
            "action": "继续观察并复核证据。",
            "needs_human_review": needs_human_review,
            "event_context_used": False,
            "eligible_for_detection_metric": True,
            "trigger_reasons": ["test_fixture"],
            "evidence": [],
            "agent_outputs": {"entry_route": "FULL_ANALYSIS_WATER"},
            "memory_candidate": memory_candidate,
            "processing": {
                "data_source": "replay",
                "force_full_analysis": False,
                "llm_invoked": True,
                "llm_call_count": 7,
            },
        }

    def test_written_yaml_uses_v13_app_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self.builder.write_workflow(Path(tmp) / "B6-v1.3.yml")
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual("app", loaded["kind"])
        self.assertEqual("0.5.0", loaded["version"])
        self.assertEqual("DI-MAS-B6-v1.3-pending-memory-human-review", loaded["app"]["name"])

    def test_keeps_full_reasoning_chain_and_adds_audited_closure(self) -> None:
        counts: dict[str, int] = {}
        for node in self.nodes:
            node_type = node["data"].get("type", "")
            counts[node_type] = counts.get(node_type, 0) + 1
        self.assertEqual(
            {
                "start": 1,
                "code": 16,
                "if-else": 5,
                "end": 6,
                "knowledge-retrieval": 5,
                "llm": 7,
                "http-request": 2,
            },
            counts,
        )
        self.assertEqual(42, len(self.nodes))
        self.assertEqual(48, len(self.edges))
        for title in (
            "RAG上下文整理器",
            "解析水质背景JSON",
            "解析生理证据JSON",
            "解析传感器可信性JSON",
            "解析首轮仲裁JSON",
            "解析水质二审JSON",
            "解析生理二审JSON",
            "解析最终仲裁JSON",
            "写入草稿本知识库（首轮）",
            "写入草稿本知识库（二审）",
            "人工审核输出",
        ):
            self.assertIn(title, self.by_title)

    def test_first_and_second_pass_memory_routes_are_explicit(self) -> None:
        edges = self.named_edges()
        expected = {
            ("首轮终审输出", "source", "首轮待审核病例构建器"),
            ("首轮待审核病例构建器", "source", "首轮是否写入草稿本"),
            ("首轮是否写入草稿本", "true", "写入草稿本知识库（首轮）"),
            ("首轮是否写入草稿本", "false", "首轮结果输出（无需写草稿）"),
            ("二审终审输出", "source", "二审待审核病例构建器"),
            ("二审待审核病例构建器", "source", "二审是否写入草稿本"),
            ("二审是否写入草稿本", "true", "写入草稿本知识库（二审）"),
            ("二审是否写入草稿本", "false", "二审结果输出（无需写草稿）"),
            ("二审草稿写入结果整理", "source", "二审后是否转人工审核"),
            ("二审后是否转人工审核", "true", "人工审核输出"),
            ("二审后是否转人工审核", "false", "二审结果输出（已尝试写草稿）"),
        }
        self.assertTrue(expected.issubset(edges), expected - edges)

    def test_pending_memory_uses_secret_environment_variable(self) -> None:
        environment = {
            item["name"]: item
            for item in self.workflow["workflow"]["environment_variables"]
        }
        self.assertEqual(
            self.builder.PENDING_MEMORY_DATASET_ID,
            environment["PENDING_MEMORY_DATASET_ID"]["value"],
        )
        self.assertEqual("secret", environment["PENDING_MEMORY_API_KEY"]["value_type"])
        self.assertEqual("", environment["PENDING_MEMORY_API_KEY"]["value"])

        for title in ("写入草稿本知识库（首轮）", "写入草稿本知识库（二审）"):
            node = self.by_title[title]["data"]
            self.assertEqual("default-value", node["error_strategy"])
            self.assertIn("{{#env.PENDING_MEMORY_DATASET_ID#}}", node["url"])
            self.assertIn("{{#env.PENDING_MEMORY_API_KEY#}}", node["headers"])
            self.assertNotIn("dataset-", node["headers"])
            self.assertNotIn(self.builder.PENDING_MEMORY_DATASET_ID, node["url"])
            self.assertEqual(0, node["default_value"][0]["value"])

    def test_no_llm_is_added_for_case_draft_writing(self) -> None:
        llm_titles = {
            node["data"]["title"]
            for node in self.nodes
            if node["data"].get("type") == "llm"
        }
        self.assertEqual(7, len(llm_titles))
        self.assertFalse(any("病例" in title or "草稿" in title for title in llm_titles))

    def test_normal_result_does_not_write_pending_memory(self) -> None:
        payload = self.result_payload()
        result = self.run_code(
            "二审待审核病例构建器",
            result_json=json.dumps(payload, ensure_ascii=False),
        )
        self.assertFalse(result["should_write_pending_memory"])
        self.assertFalse(result["needs_human_review"])
        self.assertEqual("{}", result["request_body_json"])

    def test_explicit_candidate_is_written_as_deterministic_pending_record(self) -> None:
        candidate = {
            "candidate_id": "RUN-001:second_pass",
            "case_type": "water_quality_shift",
            "pattern": "DO下降且水温上升",
            "evidence_window_ids": ["RUN-001"],
            "review_status": "pending",
        }
        payload = self.result_payload(
            status="watch",
            risk_type="water_quality_shift",
            memory_candidate=candidate,
        )
        result = self.run_code(
            "二审待审核病例构建器",
            result_json=json.dumps(payload, ensure_ascii=False),
        )
        self.assertTrue(result["should_write_pending_memory"])
        body = json.loads(result["request_body_json"])
        self.assertTrue(body["name"].startswith("待审核病例_"))
        self.assertIn("MEMORY_STATUS: pending", body["text"])
        self.assertIn("FULL RESULT JSON", body["text"])
        self.assertNotIn("verified", body["text"].lower())
        self.assertEqual("high_quality", body["indexing_technique"])

    def test_unresolved_second_pass_forces_candidate_and_human_review(self) -> None:
        payload = self.result_payload(
            status="uncertain",
            risk_type="insufficient_evidence",
            needs_human_review=True,
            memory_candidate=None,
        )
        result = self.run_code(
            "二审待审核病例构建器",
            result_json=json.dumps(payload, ensure_ascii=False),
        )
        normalized = json.loads(result["result_json"])
        self.assertTrue(result["should_write_pending_memory"])
        self.assertTrue(result["needs_human_review"])
        self.assertEqual("uncertain_case", normalized["memory_candidate"]["case_type"])
        self.assertEqual("pending", normalized["memory_candidate"]["review_status"])
        self.assertEqual(
            result["candidate_id"],
            normalized["memory_candidate"]["candidate_id"],
        )
        self.assertEqual([], [error.message for error in self.result_validator.iter_errors(normalized)])

    def test_memory_write_failure_is_non_blocking_and_auditable(self) -> None:
        candidate = {
            "candidate_id": "RUN-001:second_pass",
            "case_type": "sensor_anomaly",
            "pattern": "传感器证据冲突",
            "evidence_window_ids": ["RUN-001"],
            "review_status": "pending",
        }
        payload = self.result_payload(
            status="sensor_check",
            risk_type="sensor_anomaly",
            needs_human_review=True,
            memory_candidate=candidate,
        )
        common = {
            "window_id": payload["window_id"],
            "analysis_route": payload["analysis_route"],
            "status": payload["status"],
            "summary": payload["summary"],
            "action": payload["action"],
            "result_json": json.dumps(payload, ensure_ascii=False),
        }
        success = self.run_code("二审草稿写入结果整理", status_code=201, **common)
        failure = self.run_code("二审草稿写入结果整理", status_code=0, **common)

        success_json = json.loads(success["result_json"])
        failure_json = json.loads(failure["result_json"])
        self.assertTrue(success["memory_write_ok"])
        self.assertTrue(success_json["agent_outputs"]["memory_persistence"]["written"])
        self.assertFalse(failure["memory_write_ok"])
        self.assertFalse(failure_json["agent_outputs"]["memory_persistence"]["written"])
        self.assertIn("人工补录", failure["action"])
        self.assertTrue(failure["needs_human_review"])
        self.assertEqual([], [error.message for error in self.result_validator.iter_errors(failure_json)])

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
                outputs[node["id"]] = {item["variable"] for item in node["data"]["variables"]}
            elif node_type == "code":
                outputs[node["id"]] = set(node["data"]["outputs"])
            elif node_type == "llm":
                outputs[node["id"]] = {"text"}
            elif node_type == "knowledge-retrieval":
                outputs[node["id"]] = {"result"}
            elif node_type == "http-request":
                outputs[node["id"]] = {"status_code", "body", "headers", "files"}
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

    def test_all_code_nodes_compile_and_ends_remain_concise(self) -> None:
        code_nodes = [node for node in self.nodes if node["data"].get("type") == "code"]
        self.assertEqual(16, len(code_nodes))
        for node in code_nodes:
            compile(node["data"]["code"], node["data"]["title"], "exec")

        expected = list(base_output for base_output in self.builder.base.VISIBLE_OUTPUTS)
        ends = [node for node in self.nodes if node["data"].get("type") == "end"]
        for node in ends:
            self.assertEqual(expected, [item["variable"] for item in node["data"]["outputs"]])


if __name__ == "__main__":
    unittest.main()
