from __future__ import annotations

from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
import threading
import unittest

import requests

from server.dimas_server.water_vendor import (
    MordeniotClient,
    VendorApiError,
    VendorToken,
)


NOW = datetime(2026, 7, 31, tzinfo=timezone.utc)


def token_payload(value: str = "test-token", *, minutes: int = 60) -> dict:
    return {
        "code": 200,
        "mess": "登陆成功",
        "data": {
            "token": value,
            "expire_time": int((NOW + timedelta(minutes=minutes)).timestamp()),
        },
    }


class FakeResponse:
    def __init__(
        self,
        status_code: int,
        payload: dict | None,
        headers: dict | None = None,
    ) -> None:
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}

    def json(self) -> dict:
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    def __init__(self, responses: list[FakeResponse | Exception]) -> None:
        self.responses = responses
        self.calls: list[dict] = []
        self.closed = False

    def request(self, method: str, url: str, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def close(self) -> None:
        self.closed = True


class ConcurrentAuthSession:
    def __init__(self) -> None:
        self.old_token_barrier = threading.Barrier(2)
        self.lock = threading.Lock()
        self.login_calls = 0

    def request(self, method: str, url: str, **kwargs):
        if method == "POST":
            with self.lock:
                self.login_calls += 1
                token = f"refreshed-{self.login_calls}"
            return FakeResponse(200, token_payload(token))
        authorization = kwargs["headers"]["Authorization"]
        if authorization == "Bearer old-token":
            self.old_token_barrier.wait(timeout=2)
            return FakeResponse(401, {"code": 401})
        return FakeResponse(200, {"code": 200, "data": {"ok": True}})

    def close(self) -> None:
        return None


class VendorClientTests(unittest.TestCase):
    def build_client(
        self,
        responses: list[FakeResponse | Exception],
        *,
        sleeps: list[float] | None = None,
    ) -> tuple[MordeniotClient, FakeSession]:
        session = FakeSession(responses)
        sleep_values = sleeps if sleeps is not None else []
        client = MordeniotClient(
            account="account",
            password="secret",
            session=session,
            now=lambda: NOW,
            sleeper=sleep_values.append,
        )
        return client, session

    def test_login_uses_multipart_and_history_uses_bearer(self) -> None:
        client, session = self.build_client(
            [
                FakeResponse(200, token_payload()),
                FakeResponse(200, {"code": 200, "data": {}}),
            ]
        )
        start = datetime(2026, 7, 30, 10, 0, tzinfo=timezone.utc)
        end = datetime(2026, 7, 30, 10, 10, tzinfo=timezone.utc)

        payload = client.get_history(1001, start, end, page=1)

        self.assertEqual(200, payload["code"])
        self.assertIn("files", session.calls[0])
        self.assertNotIn("files", session.calls[1])
        self.assertEqual(
            "Bearer test-token", session.calls[1]["headers"]["Authorization"]
        )
        self.assertTrue(session.calls[0]["url"].endswith("/login/account_login"))
        self.assertTrue(session.calls[1]["url"].endswith("/history/list"))
        self.assertEqual(1001, session.calls[1]["params"]["id"])

    def test_valid_token_is_reused(self) -> None:
        client, session = self.build_client(
            [
                FakeResponse(200, token_payload()),
                FakeResponse(200, {"code": 200, "data": {}}),
                FakeResponse(200, {"code": 200, "data": {}}),
            ]
        )

        client.get_realtime(1001)
        client.get_realtime(1001)

        self.assertEqual(3, len(session.calls))
        self.assertEqual(1, sum("account_login" in call["url"] for call in session.calls))

    def test_token_near_expiry_is_refreshed_before_next_request(self) -> None:
        client, session = self.build_client(
            [
                FakeResponse(200, token_payload("short", minutes=4)),
                FakeResponse(200, {"code": 200, "data": {}}),
                FakeResponse(200, token_payload("fresh", minutes=60)),
                FakeResponse(200, {"code": 200, "data": {}}),
            ]
        )

        client.get_realtime(1001)
        client.get_realtime(1001)

        self.assertEqual(2, sum("account_login" in call["url"] for call in session.calls))
        self.assertEqual("Bearer fresh", session.calls[-1]["headers"]["Authorization"])

    def test_http_401_refreshes_once_and_retries_original_get(self) -> None:
        client, session = self.build_client(
            [
                FakeResponse(200, token_payload("old")),
                FakeResponse(401, {"code": 401}),
                FakeResponse(200, token_payload("new")),
                FakeResponse(200, {"code": 200, "data": {"ok": True}}),
            ]
        )

        result = client.get_realtime(1001)

        self.assertTrue(result["data"]["ok"])
        self.assertEqual(4, len(session.calls))
        self.assertEqual("Bearer new", session.calls[-1]["headers"]["Authorization"])

    def test_429_uses_retry_after_and_then_succeeds(self) -> None:
        sleeps: list[float] = []
        client, session = self.build_client(
            [
                FakeResponse(200, token_payload()),
                FakeResponse(429, {"code": 429}, {"Retry-After": "3"}),
                FakeResponse(200, {"code": 200, "data": {}}),
            ],
            sleeps=sleeps,
        )

        client.list_hosts()

        self.assertEqual([3.0], sleeps)
        self.assertTrue(session.calls[-1]["url"].endswith("/device/all_list"))

    def test_network_error_is_retried_at_most_three_attempts(self) -> None:
        sleeps: list[float] = []
        client, session = self.build_client(
            [
                FakeResponse(200, token_payload()),
                requests.Timeout("private response body must not appear"),
                requests.Timeout("private response body must not appear"),
                requests.Timeout("private response body must not appear"),
            ],
            sleeps=sleeps,
        )

        with self.assertRaises(VendorApiError) as raised:
            client.get_realtime(1001)

        self.assertEqual("network_error", raised.exception.category)
        self.assertTrue(raised.exception.retryable)
        self.assertEqual([1.0, 2.0], sleeps)
        self.assertNotIn("private response", str(raised.exception))

    def test_non_json_response_is_classified_without_body(self) -> None:
        client, _ = self.build_client(
            [FakeResponse(200, token_payload()), FakeResponse(200, None)]
        )

        with self.assertRaises(VendorApiError) as raised:
            client.get_realtime(1001)

        self.assertEqual("invalid_json", raised.exception.category)
        self.assertEqual("invalid_json", str(raised.exception))

    def test_history_rejects_invalid_range_before_network_access(self) -> None:
        client, session = self.build_client([])
        start = datetime(2026, 7, 30, tzinfo=timezone.utc)

        with self.assertRaisesRegex(ValueError, "开始时间必须早于结束时间"):
            client.get_history(1001, start, start)

        self.assertEqual([], session.calls)

    def test_close_releases_the_http_session(self) -> None:
        client, session = self.build_client([])

        client.close()

        self.assertTrue(session.closed)

    def test_concurrent_401_responses_share_one_token_refresh(self) -> None:
        session = ConcurrentAuthSession()
        client = MordeniotClient(
            account="account",
            password="secret",
            session=session,
            now=lambda: NOW,
            sleeper=lambda _: None,
        )
        client._token = VendorToken("old-token", NOW + timedelta(hours=1))

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: client.get_realtime(1001), range(2)))

        self.assertEqual([True, True], [item["data"]["ok"] for item in results])
        self.assertEqual(1, session.login_calls)


if __name__ == "__main__":
    unittest.main()
