from __future__ import annotations

import copy
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.contracts import parse_water_record
from server.dimas_server.database import DimasDatabase
from server.dimas_server.sync_state import SourceStatus, SyncAttempt
from tests.server.test_contracts import make_water_payload


class SyncDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "dimas_sync.sqlite3"
        self.database = DimasDatabase(self.database_path)
        self.database.initialize()

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def test_schema_v4_creates_sync_tables_and_index(self) -> None:
        objects = self.database.list_schema_objects()

        self.assertTrue(
            {"source_sync_attempts", "source_status"} <= objects["tables"]
        )
        self.assertIn("idx_sync_attempt_source_started", objects["indexes"])
        self.assertEqual(5, self.database.get_schema_version())

    def test_sync_attempts_are_appended(self) -> None:
        first = SyncAttempt(
            source_id="mordeniot-1001",
            endpoint="history",
            started_at="2026-07-31T00:00:00Z",
            finished_at="2026-07-31T00:00:01Z",
            status="success",
            http_status=200,
            business_code=200,
            fetched_count=2,
            inserted_count=2,
            duplicate_count=0,
            rejected_count=0,
            error_category=None,
        )
        second = SyncAttempt(
            source_id="mordeniot-1001",
            endpoint="realtime",
            started_at="2026-07-31T00:05:00Z",
            finished_at="2026-07-31T00:05:01Z",
            status="offline",
            http_status=200,
            business_code=200,
            fetched_count=0,
            inserted_count=0,
            duplicate_count=0,
            rejected_count=0,
            error_category=None,
        )

        first_id = self.database.store_sync_attempt(first)
        second_id = self.database.store_sync_attempt(second)

        self.assertEqual(1, first_id)
        self.assertEqual(2, second_id)
        self.assertEqual(
            {"source_sync_attempts": 2, "source_status": 0},
            self.database.count_sync_rows(),
        )

    def test_source_status_is_upserted_and_read_as_dataclass(self) -> None:
        initial = SourceStatus(
            source_id="mordeniot-1001",
            host_id=1001,
            device_name=None,
            platform_status=None,
            sync_status="failed",
            last_error_category="network_error",
            last_attempt_at="2026-07-31T00:00:00Z",
            last_success_at=None,
            last_observed_at=None,
            consecutive_failures=1,
            updated_at="2026-07-31T00:00:00Z",
        )
        recovered = SourceStatus(
            source_id="mordeniot-1001",
            host_id=1001,
            device_name="001-水质",
            platform_status="ONLINE",
            sync_status="ok",
            last_error_category=None,
            last_attempt_at="2026-07-31T00:01:00Z",
            last_success_at="2026-07-31T00:01:00Z",
            last_observed_at="2026-07-31T00:00:58Z",
            consecutive_failures=0,
            updated_at="2026-07-31T00:01:00Z",
        )

        self.database.upsert_source_status(initial)
        self.database.upsert_source_status(recovered)

        self.assertEqual(recovered, self.database.fetch_source_status(recovered.source_id))
        self.assertEqual(
            {"source_sync_attempts": 0, "source_status": 1},
            self.database.count_sync_rows(),
        )

    def test_latest_water_time_is_filtered_by_run_tank_and_device(self) -> None:
        target_first = make_water_payload()
        target_second = copy.deepcopy(target_first)
        target_second.update(
            {
                "record_id": "water-probe-01:20260727T001005Z:2",
                "observed_at": "2026-07-27T00:10:05Z",
                "received_at": "2026-07-27T00:10:06Z",
                "sequence_number": 2,
            }
        )
        other_device = copy.deepcopy(target_first)
        other_device.update(
            {
                "record_id": "other-probe:20260727T002005Z:3",
                "device_id": "other-probe",
                "observed_at": "2026-07-27T00:20:05Z",
                "received_at": "2026-07-27T00:20:06Z",
                "sequence_number": 3,
            }
        )
        for payload in (target_first, target_second, other_device):
            self.database.ingest_water(parse_water_record(payload))

        latest = self.database.fetch_latest_water_observed_at(
            "pretest_001", "tank01", "water-probe-01"
        )

        self.assertEqual(
            datetime(2026, 7, 27, 0, 10, 5, tzinfo=timezone.utc), latest
        )


if __name__ == "__main__":
    unittest.main()
