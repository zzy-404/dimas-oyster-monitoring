from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.aggregation import aggregate_ten_minutes, align_minute
from server.dimas_server.contracts import parse_heart_record, parse_water_record
from server.dimas_server.database import DimasDatabase, RecordConflictError
from server.dimas_server.simulator import generate_minute_payloads


class DerivedDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = DimasDatabase(Path(self.temp_dir.name) / "derived.sqlite3")
        self.database.initialize()
        self.start = datetime(2026, 7, 27, 0, 0, tzinfo=timezone.utc)

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def ingest_minutes(self, minute_count: int = 10) -> None:
        for water_payload, heart_payload in generate_minute_payloads(
            self.start,
            minute_count,
        ):
            self.database.ingest_water(parse_water_record(water_payload))
            self.database.ingest_heart(parse_heart_record(heart_payload))

    def build_frame(self, index: int):
        minute_start = self.start + timedelta(minutes=index)
        minute_end = minute_start + timedelta(minutes=1)
        water = self.database.fetch_water_records(
            "simulation_001",
            "tank01",
            minute_start,
            minute_end,
            received_by=minute_start + timedelta(minutes=3),
        )
        heart = self.database.fetch_heart_records(
            "simulation_001",
            "tank01",
            minute_start,
            minute_end,
            received_by=minute_start + timedelta(minutes=3),
        )
        return align_minute(
            "simulation_001",
            "tank01",
            minute_start,
            water,
            heart,
            minute_start + timedelta(minutes=3),
        )

    def test_initialize_adds_derived_tables_and_schema_version(self) -> None:
        objects = self.database.list_schema_objects()

        self.assertTrue(
            {
                "minute_frames",
                "minute_heart_observations",
                "ten_minute_windows",
            }
            <= objects["tables"]
        )
        self.assertIn("idx_minute_run_start", objects["indexes"])
        self.assertIn("idx_window_run_start", objects["indexes"])
        self.assertEqual(5, self.database.get_schema_version())

    def test_fetch_raw_records_uses_observed_interval_and_received_cutoff(self) -> None:
        self.ingest_minutes(2)

        first_end = self.start + timedelta(minutes=1)
        water = self.database.fetch_water_records(
            "simulation_001",
            "tank01",
            self.start,
            first_end,
            received_by=self.start + timedelta(minutes=3),
        )
        heart_before_arrival = self.database.fetch_heart_records(
            "simulation_001",
            "tank01",
            self.start,
            first_end,
            received_by=self.start + timedelta(seconds=30),
        )

        self.assertEqual(1, len(water))
        self.assertEqual([], heart_before_arrival)

    def test_fractional_seconds_do_not_cross_observed_or_received_boundaries(self) -> None:
        inside_payload, _ = next(generate_minute_payloads(self.start, 1))
        inside_payload["record_id"] = "water-fractional-inside"
        inside_payload["observed_at"] = "2026-07-27T00:00:00.500000Z"
        inside_payload["received_at"] = "2026-07-27T00:00:01.500000Z"
        boundary_payload, _ = next(generate_minute_payloads(self.start, 1))
        boundary_payload["record_id"] = "water-fractional-next-minute"
        boundary_payload["observed_at"] = "2026-07-27T00:01:00.500000Z"
        boundary_payload["received_at"] = "2026-07-27T00:01:01.500000Z"
        self.database.ingest_water(parse_water_record(inside_payload))
        self.database.ingest_water(parse_water_record(boundary_payload))

        first_minute = self.database.fetch_water_records(
            "simulation_001",
            "tank01",
            self.start,
            self.start + timedelta(minutes=1),
            received_by=self.start + timedelta(seconds=1),
        )
        after_fractional_receipt = self.database.fetch_water_records(
            "simulation_001",
            "tank01",
            self.start,
            self.start + timedelta(minutes=1),
            received_by=self.start + timedelta(seconds=2),
        )

        self.assertEqual([], first_minute)
        self.assertEqual(
            ["water-fractional-inside"],
            [record.record_id for record in after_fractional_receipt],
        )

    def test_minute_frame_and_eight_channels_are_written_transactionally(self) -> None:
        self.ingest_minutes(1)
        frame = self.build_frame(0)

        result = self.database.store_minute_frame(frame)

        self.assertEqual("inserted", result.status)
        self.assertEqual(
            {"minute_frames": 1, "minute_heart_observations": 8, "ten_minute_windows": 0},
            self.database.count_derived_rows(),
        )
        fetched = self.database.fetch_minute_frame(frame.minute_id)
        self.assertIsNotNone(fetched)
        self.assertEqual(frame.to_dict(), fetched.to_dict())

    def test_minute_frame_retry_is_idempotent_and_changed_content_conflicts(self) -> None:
        self.ingest_minutes(1)
        frame = self.build_frame(0)
        self.database.store_minute_frame(frame)

        duplicate = self.database.store_minute_frame(frame)
        changed = align_minute(
            frame.run_id,
            frame.tank_id,
            self.start,
            [],
            [],
            self.start + timedelta(minutes=3),
        )

        self.assertEqual("duplicate", duplicate.status)
        with self.assertRaisesRegex(RecordConflictError, frame.minute_id):
            self.database.store_minute_frame(changed)
        self.assertEqual(frame.to_dict(), self.database.fetch_minute_frame(frame.minute_id).to_dict())

    def test_ten_minute_window_is_idempotent_and_queryable(self) -> None:
        self.ingest_minutes(10)
        frames = []
        for index in range(10):
            frame = self.build_frame(index)
            self.database.store_minute_frame(frame)
            frames.append(frame)
        aggregate = aggregate_ten_minutes(frames, self.start)

        inserted = self.database.store_ten_minute_aggregate(aggregate)
        duplicate = self.database.store_ten_minute_aggregate(aggregate)

        self.assertEqual("inserted", inserted.status)
        self.assertEqual("duplicate", duplicate.status)
        self.assertEqual(
            {"minute_frames": 10, "minute_heart_observations": 80, "ten_minute_windows": 1},
            self.database.count_derived_rows(),
        )
        self.assertEqual(
            aggregate.to_dict(),
            self.database.fetch_ten_minute_aggregate(aggregate.window_id),
        )
        changed = replace(
            aggregate,
            data_quality={**aggregate.data_quality, "late_record_count": 99},
        )
        with self.assertRaisesRegex(RecordConflictError, aggregate.window_id):
            self.database.store_ten_minute_aggregate(changed)


if __name__ == "__main__":
    unittest.main()
