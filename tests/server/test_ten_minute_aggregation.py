from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
import unittest

from server.dimas_server.aggregation import (
    AggregationError,
    AlignmentPolicy,
    aggregate_ten_minutes,
    align_minute,
)
from server.dimas_server.contracts import parse_heart_record, parse_water_record
from server.dimas_server.simulator import generate_heart_payload, generate_water_payload


class TenMinuteAggregationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.start = datetime(2026, 7, 27, 0, 0, tzinfo=timezone.utc)
        self.policy = AlignmentPolicy()

    def build_frame(
        self,
        index: int,
        *,
        temperature: float | None = None,
        include_water: bool = True,
        missing_oysters: tuple[int, ...] = (),
    ):
        minute_start = self.start + timedelta(minutes=index)
        water_records = []
        if include_water:
            water_payload = generate_water_payload(minute_start, index + 1)
            if temperature is not None:
                water_payload["measurements"]["temperature_c"] = temperature
            water_records = [parse_water_record(water_payload)]

        heart_payload = generate_heart_payload(minute_start, index + 1)
        if missing_oysters:
            for oyster_number in missing_oysters:
                heart_payload["channels"][oyster_number - 1].update(
                    {
                        "bpm": None,
                        "signal_quality": None,
                        "status": "missing",
                        "flags": ["channel_missing"],
                    }
                )
            heart_payload["quality"]["flags"] = ["partial_channels"]
        return align_minute(
            "simulation_001",
            "tank01",
            minute_start,
            water_records,
            [parse_heart_record(heart_payload)],
            minute_start + timedelta(minutes=3),
            self.policy,
        )

    def test_requires_aligned_start_and_ten_contiguous_frames(self) -> None:
        frames = [self.build_frame(index) for index in range(10)]

        with self.assertRaisesRegex(AggregationError, "整十分钟"):
            aggregate_ten_minutes(frames, self.start + timedelta(minutes=1))
        with self.assertRaisesRegex(AggregationError, "十个"):
            aggregate_ten_minutes(frames[:9], self.start)
        broken = frames.copy()
        broken[5] = frames[4]
        with self.assertRaisesRegex(AggregationError, "不连续"):
            aggregate_ten_minutes(broken, self.start)

    def test_complete_window_uses_population_statistics_and_actual_positions(self) -> None:
        frames = [
            self.build_frame(index, temperature=float(index))
            for index in range(10)
        ]

        aggregate = aggregate_ten_minutes(frames, self.start).to_dict()

        temperature = aggregate["water_quality"]["temperature_c"]
        self.assertEqual(4.5, temperature["mean"])
        self.assertEqual(0.0, temperature["min"])
        self.assertEqual(9.0, temperature["max"])
        self.assertAlmostEqual(math.sqrt(8.25), temperature["std"], places=6)
        self.assertEqual(1.0, temperature["slope_per_min"])
        self.assertEqual(10, temperature["valid_count"])
        self.assertEqual("good", temperature["quality_flag"])
        self.assertIsNone(temperature["baseline_robust_z"])
        self.assertEqual("unknown", temperature["change_flag"])
        self.assertTrue(aggregate["data_quality"]["window_valid"])

    def test_slope_keeps_original_minute_positions_when_middle_values_are_missing(self) -> None:
        frames = []
        for index in range(10):
            frames.append(
                self.build_frame(
                    index,
                    temperature=float(index),
                    include_water=index in {0, 9},
                )
            )

        aggregate = aggregate_ten_minutes(frames, self.start).to_dict()
        temperature = aggregate["water_quality"]["temperature_c"]

        self.assertEqual(2, temperature["valid_count"])
        self.assertEqual(0.8, temperature["missing_rate"])
        self.assertEqual(1.0, temperature["slope_per_min"])
        self.assertEqual("poor", temperature["quality_flag"])
        self.assertFalse(aggregate["data_quality"]["water_quality_valid"])
        self.assertFalse(aggregate["data_quality"]["window_valid"])

    def test_missing_channels_reduce_valid_oysters_without_becoming_abnormal(self) -> None:
        frames = [
            self.build_frame(index, missing_oysters=(6, 7, 8))
            for index in range(10)
        ]

        aggregate = aggregate_ten_minutes(frames, self.start).to_dict()
        heart = aggregate["heart_rate"]

        self.assertEqual(5, heart["valid_oyster_count"])
        self.assertFalse(heart["baseline_ready"])
        self.assertEqual(0, heart["abnormal_oyster_count"])
        self.assertEqual(0.0, heart["abnormal_ratio"])
        self.assertEqual("unknown", heart["group_direction"])
        self.assertTrue(
            all(
                individual["baseline_bpm"] is None
                and individual["robust_z"] is None
                and individual["direction"] == "unknown"
                and individual["abnormal"] is False
                for individual in heart["individuals"]
            )
        )
        self.assertFalse(aggregate["data_quality"]["heart_rate_valid"])
        self.assertIn(
            "heart_rate_channels_below_minimum",
            aggregate["data_quality"]["flags"],
        )


if __name__ == "__main__":
    unittest.main()
