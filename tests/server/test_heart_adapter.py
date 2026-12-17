from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.database import DimasDatabase, RecordConflictError
from server.dimas_server.pipeline import AggregationPipeline
from server.dimas_server.simulator import generate_water_payload
from server.dimas_server.contracts import parse_water_record
from server.dimas_server.heart_adapter import (
    HeartAdapterConfig,
    HeartEdgePayloadError,
    HeartResultIngestor,
    build_heart_record,
)


RECEIVED_AT = datetime(2026, 9, 1, 2, 0, 1, tzinfo=timezone.utc)


def make_edge_payload() -> dict:
    channels = []
    for channel in range(8):
        channels.append(
            {
                "oyster_id": f"O{channel + 1:02d}",
                "sensor_channel": channel,
                "bpm": 28.0 + channel,
                "signal_quality": round(0.95 - channel * 0.01, 2),
                "status": "valid",
                "flags": [],
            }
        )
    return {
        "schema_version": "dimas.heart.edge-result.v1",
        "result_id": "minute-20260901T015900Z-000012",
        "observed_at": "2026-09-01T01:59:00Z",
        "sequence_number": 12,
        "measurement_window_seconds": 60,
        "sample_rate_hz": 10.0,
        "algorithm_version": "heart-pretest-pending-0.1",
        "channels": channels,
        "quality": {
            "time_basis": "device",
            "clock_skew_seconds": 1.0,
            "flags": [],
        },
        "raw_payload": {
            "source": "edge_result_placeholder",
            "note": "仅用于协议测试，不代表真实牡蛎数据",
        },
    }


def adapter_config() -> HeartAdapterConfig:
    return HeartAdapterConfig(
        run_id="pretest_001",
        tank_id="tank01",
        device_id="esp32-heart-01",
    )


class HeartAdapterTests(unittest.TestCase):
    def test_edge_result_is_enriched_into_canonical_heart_record(self) -> None:
        record = build_heart_record(
            make_edge_payload(), adapter_config(), received_at=RECEIVED_AT
        )

        self.assertEqual("dimas.heart.raw.v1", record.schema_version)
        self.assertEqual("pretest_001", record.run_id)
        self.assertEqual("tank01", record.tank_id)
        self.assertEqual("esp32-heart-01", record.device_id)
        self.assertEqual("2026-09-01T01:59:00Z", record.observed_at)
        self.assertEqual("2026-09-01T02:00:01Z", record.received_at)
        self.assertEqual("O01", record.channels[0].oyster_id)
        self.assertEqual(28.0, record.channels[0].bpm)
        self.assertEqual("heart_edge_result", record.raw_payload["source"])

    def test_same_edge_result_generates_same_idempotency_key(self) -> None:
        payload = make_edge_payload()

        first = build_heart_record(payload, adapter_config(), RECEIVED_AT)
        second = build_heart_record(
            payload,
            adapter_config(),
            datetime(2026, 9, 1, 2, 0, 10, tzinfo=timezone.utc),
        )

        self.assertEqual(first.record_id, second.record_id)

    def test_wrong_edge_schema_is_rejected(self) -> None:
        payload = make_edge_payload()
        payload["schema_version"] = "dimas.heart.optical-frame.v1"

        with self.assertRaisesRegex(HeartEdgePayloadError, "schema_version"):
            build_heart_record(payload, adapter_config(), RECEIVED_AT)

    def test_channel_map_mismatch_is_rejected_before_ingest(self) -> None:
        payload = make_edge_payload()
        payload["channels"][0]["oyster_id"] = "O02"

        with self.assertRaisesRegex(HeartEdgePayloadError, "通道映射"):
            build_heart_record(payload, adapter_config(), RECEIVED_AT)

    def test_missing_channel_keeps_slot_and_adds_partial_quality_flag(self) -> None:
        payload = make_edge_payload()
        payload["channels"][3].update(
            {
                "bpm": None,
                "signal_quality": None,
                "status": "missing",
                "flags": ["channel_missing"],
            }
        )
        payload["quality"]["flags"] = ["partial_channels"]

        record = build_heart_record(payload, adapter_config(), RECEIVED_AT)

        self.assertEqual("missing", record.channels[3].status)
        self.assertIsNone(record.channels[3].bpm)

    def test_unknown_field_is_rejected(self) -> None:
        payload = make_edge_payload()
        payload["prox_raw"] = 1234

        with self.assertRaisesRegex(HeartEdgePayloadError, "未知字段.*prox_raw"):
            build_heart_record(payload, adapter_config(), RECEIVED_AT)

    def test_raw_optical_channel_cannot_be_treated_as_bpm(self) -> None:
        payload = make_edge_payload()
        payload["channels"][0].pop("bpm")
        payload["channels"][0]["prox_raw"] = 1234

        with self.assertRaisesRegex(HeartEdgePayloadError, "未知字段.*prox_raw"):
            build_heart_record(payload, adapter_config(), RECEIVED_AT)

    def test_non_utc_received_time_is_rejected(self) -> None:
        with self.assertRaisesRegex(HeartEdgePayloadError, "received_at.*时区"):
            build_heart_record(
                make_edge_payload(),
                adapter_config(),
                datetime(2026, 9, 1, 10, 0, 1),
            )

    def test_input_payload_is_not_mutated(self) -> None:
        payload = make_edge_payload()
        original = copy.deepcopy(payload)

        build_heart_record(payload, adapter_config(), RECEIVED_AT)

        self.assertEqual(original, payload)


class HeartResultIngestorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = DimasDatabase(Path(self.temp_dir.name) / "heart.sqlite3")
        self.database.initialize()
        self.ingestor = HeartResultIngestor(self.database, adapter_config())

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def test_retry_reuses_first_received_time_and_stays_idempotent(self) -> None:
        payload = make_edge_payload()

        first = self.ingestor.ingest(payload, RECEIVED_AT)
        second = self.ingestor.ingest(
            payload,
            datetime(2026, 9, 1, 2, 0, 10, tzinfo=timezone.utc),
        )

        self.assertEqual("inserted", first.status)
        self.assertEqual("duplicate", second.status)
        stored = self.database.fetch_record(first.record_id)
        assert stored is not None
        self.assertEqual("2026-09-01T02:00:01Z", stored["received_at"])
        self.assertEqual(
            {"ingest_records": 1, "water_observations": 0, "heart_observations": 8},
            self.database.count_rows(),
        )

    def test_same_result_id_with_changed_measurement_is_a_conflict(self) -> None:
        payload = make_edge_payload()
        self.ingestor.ingest(payload, RECEIVED_AT)
        changed = copy.deepcopy(payload)
        changed["channels"][0]["bpm"] = 99.0

        with self.assertRaises(RecordConflictError):
            self.ingestor.ingest(
                changed,
                datetime(2026, 9, 1, 2, 0, 10, tzinfo=timezone.utc),
            )

    def test_ten_edge_results_enter_existing_minute_and_window_pipeline(self) -> None:
        start = datetime(2026, 9, 1, 2, 0, tzinfo=timezone.utc)
        pipeline = AggregationPipeline(self.database)

        for offset in range(10):
            minute = start + timedelta(minutes=offset)
            payload = make_edge_payload()
            payload.update(
                {
                    "result_id": f"minute-{minute:%Y%m%dT%H%M%SZ}-{offset + 1:06d}",
                    "observed_at": minute.isoformat(timespec="seconds").replace(
                        "+00:00", "Z"
                    ),
                    "sequence_number": offset + 1,
                }
            )
            self.ingestor.ingest(
                payload, minute + timedelta(seconds=61)
            )
            water_payload = generate_water_payload(
                minute,
                offset + 1,
                run_id="pretest_001",
                tank_id="tank01",
            )
            self.database.ingest_water(parse_water_record(water_payload))
            pipeline.finalize_minute(
                "pretest_001",
                "tank01",
                minute,
                minute + timedelta(minutes=3),
            )

        finalized = pipeline.finalize_ten_minute_window(
            "pretest_001", "tank01", start
        )

        self.assertEqual(8, finalized.aggregate.heart_rate["valid_oyster_count"])
        self.assertTrue(finalized.aggregate.data_quality["heart_rate_valid"])
        self.assertEqual(10, len(finalized.aggregate.minute_ids))


if __name__ == "__main__":
    unittest.main()
