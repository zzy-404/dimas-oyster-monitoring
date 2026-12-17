from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest

from server.dimas_server.context import build_history_60m


ROOT = Path(__file__).resolve().parents[2]


class HistoryContextTests(unittest.TestCase):
    def setUp(self) -> None:
        self.current_start = datetime(2026, 7, 27, 2, 0, tzinfo=timezone.utc)
        self.template = json.loads(
            (ROOT / "tests" / "fixtures" / "dimas_window_v2_normal.json").read_text(
                encoding="utf-8"
            )
        )

    def make_payload(
        self,
        slot_index: int,
        *,
        window_valid: bool = True,
        do_mean: float = 6.8,
    ) -> dict:
        payload = copy.deepcopy(self.template)
        start = self.current_start - timedelta(minutes=60) + timedelta(
            minutes=10 * slot_index
        )
        end = start + timedelta(minutes=10)
        token = start.strftime("%Y%m%dT%H%M%SZ")
        payload.update(
            {
                "window_id": f"formal_30d_01:tank01:{token}",
                "run_id": "formal_30d_01",
                "tank_id": "tank01",
                "generated_at": end.isoformat().replace("+00:00", "Z"),
            }
        )
        payload["window"]["window_start"] = start.isoformat().replace("+00:00", "Z")
        payload["window"]["window_end"] = end.isoformat().replace("+00:00", "Z")
        payload["water_quality"]["dissolved_oxygen_mg_l"]["mean"] = do_mean
        payload["data_quality"]["window_valid"] = window_valid
        return payload

    def set_group_state(
        self,
        payload: dict,
        *,
        abnormal_oysters: tuple[int, ...],
        direction: str,
    ) -> None:
        abnormal_ids = {f"O{number:02d}" for number in abnormal_oysters}
        for individual in payload["heart_rate"]["individuals"]:
            is_abnormal = individual["oyster_id"] in abnormal_ids
            individual["abnormal"] = is_abnormal
            individual["direction"] = direction if is_abnormal else "stable"
            individual["robust_z"] = 3.5 if is_abnormal and direction == "elevated" else -3.5 if is_abnormal else 0.0
        count = len(abnormal_ids)
        payload["heart_rate"]["abnormal_oyster_count"] = count
        payload["heart_rate"]["abnormal_ratio"] = count / 8
        payload["heart_rate"]["group_direction"] = direction if count else "stable"
        payload["heart_rate"]["median_robust_z"] = 0.2 if count < 4 else 3.5

    def test_six_slots_exclude_current_and_future_and_preserve_missing_position(self) -> None:
        payloads = [self.make_payload(index) for index in range(6)]
        del payloads[2]
        current = self.make_payload(6, do_mean=99.0)
        future = self.make_payload(7, do_mean=100.0)

        history = build_history_60m(
            [future, *reversed(payloads), current],
            self.current_start,
            "formal_30d_01",
            "tank01",
        )

        self.assertEqual("2026-07-27T01:00:00Z", history["history_start"])
        self.assertEqual("2026-07-27T02:00:00Z", history["history_end"])
        self.assertEqual(6, len(history["window_ids"]))
        self.assertIsNone(history["window_ids"][2])
        self.assertEqual(5, history["valid_window_count"])
        self.assertAlmostEqual(5 / 6, history["coverage_ratio"], places=6)
        self.assertTrue(history["history_ready"])
        do_means = history["water_quality"]["dissolved_oxygen_mg_l"]["window_means"]
        self.assertNotIn(99.0, do_means)
        self.assertNotIn(100.0, do_means)
        self.assertIn("history_window_missing", history["data_quality"]["aggregated_flags"])

    def test_water_patterns_use_actual_six_slot_time_axis(self) -> None:
        falling = [
            self.make_payload(index, do_mean=7.0 - 0.2 * index)
            for index in range(6)
        ]

        falling_history = build_history_60m(
            falling,
            self.current_start,
            "formal_30d_01",
            "tank01",
        )

        do_history = falling_history["water_quality"]["dissolved_oxygen_mg_l"]
        self.assertAlmostEqual(-1.2, do_history["slope_per_hour"], places=6)
        self.assertEqual("progressive_fall", do_history["temporal_pattern"])

        shifted = [self.make_payload(index, do_mean=6.8) for index in range(6)]
        shifted[-2]["water_quality"]["dissolved_oxygen_mg_l"]["change_flag"] = "shift"
        shifted[-1]["water_quality"]["dissolved_oxygen_mg_l"]["change_flag"] = "shift"
        shifted_history = build_history_60m(
            shifted,
            self.current_start,
            "formal_30d_01",
            "tank01",
        )
        shifted_do = shifted_history["water_quality"]["dissolved_oxygen_mg_l"]
        self.assertEqual(2, shifted_do["consecutive_shift_windows"])
        self.assertEqual("persistent_shift", shifted_do["temporal_pattern"])

        variable_values = [6.8, 7.1, 6.7, 7.0, 6.6, 6.9]
        variable = [
            self.make_payload(index, do_mean=value)
            for index, value in enumerate(variable_values)
        ]
        variable_history = build_history_60m(
            variable,
            self.current_start,
            "formal_30d_01",
            "tank01",
        )
        self.assertEqual(
            "variable",
            variable_history["water_quality"]["dissolved_oxygen_mg_l"]["temporal_pattern"],
        )

    def test_history_below_five_valid_windows_is_explicitly_insufficient(self) -> None:
        payloads = [self.make_payload(index) for index in range(4)]

        history = build_history_60m(
            payloads,
            self.current_start,
            "formal_30d_01",
            "tank01",
        )

        self.assertFalse(history["history_ready"])
        self.assertEqual(4, history["valid_window_count"])
        self.assertEqual(
            "insufficient_history",
            history["water_quality"]["temperature_c"]["temporal_pattern"],
        )
        self.assertEqual(
            "insufficient_history", history["heart_rate"]["temporal_pattern"]
        )
        self.assertIn("history_low_coverage", history["data_quality"]["aggregated_flags"])

    def test_heart_patterns_track_persistence_and_recovery(self) -> None:
        persistent = [self.make_payload(index) for index in range(6)]
        for payload in persistent[-3:]:
            self.set_group_state(
                payload, abnormal_oysters=(1, 2), direction="elevated"
            )

        persistent_history = build_history_60m(
            persistent,
            self.current_start,
            "formal_30d_01",
            "tank01",
        )

        self.assertEqual("persistent_elevated", persistent_history["heart_rate"]["temporal_pattern"])
        self.assertEqual(3, persistent_history["heart_rate"]["consecutive_abnormal_windows"])
        o01 = persistent_history["heart_rate"]["individuals"][0]
        self.assertEqual("persistent_elevated", o01["temporal_pattern"])
        self.assertEqual(3, o01["consecutive_abnormal_windows"])

        recovering = [self.make_payload(index) for index in range(6)]
        for payload in recovering[-3:-1]:
            self.set_group_state(
                payload, abnormal_oysters=(1, 2), direction="elevated"
            )
        self.set_group_state(recovering[-1], abnormal_oysters=(), direction="stable")
        recovering_history = build_history_60m(
            recovering,
            self.current_start,
            "formal_30d_01",
            "tank01",
        )
        self.assertEqual("recovering", recovering_history["heart_rate"]["temporal_pattern"])
        self.assertEqual(0, recovering_history["heart_rate"]["consecutive_abnormal_windows"])
        self.assertEqual("recovering", recovering_history["heart_rate"]["individuals"][0]["temporal_pattern"])


if __name__ == "__main__":
    unittest.main()
