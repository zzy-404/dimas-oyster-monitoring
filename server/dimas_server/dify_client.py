"""Dify B6 工作流服务 API 的最小安全客户端。"""

from __future__ import annotations

import json
import time
from typing import Any, Callable, Mapping

import requests

from .result_contract import ResultContractValidator, ResultValidationError


class DifyWorkflowError(RuntimeError):
    def __init__(
        self,
        category: str,
        *,
        retryable: bool,
        http_status: int | None = None,
    ) -> None:
        super().__init__(category)
        self.category = category
        self.retryable = retryable
        self.http_status = http_status


class DifyWorkflowClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "http://127.0.0.1/v1",
        timeout_seconds: float = 180.0,
        session: requests.Session | None = None,
        validator: ResultContractValidator | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_key:
            raise ValueError("Dify API密钥不能为空")
        if timeout_seconds <= 0:
            raise ValueError("Dify请求超时必须大于0")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._session = session or requests.Session()
        self._validator = validator or ResultContractValidator()
        self._sleep = sleeper

    def _post(self, body: dict[str, Any]) -> Any:
        url = f"{self._base_url}/workflows/run"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        for attempt in range(2):
            try:
                return self._session.request(
                    "POST",
                    url,
                    headers=headers,
                    json=body,
                    timeout=(10.0, self._timeout_seconds),
                )
            except requests.ReadTimeout:
                raise DifyWorkflowError("read_timeout", retryable=True) from None
            except requests.ConnectionError:
                if attempt == 1:
                    raise DifyWorkflowError(
                        "connection_error", retryable=True
                    ) from None
                self._sleep(1.0)
            except requests.RequestException:
                raise DifyWorkflowError("request_error", retryable=False) from None
        raise AssertionError("不可达的Dify请求状态")

    def run_workflow(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        window_id = payload.get("window_id")
        if not isinstance(window_id, str) or not window_id:
            raise ValueError("Dify输入必须包含window_id")
        compact_payload = json.dumps(
            dict(payload),
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        response = self._post(
            {
                "inputs": {"window_payload": compact_payload},
                "response_mode": "blocking",
                "user": "dimas-dashboard",
            }
        )
        if response.status_code != 200:
            raise DifyWorkflowError(
                "http_error",
                retryable=response.status_code >= 500,
                http_status=response.status_code,
            )
        try:
            response_payload = response.json()
        except (TypeError, ValueError):
            raise DifyWorkflowError(
                "invalid_response_json", retryable=False, http_status=200
            ) from None
        if not isinstance(response_payload, Mapping):
            raise DifyWorkflowError("invalid_response_json", retryable=False)
        data = response_payload.get("data")
        if not isinstance(data, Mapping):
            raise DifyWorkflowError("workflow_failed", retryable=False)
        if data.get("status") != "succeeded":
            raise DifyWorkflowError("workflow_failed", retryable=False)
        outputs = data.get("outputs")
        if not isinstance(outputs, Mapping) or "result_json" not in outputs:
            raise DifyWorkflowError("result_missing", retryable=False)
        try:
            return self._validator.validate(outputs["result_json"], window_id)
        except ResultValidationError as exc:
            raise DifyWorkflowError(exc.category, retryable=False) from None

    def close(self) -> None:
        self._session.close()
