from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.contracts import parse_heart_record, parse_water_record
from server.dimas_server.database import DimasDatabase
from server.dimas_server.simulator import (
    generate_heart_payload,
    generate_minute_payloads,
    generate_water_payload,
)


class SimulatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.start = datetime(2026, 7, 27, 0, 0, tzinfo=timezone.utc)

    def test_water_payload_is_deterministic_for_same_time_and_sequence(self) -> None:
        first = generate_water_payload(self.start, sequence_number=7)
        second = generate_water_payload(self.start, sequence_number=7)

        self.assertEqual(first, second)
        record = parse_water_record(first)
        self.assertEqual(7, record.sequence_number)
        self.assertEqual("2026-07-27T00:00:00Z", record.observed_at)

    def test_heart_payload_contains_valid_canonical_eight_channels(self) -> None:
        payload = generate_heart_payload(self.start, sequence_number=3)

        record = parse_heart_record(payload)

        self.assertEqual(8, len(record.channels))
        self.assertEqual(
            [f"O{index:02d}" for index in range(1, 9)],
            [channel.oyster_id for channel in record.channels],
        )
        self.assertTrue(all(channel.status == "valid" for channel in record.channels))

    def test_minute_generator_rejects_non_utc_and_non_positive_count(self) -> None:
        with self.assertRaisesRegex(ValueError, "UTC"):
            list(generate_minute_payloads(datetime(2026, 7, 27), minute_count=2))
        with self.assertRaisesRegex(ValueError, "正整数"):
            list(generate_minute_payloads(self.start, minute_count=0))

    def test_three_minutes_flow_through_parse_and_idempotent_database_ingest(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            database = DimasDatabase(Path(temp_dir) / "simulated.sqlite3")
            database.initialize()
            try:
                payloads = list(generate_minute_payloads(self.start, minute_count=3))
                self.assertEqual(3, len(payloads))

                for water_payload, heart_payload in payloads:
                    database.ingest_water(parse_water_record(water_payload))
                    database.ingest_heart(parse_heart_record(heart_payload))

                self.assertEqual(
                    {
                        "ingest_records": 6,
                        "water_observations": 3,
                        "heart_observations": 24,
                    },
                    database.count_rows(),
                )

                for water_payload, heart_payload in payloads:
                    water_result = database.ingest_water(parse_water_record(water_payload))
                    heart_result = database.ingest_heart(parse_heart_record(heart_payload))
                    self.assertEqual("duplicate", water_result.status)
                    self.assertEqual("duplicate", heart_result.status)

                self.assertEqual(
                    {
                        "ingest_records": 6,
                        "water_observations": 3,
                        "heart_observations": 24,
                    },
                    database.count_rows(),
                )
            finally:
                database.close()


if __name__ == "__main__":
    unittest.main()
