from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import unittest

from server.dimas_server.live_scheduler import (
    LiveAnalysisScheduler,
    SchedulerAttempt,
)


UTC = timezone.utc


class LiveAnalysisSchedulerTests(unittest.TestCase):
    def test_tick_records_successful_automatic_analysis(self) -> None:
        now = datetime(2026, 8, 2, 5, 0, tzinfo=UTC)
        scheduler = LiveAnalysisScheduler(
            lambda: SchedulerAttempt(
                state="succeeded",
                window_id="run_001:tank01:20260802T045000Z",
                reused=False,
            ),
            interval_seconds=600,
            clock=lambda: now,
        )

        scheduler.tick()

        snapshot = scheduler.snapshot()
        self.assertTrue(snapshot["enabled"])
        self.assertEqual("succeeded", snapshot["state"])
        self.assertEqual("run_001:tank01:20260802T045000Z", snapshot["last_window_id"])
        self.assertEqual(600, snapshot["interval_seconds"])
        self.assertFalse(snapshot["last_reused"])

    def test_tick_records_waiting_without_treating_missing_live_data_as_error(self) -> None:
        now = datetime(2026, 8, 2, 5, 0, tzinfo=UTC)
        scheduler = LiveAnalysisScheduler(
            lambda: SchedulerAttempt(
                state="waiting",
                error_category="heart_data_not_ready",
            ),
            interval_seconds=600,
            clock=lambda: now,
        )

        scheduler.tick()

        snapshot = scheduler.snapshot()
        self.assertEqual("waiting", snapshot["state"])
        self.assertEqual("heart_data_not_ready", snapshot["last_error_category"])
        self.assertIsNone(snapshot["last_success_at"])

    def test_disabled_scheduler_does_not_run_callback(self) -> None:
        calls = 0

        def runner() -> SchedulerAttempt:
            nonlocal calls
            calls += 1
            return SchedulerAttempt(state="succeeded")

        scheduler = LiveAnalysisScheduler(
            runner,
            interval_seconds=600,
            enabled=False,
        )

        scheduler.tick()

        self.assertEqual(0, calls)
        self.assertEqual("disabled", scheduler.snapshot()["state"])

    def test_run_executes_initial_tick_and_stops_cleanly(self) -> None:
        calls = 0

        def runner() -> SchedulerAttempt:
            nonlocal calls
            calls += 1
            return SchedulerAttempt(state="waiting", error_category="live_window_not_found")

        scheduler = LiveAnalysisScheduler(runner, interval_seconds=600)

        async def scenario() -> None:
            task = asyncio.create_task(scheduler.run())
            for _ in range(20):
                if calls:
                    break
                await asyncio.sleep(0)
            await scheduler.stop()
            await task

        asyncio.run(scenario())

        self.assertEqual(1, calls)
        self.assertEqual("waiting", scheduler.snapshot()["state"])


if __name__ == "__main__":
    unittest.main()
