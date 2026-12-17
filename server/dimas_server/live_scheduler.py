"""真实监测模式的自动分析调度器。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Literal


SchedulerState = Literal[
    "idle", "running", "succeeded", "waiting", "failed", "disabled"
]


@dataclass(frozen=True, slots=True)
class SchedulerAttempt:
    """一次自动分析尝试的结果。"""

    state: SchedulerState
    window_id: str | None = None
    reused: bool | None = None
    error_category: str | None = None


class LiveAnalysisScheduler:
    """按固定间隔尝试运行真实监测分析。

    调度器只负责触发；是否已有完整窗口、心率是否达标、是否复用历史
    结果，仍由 DashboardService 的确定性逻辑判断。
    """

    def __init__(
        self,
        runner: Callable[[], SchedulerAttempt],
        *,
        interval_seconds: int,
        enabled: bool = True,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if interval_seconds <= 0:
            raise ValueError("自动分析间隔必须大于0")
        self._runner = runner
        self._interval_seconds = interval_seconds
        self._enabled = enabled
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._stop_event = asyncio.Event()
        self._state: SchedulerState = "idle" if enabled else "disabled"
        self._last_attempt_at: str | None = None
        self._last_success_at: str | None = None
        self._last_window_id: str | None = None
        self._last_error_category: str | None = None
        self._last_reused: bool | None = None
        self._running = False

    @staticmethod
    def _utc_text(value: datetime) -> str:
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    def tick(self) -> SchedulerAttempt:
        """立即尝试一次自动分析。"""

        if not self._enabled:
            self._state = "disabled"
            return SchedulerAttempt(state="disabled")
        if self._running:
            return SchedulerAttempt(state="running")

        self._running = True
        self._state = "running"
        self._last_attempt_at = self._utc_text(self._clock())
        try:
            attempt = self._runner()
        except Exception as exc:  # noqa: BLE001 - 调度层必须兜住后台异常
            self._state = "failed"
            self._last_error_category = exc.__class__.__name__
            self._last_reused = None
            return SchedulerAttempt(
                state="failed", error_category=self._last_error_category
            )
        finally:
            self._running = False

        self._state = attempt.state
        self._last_window_id = attempt.window_id
        self._last_reused = attempt.reused
        self._last_error_category = attempt.error_category
        if attempt.state == "succeeded":
            self._last_success_at = self._last_attempt_at
        return attempt

    async def run(self) -> None:
        """启动后台循环，进入后立即执行一次，然后按间隔重复。"""

        if not self._enabled:
            self._state = "disabled"
            return
        while not self._stop_event.is_set():
            await asyncio.to_thread(self.tick)
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(), timeout=self._interval_seconds
                )
            except TimeoutError:
                continue

    async def stop(self) -> None:
        self._stop_event.set()
        await asyncio.sleep(0)

    def snapshot(self) -> dict[str, object]:
        return {
            "enabled": self._enabled,
            "state": self._state,
            "interval_seconds": self._interval_seconds,
            "last_attempt_at": self._last_attempt_at,
            "last_success_at": self._last_success_at,
            "last_window_id": self._last_window_id,
            "last_error_category": self._last_error_category,
            "last_reused": self._last_reused,
        }
