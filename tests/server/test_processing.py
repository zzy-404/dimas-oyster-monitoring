from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.contracts import parse_water_record
from server.dimas_server.database import DimasDatabase
from server.dimas_server.processing import (
    ProcessingConfig,
    WindowProcessingService,
)
from server.dimas_server.service_repository import (
    ExperimentEvent,
    ServiceRepository,
)
from tests.server.test_contracts import make_water_payload


UTC = timezone.utc


class ProcessingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = DimasDatabase(Path(self.temp_dir.name) / "processing.sqlite3")
        self.database.initialize()
        self.repository = ServiceRepository(self.database)
        self.start = datetime(2026, 7, 31, 0, 0, tzinfo=UTC)
        self.service = WindowProcessingService(
            self.database,
            self.repository,
            ProcessingConfig(
                run_id="run_001",
                tank_id="tank01",
                experiment_start=self.start,
            ),
        )

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def ingest_ten_water_minutes(self) -> None:
        for index in range(10):
            observed = self.start + timedelta(minutes=index, seconds=5)
            payload = copy.deepcopy(make_water_payload())
            payload.update(
                {
                    "record_id": f"water:{index}",
                    "run_id": "run_001",
                    "observed_at": observed.isoformat().replace("+00:00", "Z"),
                    "received_at": (observed + timedelta(seconds=1))
                    .isoformat()
                    .replace("+00:00", "Z"),
                    "sequence_number": index,
                }
            )
            self.database.ingest_water(parse_water_record(payload))

    def test_due_water_minutes_form_window_with_eight_missing_heart_slots(self) -> None:
        self.ingest_ten_water_minutes()
        self.repository.create_event(
            ExperimentEvent(
                event_id="feeding-001",
                run_id="run_001",
                tank_id="tank01",
                event_type="feeding",
                phase="during",
                visible_to_agents=True,
                event_start="2026-07-31T00:02:00Z",
                event_end="2026-07-31T00:08:00Z",
                note="常规投喂",
                created_at="2026-07-31T00:01:00Z",
            )
        )

        summary = self.service.process_due(self.start + timedelta(minutes=12))

        self.assertEqual(10, summary.minute_inserted_count)
        self.assertEqual(1, summary.window_inserted_count)
        self.assertEqual(1, summary.context_inserted_count)
        frame = self.database.fetch_minute_frame("run_001:tank01:20260731T000000Z")
        self.assertEqual(8, len(frame.heart_rate.channels))
        self.assertTrue(all(channel.status == "missing" for channel in frame.heart_rate.channels))
        model_input = self.repository.fetch_latest_model_input("run_001", "tank01")
        self.assertEqual(0, model_input["heart_rate"]["valid_oyster_count"])
        self.assertTrue(model_input["event_context"]["present"])
        self.assertEqual("feeding-001", model_input["event_context"]["event_id"])

    def test_repeated_processing_keeps_derived_rows_idempotent(self) -> None:
        self.ingest_ten_water_minutes()
        now = self.start + timedelta(minutes=12)
        self.service.process_due(now)

        repeated = self.service.process_due(now)

        self.assertEqual(0, repeated.minute_inserted_count)
        self.assertEqual(0, repeated.window_inserted_count)
        self.assertEqual(0, repeated.context_inserted_count)
        self.assertEqual(
            {
                "minute_frames": 10,
                "minute_heart_observations": 80,
                "ten_minute_windows": 1,
            },
            self.database.count_derived_rows(),
        )
        self.assertEqual(
            {"baseline_snapshots": 1, "model_inputs": 1},
            self.database.count_context_rows(),
        )

    def test_minute_is_not_processed_before_lateness_deadline(self) -> None:
        payload = make_water_payload()
        payload.update(
            {
                "record_id": "water:early",
                "run_id": "run_001",
                "observed_at": "2026-07-31T00:00:05Z",
                "received_at": "2026-07-31T00:00:06Z",
            }
        )
        self.database.ingest_water(parse_water_record(payload))

        summary = self.service.process_due(
            self.start + timedelta(minutes=2, seconds=59)
        )

        self.assertEqual(0, summary.minute_inserted_count)
        self.assertEqual(0, self.database.count_derived_rows()["minute_frames"])


if __name__ == "__main__":
    unittest.main()
