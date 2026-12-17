from __future__ import annotations

import copy
import json
import unittest

from server.dimas_server.result_contract import (
    ResultContractValidator,
    ResultValidationError,
)


def valid_result() -> dict:
    return {
        "schema_version": "dimas.result.v1",
        "window_id": "window-001",
        "analysis_route": "FAST_PATH_NORMAL",
        "status": "normal",
        "risk_type": "none",
        "evidence_strength": "high",
        "summary": "当前窗口未见触发条件。",
        "action": "继续监测。",
        "needs_human_review": False,
        "event_context_used": False,
        "eligible_for_detection_metric": True,
        "trigger_reasons": [],
        "evidence": [],
        "agent_outputs": {},
        "memory_candidate": None,
        "processing": {
            "data_source": "replay",
            "force_full_analysis": False,
            "llm_invoked": False,
            "llm_call_count": 0,
        },
    }


class ResultContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.validator = ResultContractValidator()

    def test_valid_result_object_and_json_string_are_accepted(self) -> None:
        expected = valid_result()

        self.assertEqual(expected, self.validator.validate(expected, "window-001"))
        self.assertEqual(
            expected,
            self.validator.validate(json.dumps(expected), "window-001"),
        )

    def test_missing_field_is_rejected_without_echoing_payload(self) -> None:
        payload = valid_result()
        payload.pop("summary")

        with self.assertRaises(ResultValidationError) as raised:
            self.validator.validate(payload, "window-001")

        self.assertEqual("invalid_result_schema", raised.exception.category)
        self.assertNotIn("继续监测", str(raised.exception))

    def test_unknown_enum_is_rejected(self) -> None:
        payload = copy.deepcopy(valid_result())
        payload["status"] = "critical"

        with self.assertRaises(ResultValidationError) as raised:
            self.validator.validate(payload, "window-001")

        self.assertEqual("invalid_result_schema", raised.exception.category)

    def test_result_window_must_match_requested_window(self) -> None:
        with self.assertRaises(ResultValidationError) as raised:
            self.validator.validate(valid_result(), "window-other")

        self.assertEqual("window_id_mismatch", raised.exception.category)


if __name__ == "__main__":
    unittest.main()
