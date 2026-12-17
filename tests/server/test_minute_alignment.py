from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import unittest

from server.dimas_server.aggregation import (
    AggregationError,
    AlignmentPolicy,
    align_minute,
)
from server.dimas_server.contracts import parse_heart_record, parse_water_record
from server.dimas_server.simulator import generate_heart_payload, generate_water_payload


class MinuteAlignmentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.start = datetime(2026, 7, 27, 0, 0, tzinfo=timezone.utc)
        self.policy = AlignmentPolicy(allowed_lateness_seconds=120)

    def finalize_at(self, extra_seconds: int = 0) -> datetime:
        return self.start + timedelta(minutes=3, seconds=extra_seconds)

    def normal_records(self):
        water = parse_water_record(generate_water_payload(self.start, 1))
        heart = parse_heart_record(generate_heart_payload(self.start, 1))
        return water, heart

    def test_requires_utc_aligned_minute_and_elapsed_grace_period(self) -> None:
        water, heart = self.normal_records()

        with self.assertRaisesRegex(AggregationError, "UTC"):
            align_minute(
                "simulation_001",
                "tank01",
                datetime(2026, 7, 27),
                [water],
                [heart],
                self.finalize_at(),
                self.policy,
            )
        with self.assertRaisesRegex(AggregationError, "整分钟"):
            align_minute(
                "simulation_001",
                "tank01",
                self.start + timedelta(seconds=1),
                [water],
                [heart],
                self.finalize_at(),
                self.policy,
            )
        with self.assertRaisesRegex(AggregationError, "宽限"):
            align_minute(
                "simulation_001",
                "tank01",
                self.start,
                [water],
                [heart],
                self.start + timedelta(minutes=2, seconds=59),
                self.policy,
            )

    def test_normal_sources_form_complete_minute_frame(self) -> None:
        water, heart = self.normal_records()

        frame = align_minute(
            "simulation_001",
            "tank01",
            self.start,
            [water],
            [heart],
            self.finalize_at(),
            self.policy,
        ).to_dict()

        self.assertEqual("dimas.minute.v1", frame["schema_version"])
        self.assertEqual("2026-07-27T00:00:00Z", frame["minute_start"])
        self.assertEqual("2026-07-27T00:01:00Z", frame["minute_end"])
        self.assertEqual("2026-07-27T00:03:00Z", frame["finalized_at"])
        self.assertEqual(1, frame["water_quality"]["source_count"])
        self.assertEqual(
            water.measurements.temperature_c,
            frame["water_quality"]["measurements"]["temperature_c"],
        )
        self.assertEqual(1, frame["heart_rate"]["source_count"])
        self.assertEqual(heart.record_id, frame["heart_rate"]["selected_record_id"])
        self.assertEqual(8, frame["heart_rate"]["valid_channel_count"])
        self.assertEqual([], frame["data_quality"]["flags"])
        self.assertEqual(
            120, frame["data_quality"]["allowed_lateness_seconds"]
        )

    def test_empty_minute_preserves_eight_missing_channels(self) -> None:
        frame = align_minute(
            "simulation_001",
            "tank01",
            self.start,
            [],
            [],
            self.finalize_at(),
            self.policy,
        ).to_dict()

        self.assertTrue(
            all(
                value is None
                for value in frame["water_quality"]["measurements"].values()
            )
        )
        self.assertEqual(8, len(frame["heart_rate"]["channels"]))
        self.assertTrue(
            all(
                channel["status"] == "missing"
                and channel["bpm"] is None
                and channel["signal_quality"] is None
                for channel in frame["heart_rate"]["channels"]
            )
        )
        self.assertEqual(
            [
                "timestamp_gap",
                "water_channel_missing",
                "heart_rate_channels_below_minimum",
            ],
            frame["data_quality"]["flags"],
        )

    def test_water_is_averaged_but_heart_prefers_closest_cycle(self) -> None:
        first_water_payload = generate_water_payload(self.start, 1)
        second_water_payload = generate_water_payload(
            self.start + timedelta(seconds=30), 2
        )
        first_water_payload["measurements"]["temperature_c"] = 24.0
        second_water_payload["measurements"]["temperature_c"] = 26.0
        first_water = parse_water_record(first_water_payload)
        second_water = parse_water_record(second_water_payload)

        first_heart_payload = generate_heart_payload(self.start, 1)
        first_heart_payload["channels"][7].update(
            {
                "bpm": None,
                "signal_quality": None,
                "status": "missing",
                "flags": ["channel_missing"],
            }
        )
        first_heart_payload["quality"]["flags"] = ["partial_channels"]
        later_heart_payload = generate_heart_payload(
            self.start + timedelta(seconds=30), 2
        )
        first_heart = parse_heart_record(first_heart_payload)
        later_heart = parse_heart_record(later_heart_payload)

        frame = align_minute(
            "simulation_001",
            "tank01",
            self.start,
            [second_water, first_water],
            [later_heart, first_heart],
            self.finalize_at(),
            self.policy,
        ).to_dict()

        self.assertEqual(25.0, frame["water_quality"]["measurements"]["temperature_c"])
        self.assertEqual(first_heart.record_id, frame["heart_rate"]["selected_record_id"])
        self.assertEqual(7, frame["heart_rate"]["valid_channel_count"])
        self.assertEqual(2, frame["data_quality"]["duplicate_record_count"])
        self.assertIn("duplicate_records", frame["data_quality"]["flags"])

    def test_late_clock_skew_and_low_quality_are_audited(self) -> None:
        water_payload = generate_water_payload(self.start, 1)
        water_payload["received_at"] = "2026-07-27T00:03:01Z"
        water_payload["quality"] = {
            "time_basis": "device",
            "clock_skew_seconds": 8.0,
            "flags": ["clock_skew"],
        }
        heart_payload = copy.deepcopy(generate_heart_payload(self.start, 1))
        heart_payload["channels"][0].update(
            {
                "signal_quality": 0.2,
                "status": "low_quality",
                "flags": ["signal_low_quality"],
            }
        )

        frame = align_minute(
            "simulation_001",
            "tank01",
            self.start,
            [parse_water_record(water_payload)],
            [parse_heart_record(heart_payload)],
            self.finalize_at(extra_seconds=2),
            self.policy,
        ).to_dict()

        self.assertEqual(1, frame["data_quality"]["late_record_count"])
        self.assertEqual(8.0, frame["data_quality"]["max_clock_skew_seconds"])
        self.assertEqual(7, frame["heart_rate"]["valid_channel_count"])
        self.assertEqual(
            ["clock_skew", "heart_rate_signal_poor"],
            frame["data_quality"]["flags"],
        )

    def test_record_received_after_finalization_is_counted_but_not_used(self) -> None:
        water_payload = generate_water_payload(self.start, 1)
        water_payload["received_at"] = "2026-07-27T00:03:01Z"
        water = parse_water_record(water_payload)
        _, heart = self.normal_records()

        frame = align_minute(
            "simulation_001",
            "tank01",
            self.start,
            [water],
            [heart],
            self.start + timedelta(minutes=3),
            self.policy,
        ).to_dict()

        self.assertEqual(1, frame["data_quality"]["late_record_count"])
        self.assertIsNone(
            frame["water_quality"]["measurements"]["temperature_c"]
        )
        self.assertIn("water_channel_missing", frame["data_quality"]["flags"])


if __name__ == "__main__":
    unittest.main()
