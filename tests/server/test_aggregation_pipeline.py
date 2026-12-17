from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.aggregation import AggregationError
from server.dimas_server.contracts import parse_heart_record, parse_water_record
from server.dimas_server.database import DimasDatabase
from server.dimas_server.pipeline import AggregationPipeline
from server.dimas_server.simulator import generate_minute_payloads


class AggregationPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = DimasDatabase(Path(self.temp_dir.name) / "pipeline.sqlite3")
        self.database.initialize()
        self.pipeline = AggregationPipeline(self.database)
        self.start = datetime(2026, 7, 27, 0, 0, tzinfo=timezone.utc)

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def ingest_ten_minutes(self) -> None:
        for water_payload, heart_payload in generate_minute_payloads(self.start, 10):
            self.database.ingest_water(parse_water_record(water_payload))
            self.database.ingest_heart(parse_heart_record(heart_payload))

    def test_minute_is_not_finalized_before_grace_period(self) -> None:
        self.ingest_ten_minutes()

        with self.assertRaisesRegex(AggregationError, "宽限"):
            self.pipeline.finalize_minute(
                "simulation_001",
                "tank01",
                self.start,
                self.start + timedelta(minutes=2, seconds=59),
            )

        self.assertEqual(0, self.database.count_derived_rows()["minute_frames"])

    def test_ten_minutes_flow_from_raw_records_to_persisted_aggregate(self) -> None:
        self.ingest_ten_minutes()

        minute_results = []
        for index in range(10):
            minute_start = self.start + timedelta(minutes=index)
            minute_results.append(
                self.pipeline.finalize_minute(
                    "simulation_001",
                    "tank01",
                    minute_start,
                    minute_start + timedelta(minutes=3),
                )
            )
        window_result = self.pipeline.finalize_ten_minute_window(
            "simulation_001",
            "tank01",
            self.start,
        )

        self.assertTrue(all(result.persistence.status == "inserted" for result in minute_results))
        self.assertEqual("inserted", window_result.persistence.status)
        self.assertEqual(10, len(window_result.aggregate.minute_ids))
        self.assertTrue(window_result.aggregate.data_quality["window_valid"])
        self.assertEqual(
            {"ingest_records": 20, "water_observations": 10, "heart_observations": 80},
            self.database.count_rows(),
        )
        self.assertEqual(
            {"minute_frames": 10, "minute_heart_observations": 80, "ten_minute_windows": 1},
            self.database.count_derived_rows(),
        )

    def test_repeated_finalization_is_idempotent(self) -> None:
        self.ingest_ten_minutes()
        for index in range(10):
            minute_start = self.start + timedelta(minutes=index)
            self.pipeline.finalize_minute(
                "simulation_001",
                "tank01",
                minute_start,
                minute_start + timedelta(minutes=3),
            )
        self.pipeline.finalize_ten_minute_window(
            "simulation_001", "tank01", self.start
        )

        repeated_minutes = []
        for index in range(10):
            minute_start = self.start + timedelta(minutes=index)
            repeated_minutes.append(
                self.pipeline.finalize_minute(
                    "simulation_001",
                    "tank01",
                    minute_start,
                    minute_start + timedelta(minutes=3),
                )
            )
        repeated_window = self.pipeline.finalize_ten_minute_window(
            "simulation_001", "tank01", self.start
        )

        self.assertTrue(all(result.persistence.status == "duplicate" for result in repeated_minutes))
        self.assertEqual("duplicate", repeated_window.persistence.status)
        self.assertEqual(
            {"minute_frames": 10, "minute_heart_observations": 80, "ten_minute_windows": 1},
            self.database.count_derived_rows(),
        )

    def test_window_generation_rejects_missing_minute_frame(self) -> None:
        self.ingest_ten_minutes()
        for index in range(9):
            minute_start = self.start + timedelta(minutes=index)
            self.pipeline.finalize_minute(
                "simulation_001",
                "tank01",
                minute_start,
                minute_start + timedelta(minutes=3),
            )

        with self.assertRaisesRegex(AggregationError, "十个"):
            self.pipeline.finalize_ten_minute_window(
                "simulation_001", "tank01", self.start
            )

    def test_pipeline_audits_late_records_without_using_them(self) -> None:
        water_payload, heart_payload = next(
            generate_minute_payloads(self.start, 1)
        )
        water_payload["received_at"] = "2026-07-27T00:03:01Z"
        self.database.ingest_water(parse_water_record(water_payload))
        self.database.ingest_heart(parse_heart_record(heart_payload))

        result = self.pipeline.finalize_minute(
            "simulation_001",
            "tank01",
            self.start,
            self.start + timedelta(minutes=3),
        )

        frame = result.frame.to_dict()
        self.assertEqual(1, frame["data_quality"]["late_record_count"])
        self.assertIsNone(
            frame["water_quality"]["measurements"]["temperature_c"]
        )


if __name__ == "__main__":
    unittest.main()
