from __future__ import annotations

import copy
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.contracts import parse_heart_record, parse_water_record
from server.dimas_server.database import DimasDatabase, RecordConflictError
from tests.server.test_contracts import make_heart_payload, make_water_payload


class DatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "dimas_test.sqlite3"
        self.database = DimasDatabase(self.database_path)
        self.database.initialize()

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def test_initialize_creates_tables_indexes_and_pragmas(self) -> None:
        objects = self.database.list_schema_objects()

        self.assertTrue(
            {"ingest_records", "water_observations", "heart_observations"}
            <= objects["tables"]
        )
        self.assertIn("idx_ingest_observed_at", objects["indexes"])
        self.assertIn("idx_heart_oyster_observed", objects["indexes"])
        pragmas = self.database.get_pragmas()
        self.assertEqual(1, pragmas["foreign_keys"])
        self.assertEqual("wal", pragmas["journal_mode"])
        self.assertEqual(5000, pragmas["busy_timeout"])

    def test_water_record_is_written_transactionally_and_can_be_read(self) -> None:
        record = parse_water_record(make_water_payload())

        result = self.database.ingest_water(record)

        self.assertEqual("inserted", result.status)
        self.assertEqual(
            {"ingest_records": 1, "water_observations": 1, "heart_observations": 0},
            self.database.count_rows(),
        )
        self.assertEqual(record.to_dict(), self.database.fetch_record(record.record_id))

    def test_heart_record_is_split_into_eight_rows_in_one_transaction(self) -> None:
        record = parse_heart_record(make_heart_payload())

        result = self.database.ingest_heart(record)

        self.assertEqual("inserted", result.status)
        self.assertEqual(
            {"ingest_records": 1, "water_observations": 0, "heart_observations": 8},
            self.database.count_rows(),
        )
        rows = self.database.fetch_heart_observations(record.record_id)
        self.assertEqual([f"O{index:02d}" for index in range(1, 9)], [row["oyster_id"] for row in rows])

    def test_identical_retry_is_duplicate_and_does_not_add_rows(self) -> None:
        record = parse_heart_record(make_heart_payload())
        self.database.ingest_heart(record)

        result = self.database.ingest_heart(record)

        self.assertEqual("duplicate", result.status)
        self.assertEqual(
            {"ingest_records": 1, "water_observations": 0, "heart_observations": 8},
            self.database.count_rows(),
        )

    def test_same_record_id_with_changed_content_is_rejected(self) -> None:
        original = parse_water_record(make_water_payload())
        self.database.ingest_water(original)
        changed_payload = copy.deepcopy(make_water_payload())
        changed_payload["measurements"]["temperature_c"] = 26.2
        changed = parse_water_record(changed_payload)

        with self.assertRaisesRegex(RecordConflictError, original.record_id):
            self.database.ingest_water(changed)

        self.assertEqual(original.to_dict(), self.database.fetch_record(original.record_id))
        self.assertEqual(
            {"ingest_records": 1, "water_observations": 1, "heart_observations": 0},
            self.database.count_rows(),
        )


if __name__ == "__main__":
    unittest.main()
