from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.aggregation import aggregate_ten_minutes, align_minute
from server.dimas_server.context import WindowAssembly, assemble_window_v2
from server.dimas_server.contracts import parse_heart_record, parse_water_record
from server.dimas_server.database import DimasDatabase, RecordConflictError
from server.dimas_server.service_repository import ServiceRepository
from server.dimas_server.simulator import generate_minute_payloads


class ContextDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = DimasDatabase(Path(self.temp_dir.name) / "context.sqlite3")
        self.database.initialize()
        self.start = datetime(2026, 7, 27, 0, 0, tzinfo=timezone.utc)

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def create_aggregate(self, window_index: int):
        window_start = self.start + timedelta(minutes=10 * window_index)
        frames = []
        for minute_offset, (water_payload, heart_payload) in enumerate(
            generate_minute_payloads(window_start, 10)
        ):
            water = parse_water_record(water_payload)
            heart = parse_heart_record(heart_payload)
            self.database.ingest_water(water)
            self.database.ingest_heart(heart)
            minute_start = window_start + timedelta(minutes=minute_offset)
            frame = align_minute(
                "simulation_001",
                "tank01",
                minute_start,
                [water],
                [heart],
                minute_start + timedelta(minutes=3),
            )
            self.database.store_minute_frame(frame)
            frames.append(frame)
        aggregate = aggregate_ten_minutes(frames, window_start)
        self.database.store_ten_minute_aggregate(aggregate)
        return aggregate

    def create_assembly(
        self,
        window_index: int,
        previous: list[dict] | None = None,
        *,
        data_source: str = "replay",
    ):
        aggregate = self.create_aggregate(window_index)
        generated_at = self.start + timedelta(minutes=10 * (window_index + 1))
        assembly = assemble_window_v2(
            aggregate.to_dict(),
            previous or [],
            generated_at,
            data_source=data_source,
        )
        return aggregate, assembly

    def test_initialize_adds_context_tables_and_schema_version(self) -> None:
        objects = self.database.list_schema_objects()

        self.assertTrue(
            {"baseline_snapshots", "model_inputs"} <= objects["tables"]
        )
        self.assertIn("idx_model_input_run_start", objects["indexes"])
        self.assertEqual(5, self.database.get_schema_version())

    def test_baseline_snapshot_and_model_input_are_stored_in_one_context_transaction(self) -> None:
        aggregate, assembly = self.create_assembly(0)

        result = self.database.store_context_assembly(assembly)

        self.assertEqual("inserted", result.status)
        self.assertEqual(
            {"baseline_snapshots": 1, "model_inputs": 1},
            self.database.count_context_rows(),
        )
        self.assertEqual(
            assembly.baseline_snapshot,
            self.database.fetch_baseline_snapshot(aggregate.window_id),
        )
        self.assertEqual(
            assembly.payload,
            self.database.fetch_model_input(aggregate.window_id),
        )

    def test_context_retry_is_idempotent_and_changed_payload_conflicts(self) -> None:
        aggregate, assembly = self.create_assembly(0)
        self.database.store_context_assembly(assembly)

        duplicate = self.database.store_context_assembly(assembly)
        changed_payload = copy.deepcopy(assembly.payload)
        changed_payload["force_full_analysis"] = True
        changed = WindowAssembly(
            payload=changed_payload,
            baseline_snapshot=assembly.baseline_snapshot,
        )

        self.assertEqual("duplicate", duplicate.status)
        with self.assertRaisesRegex(RecordConflictError, aggregate.window_id):
            self.database.store_context_assembly(changed)
        self.assertFalse(
            self.database.fetch_model_input(aggregate.window_id)["force_full_analysis"]
        )

    def test_model_inputs_are_read_in_time_order_and_current_is_excluded(self) -> None:
        payloads: list[dict] = []
        for index in range(3):
            _, assembly = self.create_assembly(index, payloads)
            self.database.store_context_assembly(assembly)
            payloads.append(assembly.payload)

        result = self.database.fetch_model_inputs(
            "simulation_001",
            "tank01",
            self.start,
            self.start + timedelta(minutes=20),
        )

        self.assertEqual(2, len(result))
        self.assertEqual(payloads[:2], result)

    def test_model_input_history_can_be_scoped_to_data_source(self) -> None:
        _, live = self.create_assembly(0, data_source="live")
        self.database.store_context_assembly(live)
        _, replay = self.create_assembly(1, data_source="replay")
        self.database.store_context_assembly(replay)

        live_only = self.database.fetch_model_inputs(
            "simulation_001",
            "tank01",
            self.start,
            self.start + timedelta(minutes=20),
            data_source="live",
        )

        self.assertEqual([live.payload], live_only)
        with self.assertRaises(ValueError):
            self.database.fetch_model_inputs(
                "simulation_001",
                "tank01",
                self.start,
                self.start + timedelta(minutes=20),
                data_source="other",
            )

    def test_latest_model_input_queries_can_be_scoped_to_data_source(self) -> None:
        _, live = self.create_assembly(0, data_source="live")
        self.database.store_context_assembly(live)
        _, replay = self.create_assembly(1, data_source="replay")
        self.database.store_context_assembly(replay)
        repository = ServiceRepository(self.database)

        latest_live = repository.fetch_latest_model_input(
            "simulation_001", "tank01", data_source="live"
        )
        latest_live_start = repository.fetch_latest_model_input_window_start(
            "simulation_001", "tank01", data_source="live"
        )

        self.assertEqual(live.payload, latest_live)
        self.assertEqual(self.start, latest_live_start)
        with self.assertRaises(ValueError):
            repository.fetch_latest_model_input(
                "simulation_001", "tank01", data_source="other"
            )

    def test_aggregate_can_be_loaded_by_run_tank_and_window_start(self) -> None:
        aggregate, _ = self.create_assembly(0)

        fetched = self.database.fetch_ten_minute_aggregate_by_start(
            "simulation_001", "tank01", self.start
        )

        self.assertEqual(aggregate.to_dict(), fetched)


if __name__ == "__main__":
    unittest.main()
