from __future__ import annotations

import json
import unittest


def _load_main(code: str):
    namespace: dict[str, object] = {}
    exec(code, namespace)
    return namespace["main"]


def _result_payload(
    *,
    status: str,
    risk_type: str,
    needs_human_review: bool = False,
    memory_candidate: dict[str, object] | None = None,
) -> dict[str, object]:
    return {
        "schema_version": "dimas.result.v1",
        "window_id": "TEST_20260726T120000Z",
        "analysis_route": "FIRST_PASS_FINAL",
        "status": status,
        "risk_type": risk_type,
        "evidence_strength": "high",
        "summary": "当前窗口出现具有复核价值的连续监测异常模式。",
        "action": "复核原始数据并持续观察后续窗口。",
        "trigger_reasons": [
            "history_60m:dissolved_oxygen_mg_l:progressive_fall",
            "history_60m:heart_rate:persistent_elevated",
        ],
        "evidence": [
            {
                "source": "deterministic",
                "variable": "dissolved_oxygen_mg_l",
                "observation": "前一小时溶解氧呈渐进下降，当前窗口仍处于较低水平。",
                "supports": risk_type,
                "reliability": "high",
            },
            {
                "source": "physiological_agent",
                "variable": "heart_rate",
                "observation": "多只牡蛎心率相对各自长期基线持续升高。",
                "supports": risk_type,
                "reliability": "moderate",
            },
        ],
        "needs_human_review": needs_human_review,
        "memory_candidate": memory_candidate,
        "agent_outputs": {},
    }


class BuildB6V161MemoryPolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from tools import build_b6_v1_6 as previous
        from tools import build_b6_v1_6_1 as builder

        cls.builder = builder
        cls.workflow = builder.build_workflow()
        cls.previous = previous.build_workflow()
        cls.nodes = cls.workflow["workflow"]["graph"]["nodes"]
        cls.by_title = {
            node["data"].get("title", ""): node for node in cls.nodes
        }

    def _run_builder(self, title: str, payload: dict[str, object]) -> dict[str, object]:
        code = self.by_title[title]["data"]["code"]
        return _load_main(code)(json.dumps(payload, ensure_ascii=False))

    def test_v161_preserves_v16_topology(self) -> None:
        current_graph = self.workflow["workflow"]["graph"]
        previous_graph = self.previous["workflow"]["graph"]
        self.assertEqual(len(previous_graph["nodes"]), len(current_graph["nodes"]))
        self.assertEqual(len(previous_graph["edges"]), len(current_graph["edges"]))
        self.assertEqual(
            {node["id"] for node in previous_graph["nodes"]},
            {node["id"] for node in current_graph["nodes"]},
        )

    def test_sensor_anomaly_never_enters_pending_case_memory(self) -> None:
        payload = _result_payload(
            status="sensor_check",
            risk_type="sensor_anomaly",
            needs_human_review=True,
            memory_candidate={
                "candidate_id": "bad-sensor-case",
                "case_type": "sensor_anomaly",
                "pattern": "探头质量异常。",
                "evidence_window_ids": ["TEST_20260726T120000Z"],
            },
        )
        for title in ("首轮待审核病例构建器", "二审待审核病例构建器"):
            result = self._run_builder(title, payload)
            normalized = json.loads(result["result_json"])
            self.assertFalse(result["should_write_pending_memory"], title)
            self.assertEqual("{}", result["request_body_json"], title)
            self.assertIsNone(normalized["memory_candidate"], title)

    def test_all_three_biological_warning_types_write_deterministically(self) -> None:
        for risk_type in (
            "water_quality_shift",
            "physiological_deviation",
            "combined_anomaly",
        ):
            payload = _result_payload(status="warning", risk_type=risk_type)
            result = self._run_builder("二审待审核病例构建器", payload)
            normalized = json.loads(result["result_json"])
            self.assertTrue(result["should_write_pending_memory"], risk_type)
            self.assertEqual(
                risk_type,
                normalized["memory_candidate"]["case_type"],
                risk_type,
            )

    def test_uncertain_human_review_case_writes_but_watch_and_normal_do_not(self) -> None:
        uncertain = self._run_builder(
            "二审待审核病例构建器",
            _result_payload(
                status="uncertain",
                risk_type="insufficient_evidence",
                needs_human_review=True,
            ),
        )
        self.assertTrue(uncertain["should_write_pending_memory"])
        self.assertEqual(
            "uncertain_case",
            json.loads(uncertain["result_json"])["memory_candidate"]["case_type"],
        )

        for status, risk_type in (
            ("watch", "water_quality_shift"),
            ("normal", "none"),
        ):
            result = self._run_builder(
                "二审待审核病例构建器",
                _result_payload(status=status, risk_type=risk_type),
            )
            self.assertFalse(result["should_write_pending_memory"], status)

    def test_pending_document_is_compact_chinese_single_case_card(self) -> None:
        result = self._run_builder(
            "二审待审核病例构建器",
            _result_payload(status="warning", risk_type="combined_anomaly"),
        )
        body = json.loads(result["request_body_json"])
        text = body["text"]

        self.assertEqual("high_quality", body["indexing_technique"])
        self.assertEqual("text_model", body["doc_form"])
        self.assertEqual("Chinese Simplified", body["doc_language"])
        self.assertEqual("custom", body["process_rule"]["mode"])
        segmentation = body["process_rule"]["rules"]["segmentation"]
        self.assertEqual("\n\n---CASE-END---\n\n", segmentation["separator"])
        self.assertEqual(1800, segmentation["max_tokens"])
        self.assertEqual(0, segmentation["chunk_overlap"])

        self.assertIn("CASE_TYPE: combined_anomaly", text)
        self.assertIn("TRIGGER_REASONS", text)
        self.assertIn("KEY_EVIDENCE", text)
        self.assertIn("---CASE-END---", text)
        self.assertNotIn("FULL RESULT JSON", text)
        self.assertNotIn('"agent_outputs"', text)
        self.assertLess(len(text), 5000)


if __name__ == "__main__":
    unittest.main()
