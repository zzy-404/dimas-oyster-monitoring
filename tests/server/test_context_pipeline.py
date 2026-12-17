from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.context import BaselinePolicy, ContextError
from server.dimas_server.contracts import parse_heart_record, parse_water_record
from server.dimas_server.database import DimasDatabase
from server.dimas_server.pipeline import AggregationPipeline, ContextPipeline
from server.dimas_server.simulator import generate_minute_payloads


class ContextPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = DimasDatabase(Path(self.temp_dir.name) / "context_pipeline.sqlite3")
        self.database.initialize()
        self.start = datetime(2026, 7, 27, 0, 0, tzinfo=timezone.utc)
        self.aggregation_pipeline = AggregationPipeline(self.database)
        self.short_policy = BaselinePolicy(
            policy_version="test-short",
            rolling_horizon_hours=3,
            initial_span_hours=1,
            minimum_candidate_windows=5,
        )
        self.context_pipeline = ContextPipeline(self.database, self.short_policy)

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def prepare_aggregates(self, window_count: int) -> None:
        minute_count = window_count * 10
        for water_payload, heart_payload in generate_minute_payloads(
            self.start, minute_count
        ):
            self.database.ingest_water(parse_water_record(water_payload))
            self.database.ingest_heart(parse_heart_record(heart_payload))
        for minute_index in range(minute_count):
            minute_start = self.start + timedelta(minutes=minute_index)
            self.aggregation_pipeline.finalize_minute(
                "simulation_001",
                "tank01",
                minute_start,
                minute_start + timedelta(minutes=3),
            )
        for window_index in range(window_count):
            self.aggregation_pipeline.finalize_ten_minute_window(
                "simulation_001",
                "tank01",
                self.start + timedelta(minutes=10 * window_index),
            )

    def finalize_context(self, window_index: int):
        window_start = self.start + timedelta(minutes=10 * window_index)
        return self.context_pipeline.finalize_model_input(
            "simulation_001",
            "tank01",
            window_start,
            window_start + timedelta(minutes=10),
            data_source="replay",
        )

    def test_missing_current_aggregate_is_rejected(self) -> None:
        with self.assertRaisesRegex(ContextError, "聚合核心"):
            self.finalize_context(0)

    def test_seventh_sequential_window_has_six_slot_history_and_ready_test_baseline(self) -> None:
        self.prepare_aggregates(7)

        results = [self.finalize_context(index) for index in range(7)]
        final_payload = results[-1].assembly.payload

        self.assertFalse(results[0].assembly.payload["history_60m"]["history_ready"])
        self.assertFalse(results[0].assembly.payload["heart_rate"]["baseline_ready"])
        self.assertTrue(final_payload["history_60m"]["history_ready"])
        self.assertEqual(6, final_payload["history_60m"]["valid_window_count"])
        self.assertTrue(final_payload["heart_rate"]["baseline_ready"])
        self.assertEqual(
            {"baseline_snapshots": 7, "model_inputs": 7},
            self.database.count_context_rows(),
        )

    def test_repeated_context_finalization_is_idempotent_even_when_retry_time_changes(self) -> None:
        self.prepare_aggregates(1)
        first = self.finalize_context(0)

        repeated = self.context_pipeline.finalize_model_input(
            "simulation_001",
            "tank01",
            self.start,
            self.start + timedelta(minutes=15),
            data_source="replay",
        )

        self.assertEqual("inserted", first.persistence.status)
        self.assertEqual("duplicate", repeated.persistence.status)
        self.assertEqual(
            {"baseline_snapshots": 1, "model_inputs": 1},
            self.database.count_context_rows(),
        )

    def test_same_run_rejects_mixed_baseline_policy_versions(self) -> None:
        self.prepare_aggregates(2)
        self.finalize_context(0)
        changed_policy_pipeline = ContextPipeline(
            self.database,
            BaselinePolicy(
                policy_version="test-other-policy",
                rolling_horizon_hours=3,
                initial_span_hours=1,
                minimum_candidate_windows=5,
            ),
        )

        with self.assertRaisesRegex(ContextError, "其他基线策略版本"):
            changed_policy_pipeline.finalize_model_input(
                "simulation_001",
                "tank01",
                self.start + timedelta(minutes=10),
                self.start + timedelta(minutes=20),
                data_source="replay",
            )

        self.assertEqual(
            {"baseline_snapshots": 1, "model_inputs": 1},
            self.database.count_context_rows(),
        )

    def test_out_of_order_backfill_is_rejected_before_stale_future_is_created(self) -> None:
        self.prepare_aggregates(3)
        future = self.finalize_context(2)

        self.assertEqual(0, future.assembly.baseline_snapshot["source_window_count"])
        with self.assertRaisesRegex(ContextError, "时间升序"):
            self.finalize_context(0)
        self.assertEqual(
            {"baseline_snapshots": 1, "model_inputs": 1},
            self.database.count_context_rows(),
        )

    def test_context_history_does_not_mix_replay_into_live_source(self) -> None:
        self.prepare_aggregates(2)
        replay = self.finalize_context(0)

        live = self.context_pipeline.finalize_model_input(
            "simulation_001",
            "tank01",
            self.start + timedelta(minutes=10),
            self.start + timedelta(minutes=20),
            data_source="live",
        )

        history = live.assembly.payload["history_60m"]
        self.assertNotIn(replay.assembly.payload["window_id"], history["window_ids"])
        self.assertEqual(0, history["valid_window_count"])


if __name__ == "__main__":
    unittest.main()
