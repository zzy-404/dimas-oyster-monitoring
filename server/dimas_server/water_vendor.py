"""水质开放平台的只读客户端与令牌生命周期管理。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import threading
import time
from typing import Any, Callable, Mapping
from zoneinfo import ZoneInfo

import requests


SHANGHAI = ZoneInfo("Asia/Shanghai")
LOGIN_PATH = "/openapi/v2/login/account_login"
HOSTS_PATH = "/openapi/v2/device/all_list"
REALTIME_PATH = "/openapi/v2/real_time/info"
HISTORY_PATH = "/openapi/v2/history/list"


class VendorApiError(RuntimeError):
    """不携带响应正文或凭据的厂商接口错误。"""

    def __init__(
        self,
        category: str,
        *,
        retryable: bool,
        http_status: int | None = None,
        business_code: int | None = None,
    ) -> None:
        super().__init__(category)
        self.category = category
        self.retryable = retryable
        self.http_status = http_status
        self.business_code = business_code


@dataclass(frozen=True, slots=True)
class VendorToken:
    value: str
    expires_at: datetime


class MordeniotClient:
    """只开放登录、设备列表、实时数据和历史数据四个只读操作。"""

    def __init__(
        self,
        account: str,
        password: str,
        *,
        base_url: str = "https://userapi.mordeniot.com",
        timeout_seconds: float = 20.0,
        session: requests.Session | None = None,
        now: Callable[[], datetime] | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        if not account or not password:
            raise ValueError("开放平台账号和密码不能为空")
        if timeout_seconds <= 0:
            raise ValueError("请求超时必须大于0")
        self._account = account
        self._password = password
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._session = session or requests.Session()
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._sleep = sleeper
        self._token: VendorToken | None = None
        self._token_lock = threading.Lock()

    def _request_with_transport_retry(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> Any:
        url = f"{self._base_url}{path}"
        for attempt in range(3):
            try:
                response = self._session.request(
                    method,
                    url,
                    timeout=self._timeout_seconds,
                    **kwargs,
                )
            except requests.RequestException as exc:
                if attempt == 2:
                    raise VendorApiError(
                        "network_error", retryable=True
                    ) from None
                self._sleep(float(attempt + 1))
                continue

            if response.status_code == 429:
                if attempt == 2:
                    raise VendorApiError(
                        "rate_limited",
                        retryable=True,
                        http_status=429,
                    )
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = float(retry_after) if retry_after is not None else float(attempt + 1)
                except (TypeError, ValueError):
                    delay = float(attempt + 1)
                self._sleep(max(0.0, delay))
                continue

            if 500 <= response.status_code <= 599:
                if attempt == 2:
                    raise VendorApiError(
                        "server_error",
                        retryable=True,
                        http_status=response.status_code,
                    )
                self._sleep(float(attempt + 1))
                continue
            return response

        raise AssertionError("不可达的请求重试状态")

    @staticmethod
    def _json_object(response: Any) -> dict[str, Any]:
        try:
            payload = response.json()
        except (TypeError, ValueError):
            raise VendorApiError(
                "invalid_json",
                retryable=False,
                http_status=response.status_code,
            ) from None
        if not isinstance(payload, Mapping):
            raise VendorApiError(
                "invalid_json",
                retryable=False,
                http_status=response.status_code,
            )
        return dict(payload)

    @staticmethod
    def _business_code(payload: Mapping[str, Any]) -> int | None:
        value = payload.get("code")
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    def _login(self) -> VendorToken:
        files = {
            "account": (None, self._account),
            "password": (None, self._password),
        }
        response = self._request_with_transport_retry(
            "POST", LOGIN_PATH, files=files
        )
        if response.status_code != 200:
            raise VendorApiError(
                "auth_failed",
                retryable=False,
                http_status=response.status_code,
            )
        payload = self._json_object(response)
        business_code = self._business_code(payload)
        if business_code != 200:
            raise VendorApiError(
                "auth_failed",
                retryable=False,
                http_status=response.status_code,
                business_code=business_code,
            )
        data = payload.get("data")
        if not isinstance(data, Mapping):
            raise VendorApiError("auth_payload_invalid", retryable=False)
        token_value = data.get("token")
        expire_time = data.get("expire_time")
        if not isinstance(token_value, str) or not token_value:
            raise VendorApiError("auth_payload_invalid", retryable=False)
        if (
            isinstance(expire_time, bool)
            or not isinstance(expire_time, (int, float))
        ):
            raise VendorApiError("auth_payload_invalid", retryable=False)
        try:
            expires_at = datetime.fromtimestamp(float(expire_time), timezone.utc)
        except (OverflowError, OSError, ValueError):
            raise VendorApiError("auth_payload_invalid", retryable=False) from None
        if expires_at <= self._now().astimezone(timezone.utc):
            raise VendorApiError("auth_payload_invalid", retryable=False)
        return VendorToken(token_value, expires_at)

    def _ensure_token(self) -> VendorToken:
        now = self._now()
        if now.tzinfo is None:
            raise ValueError("当前时间必须带时区")
        now_utc = now.astimezone(timezone.utc)
        token = self._token
        if (
            token is not None
            and token.expires_at > now_utc + timedelta(minutes=5)
        ):
            return token

        with self._token_lock:
            token = self._token
            if (
                token is not None
                and token.expires_at > now_utc + timedelta(minutes=5)
            ):
                return token
            self._token = self._login()
            return self._token

    def _refresh_after_auth_failure(self, failed_token: VendorToken) -> VendorToken:
        now = self._now()
        if now.tzinfo is None:
            raise ValueError("当前时间必须带时区")
        now_utc = now.astimezone(timezone.utc)
        with self._token_lock:
            current = self._token
            if (
                current is not None
                and current.value != failed_token.value
                and current.expires_at > now_utc
            ):
                return current
            self._token = self._login()
            return self._token

    def _authorized_get(
        self,
        path: str,
        *,
        params: Mapping[str, Any],
    ) -> dict[str, Any]:
        token = self._ensure_token()
        refreshed = False
        while True:
            response = self._request_with_transport_retry(
                "GET",
                path,
                params=dict(params),
                headers={"Authorization": f"Bearer {token.value}"},
            )
            if response.status_code == 401:
                if refreshed:
                    raise VendorApiError(
                        "auth_failed", retryable=False, http_status=401
                    )
                token = self._refresh_after_auth_failure(token)
                refreshed = True
                continue
            if response.status_code != 200:
                raise VendorApiError(
                    "http_error",
                    retryable=False,
                    http_status=response.status_code,
                )

            payload = self._json_object(response)
            business_code = self._business_code(payload)
            if business_code in {401, 403}:
                if refreshed:
                    raise VendorApiError(
                        "auth_failed",
                        retryable=False,
                        http_status=response.status_code,
                        business_code=business_code,
                    )
                token = self._refresh_after_auth_failure(token)
                refreshed = True
                continue
            if business_code != 200:
                raise VendorApiError(
                    "business_error",
                    retryable=False,
                    http_status=response.status_code,
                    business_code=business_code,
                )
            return payload

    @staticmethod
    def _validate_page(page: int, per_page: int) -> None:
        if isinstance(page, bool) or not isinstance(page, int) or page <= 0:
            raise ValueError("页码必须是正整数")
        if (
            isinstance(per_page, bool)
            or not isinstance(per_page, int)
            or not 1 <= per_page <= 100
        ):
            raise ValueError("每页条数必须在1至100之间")

    @staticmethod
    def _validate_host_id(host_id: int) -> None:
        if (
            isinstance(host_id, bool)
            or not isinstance(host_id, int)
            or host_id <= 0
        ):
            raise ValueError("主机编号必须是正整数")

    def list_hosts(
        self, *, page: int = 1, per_page: int = 100
    ) -> dict[str, Any]:
        self._validate_page(page, per_page)
        return self._authorized_get(
            HOSTS_PATH,
            params={"agent_id": "", "per_page": per_page, "page": page},
        )

    def get_realtime(self, host_id: int) -> dict[str, Any]:
        self._validate_host_id(host_id)
        return self._authorized_get(REALTIME_PATH, params={"id": host_id})

    def get_history(
        self,
        host_id: int,
        start_local: datetime,
        end_local: datetime,
        *,
        page: int = 1,
        per_page: int = 100,
    ) -> dict[str, Any]:
        self._validate_host_id(host_id)
        self._validate_page(page, per_page)
        if start_local.tzinfo is None or end_local.tzinfo is None:
            raise ValueError("历史查询时间必须带时区")
        if start_local >= end_local:
            raise ValueError("开始时间必须早于结束时间")
        return self._authorized_get(
            HISTORY_PATH,
            params={
                "id": host_id,
                "page": page,
                "per_page": per_page,
                "start_time": start_local.astimezone(SHANGHAI).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                "end_time": end_local.astimezone(SHANGHAI).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
            },
        )

    def close(self) -> None:
        """释放底层 HTTP 会话。"""

        self._session.close()
