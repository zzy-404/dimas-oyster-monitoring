from __future__ import annotations

import copy
import unittest

import requests

from server.dimas_server.dify_client import DifyWorkflowClient, DifyWorkflowError
from server.dimas_server.result_contract import ResultContractValidator
from tests.server.test_result_contract import valid_result


class FakeResponse:
    def __init__(self, status_code: int, payload: dict | None) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    def __init__(self, responses: list[FakeResponse | Exception]) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []
        self.closed = False

    def request(self, method: str, url: str, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return value

    def close(self) -> None:
        self.closed = True


def successful_response(result: dict | None = None) -> FakeResponse:
    result = result or valid_result()
    return FakeResponse(
        200,
        {
            "data": {
                "status": "succeeded",
                "outputs": {"result_json": result},
            }
        },
    )


class DifyClientTests(unittest.TestCase):
    def build_client(
        self,
        responses: list[FakeResponse | Exception],
        sleeps: list[float] | None = None,
    ) -> tuple[DifyWorkflowClient, FakeSession]:
        session = FakeSession(responses)
        sleep_values = sleeps if sleeps is not None else []
        return (
            DifyWorkflowClient(
                api_key="app-test-secret",
                base_url="http://dify.local/v1",
                session=session,
                validator=ResultContractValidator(),
                sleeper=sleep_values.append,
            ),
            session,
        )

    def test_blocking_request_uses_only_window_payload_input(self) -> None:
        client, session = self.build_client([successful_response()])
        payload = {"window_id": "window-001", "schema_version": "dimas.window.v2"}

        result = client.run_workflow(payload)

        self.assertEqual("normal", result["status"])
        call = session.calls[0]
        self.assertEqual("POST", call["method"])
        self.assertTrue(call["url"].endswith("/workflows/run"))
        self.assertEqual("blocking", call["json"]["response_mode"])
        self.assertEqual("dimas-dashboard", call["json"]["user"])
        self.assertEqual({"window_payload"}, set(call["json"]["inputs"]))
        self.assertIn('"window_id":"window-001"', call["json"]["inputs"]["window_payload"])

    def test_connection_failure_is_retried_once(self) -> None:
        sleeps: list[float] = []
        client, session = self.build_client(
            [requests.ConnectionError("private"), successful_response()], sleeps
        )

        result = client.run_workflow({"window_id": "window-001"})

        self.assertEqual("normal", result["status"])
        self.assertEqual(2, len(session.calls))
        self.assertEqual([1.0], sleeps)

    def test_read_timeout_is_not_retried_or_echoed(self) -> None:
        client, session = self.build_client([requests.ReadTimeout("private-body")])

        with self.assertRaises(DifyWorkflowError) as raised:
            client.run_workflow({"window_id": "window-001"})

        self.assertEqual("read_timeout", raised.exception.category)
        self.assertEqual(1, len(session.calls))
        self.assertNotIn("private-body", str(raised.exception))
        self.assertNotIn("app-test-secret", str(raised.exception))

    def test_failed_or_malformed_dify_response_is_classified(self) -> None:
        cases = (
            (FakeResponse(500, {}), "http_error"),
            (FakeResponse(200, {"data": {"status": "failed"}}), "workflow_failed"),
            (FakeResponse(200, {"data": {"status": "succeeded", "outputs": {}}}), "result_missing"),
            (FakeResponse(200, None), "invalid_response_json"),
        )
        for response, category in cases:
            with self.subTest(category=category):
                client, _ = self.build_client([response])
                with self.assertRaises(DifyWorkflowError) as raised:
                    client.run_workflow({"window_id": "window-001"})
                self.assertEqual(category, raised.exception.category)

    def test_invalid_result_schema_is_rejected(self) -> None:
        result = copy.deepcopy(valid_result())
        result.pop("summary")
        client, _ = self.build_client([successful_response(result)])

        with self.assertRaises(DifyWorkflowError) as raised:
            client.run_workflow({"window_id": "window-001"})

        self.assertEqual("invalid_result_schema", raised.exception.category)


if __name__ == "__main__":
    unittest.main()
