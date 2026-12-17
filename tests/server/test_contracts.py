from __future__ import annotations

import copy
import math
import unittest

from server.dimas_server.contracts import (
    ContractValidationError,
    parse_heart_record,
    parse_water_record,
)


def make_water_payload() -> dict:
    return {
        "schema_version": "dimas.water.raw.v1",
        "record_id": "water-probe-01:20260727T000005Z:1",
        "run_id": "pretest_001",
        "tank_id": "tank01",
        "device_id": "water-probe-01",
        "observed_at": "2026-07-27T00:00:05Z",
        "received_at": "2026-07-27T00:00:06Z",
        "sequence_number": 1,
        "measurements": {
            "temperature_c": 25.1,
            "salinity_ppt": 28.4,
            "ph": 8.03,
            "dissolved_oxygen_mg_l": 6.7,
            "dissolved_oxygen_saturation_pct": 91.2,
            "do_probe_temperature_c": 25.0,
            "conductivity_ms_cm": 43.8,
            "tds_mg_l": 28000.0,
        },
        "quality": {
            "time_basis": "device",
            "clock_skew_seconds": 1.0,
            "flags": [],
        },
        "raw_payload": {"vendor_temperature": "25.10"},
    }


def make_heart_payload() -> dict:
    channels = []
    for index in range(8):
        channels.append(
            {
                "oyster_id": f"O{index + 1:02d}",
                "sensor_channel": index,
                "bpm": 28.0 + index,
                "signal_quality": round(0.95 - index * 0.01, 2),
                "status": "valid",
                "flags": [],
            }
        )
    return {
        "schema_version": "dimas.heart.raw.v1",
        "record_id": "esp32-heart-01:20260727T000000Z:1",
        "run_id": "pretest_001",
        "tank_id": "tank01",
        "device_id": "esp32-heart-01",
        "observed_at": "2026-07-27T00:00:00Z",
        "received_at": "2026-07-27T00:01:01Z",
        "sequence_number": 1,
        "measurement_window_seconds": 60,
        "sample_rate_hz": 10.0,
        "algorithm_version": "hr-pretest-0.1",
        "channels": channels,
        "quality": {
            "time_basis": "device",
            "clock_skew_seconds": 1.0,
            "flags": [],
        },
        "raw_payload": {"firmware": "esp32-pretest"},
    }


class WaterContractTests(unittest.TestCase):
    def test_valid_water_record_is_parsed_and_round_trips(self) -> None:
        payload = make_water_payload()

        record = parse_water_record(payload)

        self.assertEqual("dimas.water.raw.v1", record.schema_version)
        self.assertEqual(25.1, record.measurements.temperature_c)
        self.assertEqual(payload, record.to_dict())

    def test_missing_measurement_uses_null_and_partial_flag(self) -> None:
        payload = make_water_payload()
        payload["measurements"]["dissolved_oxygen_mg_l"] = None
        payload["quality"]["flags"] = ["partial_measurement"]

        record = parse_water_record(payload)

        self.assertIsNone(record.measurements.dissolved_oxygen_mg_l)

    def test_missing_core_field_is_rejected(self) -> None:
        payload = make_water_payload()
        del payload["measurements"]["ph"]

        with self.assertRaisesRegex(ContractValidationError, "measurements.*ph"):
            parse_water_record(payload)

    def test_null_core_measurement_without_partial_flag_is_rejected(self) -> None:
        payload = make_water_payload()
        payload["measurements"]["ph"] = None

        with self.assertRaisesRegex(ContractValidationError, "partial_measurement"):
            parse_water_record(payload)

    def test_unknown_field_is_rejected(self) -> None:
        payload = make_water_payload()
        payload["unexpected"] = "不应被静默接受"

        with self.assertRaisesRegex(ContractValidationError, "未知字段.*unexpected"):
            parse_water_record(payload)

    def test_timestamp_must_be_utc_z(self) -> None:
        payload = make_water_payload()
        payload["observed_at"] = "2026-07-27 08:00:05"

        with self.assertRaisesRegex(ContractValidationError, "observed_at.*UTC"):
            parse_water_record(payload)

    def test_non_finite_measurement_is_rejected(self) -> None:
        payload = make_water_payload()
        payload["measurements"]["temperature_c"] = math.nan

        with self.assertRaisesRegex(ContractValidationError, "temperature_c.*有限"):
            parse_water_record(payload)


class HeartContractTests(unittest.TestCase):
    def test_valid_eight_channel_record_is_parsed(self) -> None:
        payload = make_heart_payload()

        record = parse_heart_record(payload)

        self.assertEqual(8, len(record.channels))
        self.assertEqual(
            [f"O{index:02d}" for index in range(1, 9)],
            [channel.oyster_id for channel in record.channels],
        )
        self.assertEqual(payload, record.to_dict())

    def test_channel_order_is_canonicalized_by_oyster_id(self) -> None:
        payload = make_heart_payload()
        payload["channels"].reverse()

        record = parse_heart_record(payload)

        self.assertEqual("O01", record.channels[0].oyster_id)
        self.assertEqual("O08", record.channels[-1].oyster_id)

    def test_duplicate_oyster_id_is_rejected(self) -> None:
        payload = make_heart_payload()
        payload["channels"][1]["oyster_id"] = "O01"

        with self.assertRaisesRegex(ContractValidationError, "O01至O08"):
            parse_heart_record(payload)

    def test_duplicate_sensor_channel_is_rejected(self) -> None:
        payload = make_heart_payload()
        payload["channels"][1]["sensor_channel"] = 0

        with self.assertRaisesRegex(ContractValidationError, "物理通道"):
            parse_heart_record(payload)

    def test_missing_channel_keeps_slot_with_null_values(self) -> None:
        payload = make_heart_payload()
        payload["channels"][3].update(
            {
                "bpm": None,
                "signal_quality": None,
                "status": "missing",
                "flags": ["channel_missing"],
            }
        )
        payload["quality"]["flags"] = ["partial_channels"]

        record = parse_heart_record(payload)

        self.assertEqual("missing", record.channels[3].status)
        self.assertIsNone(record.channels[3].bpm)

    def test_missing_status_cannot_keep_bpm(self) -> None:
        payload = make_heart_payload()
        payload["channels"][3].update(
            {
                "status": "missing",
                "flags": ["channel_missing"],
            }
        )
        payload["quality"]["flags"] = ["partial_channels"]

        with self.assertRaisesRegex(ContractValidationError, "missing.*空"):
            parse_heart_record(payload)

    def test_signal_quality_must_be_between_zero_and_one(self) -> None:
        payload = make_heart_payload()
        payload["channels"][0]["signal_quality"] = 1.1

        with self.assertRaisesRegex(ContractValidationError, "signal_quality.*0至1"):
            parse_heart_record(payload)

    def test_low_quality_status_requires_matching_flag(self) -> None:
        payload = copy.deepcopy(make_heart_payload())
        payload["channels"][0].update(
            {"signal_quality": 0.2, "status": "low_quality"}
        )

        with self.assertRaisesRegex(ContractValidationError, "signal_low_quality"):
            parse_heart_record(payload)


if __name__ == "__main__":
    unittest.main()
