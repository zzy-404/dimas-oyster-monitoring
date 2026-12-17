from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import unittest

from server.dimas_server.water_adapter import (
    AdapterConfig,
    VendorPayloadError,
    build_water_record,
    parse_history_payload,
)


FIXTURE = Path("tests/fixtures/mordeniot_history_page.json")


class WaterAdapterTests(unittest.TestCase):
    def load_payload(self) -> dict:
        return json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_history_values_are_paired_by_position_and_sorted(self) -> None:
        batch = parse_history_payload(self.load_payload())
        self.assertEqual(
            [187488436, 187488437],
            [item.vendor_record_id for item in batch.samples],
        )
        self.assertEqual("25.9", batch.samples[-1].values_by_id[51650].raw_value)
        self.assertEqual(2, batch.total)

    def test_mapping_uses_confirmed_units_and_keeps_tds_raw_only(self) -> None:
        sample = parse_history_payload(self.load_payload()).samples[-1]
        record = build_water_record(
            sample,
            AdapterConfig("run_001", "tank01", "mordeniot-6396", 6396),
            datetime(2026, 7, 30, 2, 38, 5, tzinfo=timezone.utc),
        )
        self.assertEqual(25.9, record.measurements.temperature_c)
        self.assertEqual(21.56, record.measurements.salinity_ppt)
        self.assertEqual(8.95, record.measurements.ph)
        self.assertEqual(7.35, record.measurements.dissolved_oxygen_mg_l)
        self.assertEqual(33.16, record.measurements.conductivity_ms_cm)
        self.assertIsNone(record.measurements.tds_mg_l)
        self.assertEqual(16585.0, record.raw_payload["auxiliary"]["tds_ppm"])
        self.assertEqual("2026-07-30T02:37:58Z", record.observed_at)

    def test_bad_single_value_becomes_partial_measurement(self) -> None:
        payload = self.load_payload()
        payload["data"]["sheet_list"][0]["ling_data"][2] = "bad"
        sample = parse_history_payload(payload).samples[-1]
        record = build_water_record(
            sample,
            AdapterConfig("run_001", "tank01", "mordeniot-6396", 6396),
            datetime(2026, 7, 30, 2, 38, 5, tzinfo=timezone.utc),
        )
        self.assertIsNone(record.measurements.dissolved_oxygen_mg_l)
        self.assertIn("partial_measurement", record.quality.flags)

    def test_length_mismatch_rejects_only_that_sheet(self) -> None:
        payload = self.load_payload()
        payload["data"]["sheet_list"][0]["ling_data"].pop()
        batch = parse_history_payload(payload)
        self.assertEqual(1, len(batch.samples))
        self.assertEqual(1, batch.rejected_count)

    def test_duplicate_parameter_id_rejects_batch(self) -> None:
        payload = self.load_payload()
        payload["data"]["passage"][1]["passage_id"] = 51645
        with self.assertRaisesRegex(VendorPayloadError, "参数编号重复"):
            parse_history_payload(payload)

    def test_missing_sheet_identifier_rejects_only_that_sheet(self) -> None:
        payload = copy.deepcopy(self.load_payload())
        payload["data"]["sheet_list"][0].pop("id")
        batch = parse_history_payload(payload)
        self.assertEqual(1, len(batch.samples))
        self.assertEqual(1, batch.rejected_count)


if __name__ == "__main__":
    unittest.main()
