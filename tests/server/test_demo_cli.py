from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.database import DimasDatabase
from server.dimas_server.demo_cli import create_demo_database
from server.dimas_server.service_repository import ServiceRepository


NOW = datetime(2026, 7, 31, 6, 0, tzinfo=timezone.utc)


class DemoDatabaseTests(unittest.TestCase):
    def test_demo_database_has_water_replay_but_no_heart_values(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "dashboard-demo.sqlite3"

            summary = create_demo_database(
                database_path,
                run_id="demo_run",
                now_utc=NOW,
            )

            with DimasDatabase(database_path) as database:
                repository = ServiceRepository(database)
                water = repository.fetch_water_series(
                    "demo_run",
                    "tank01",
                    NOW - timedelta(hours=7),
                    NOW,
                )
                replay = repository.fetch_latest_analysis(
                    "demo_run", "tank01", "replay"
                )

                self.assertEqual(180, len(water))
                self.assertEqual([], repository.fetch_latest_heart_channels("demo_run", "tank01"))
                self.assertIsNotNone(replay)
                self.assertEqual(0, len(repository.list_open_alerts("demo_run", "tank01", "live")))
                self.assertEqual(1, len(repository.list_open_alerts("demo_run", "tank01", "replay")))
                self.assertEqual(2, len(repository.list_pending_review_tasks("demo_run", "tank01", "replay")))
                self.assertEqual("ONLINE", database.fetch_source_status("mordeniot-1001").platform_status)

            self.assertEqual(180, summary.water_records)
            self.assertFalse(summary.heart_seeded)

    def test_existing_database_is_not_replaced_without_explicit_flag(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "dashboard-demo.sqlite3"
            database_path.write_bytes(b"existing")

            with self.assertRaises(FileExistsError):
                create_demo_database(database_path, run_id="demo_run", now_utc=NOW)


if __name__ == "__main__":
    unittest.main()
