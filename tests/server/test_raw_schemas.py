from __future__ import annotations

import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator

from server.dimas_server.contracts import (
    CHANNEL_FIELDS,
    HEART_TOP_LEVEL_FIELDS,
    OYSTER_IDS,
    WATER_MEASUREMENT_FIELDS,
    WATER_TOP_LEVEL_FIELDS,
)
from server.dimas_server.heart_adapter import EDGE_TOP_LEVEL_FIELDS
from server.dimas_server.optical_capture_archive import (
    BASE_FILE_FIELDS,
    CAPTURE_SUMMARY_FIELDS,
    CHANNEL_MAP_FIELDS,
    DEVICE_FIELDS,
    MANIFEST_SCHEMA_VERSION,
    MANIFEST_TOP_LEVEL_FIELDS,
    RAW_CSV_FIELDS,
    SAMPLE_FILE_FIELDS,
    TIMING_FIELDS,
)
from tests.server.test_optical_capture_archive import (
    create_capture_directory,
    manifest_config,
)
import tempfile


ROOT = Path(__file__).resolve().parents[2]


class RawSchemaTests(unittest.TestCase):
    def load_schema(self, name: str) -> dict:
        path = ROOT / "schemas" / name
        return json.loads(path.read_text(encoding="utf-8"))

    def test_water_schema_fields_match_parser_contract(self) -> None:
        schema = self.load_schema("dimas_water_raw_v1.schema.json")

        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(WATER_TOP_LEVEL_FIELDS), set(schema["required"]))
        measurement = schema["$defs"]["measurements"]
        self.assertFalse(measurement["additionalProperties"])
        self.assertEqual(
            set(WATER_MEASUREMENT_FIELDS), set(measurement["required"])
        )

    def test_heart_schema_fields_match_parser_contract(self) -> None:
        schema = self.load_schema("dimas_heart_raw_v1.schema.json")

        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(HEART_TOP_LEVEL_FIELDS), set(schema["required"]))
        channel = schema["$defs"]["channel"]
        self.assertFalse(channel["additionalProperties"])
        self.assertEqual(set(CHANNEL_FIELDS), set(channel["required"]))
        self.assertEqual(list(OYSTER_IDS), channel["properties"]["oyster_id"]["enum"])

    def test_edge_heart_result_schema_matches_adapter_boundary(self) -> None:
        schema = self.load_schema("dimas_heart_edge_result_v1.schema.json")

        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(EDGE_TOP_LEVEL_FIELDS), set(schema["required"]))
        channel = schema["$defs"]["channel"]
        self.assertFalse(channel["additionalProperties"])
        self.assertNotIn("prox_raw", channel["properties"])
        self.assertNotIn("als_raw", channel["properties"])
        self.assertNotIn("white_raw", channel["properties"])

    def test_optical_capture_manifest_schema_matches_archive_boundary(self) -> None:
        schema = self.load_schema(
            "dimas_heart_optical_capture_manifest_v1.schema.json"
        )

        self.assertEqual(MANIFEST_SCHEMA_VERSION, schema["properties"]["schema_version"]["const"])
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(MANIFEST_TOP_LEVEL_FIELDS), set(schema["required"]))
        self.assertEqual(
            list(RAW_CSV_FIELDS),
            [
                item["const"]
                for item in schema["properties"]["raw_csv_fields"]["prefixItems"]
            ],
        )
        self.assertEqual(
            set(DEVICE_FIELDS), set(schema["$defs"]["device"]["required"])
        )
        self.assertEqual(
            set(CHANNEL_MAP_FIELDS),
            set(schema["$defs"]["channel_map_item"]["required"]),
        )
        self.assertEqual(
            set(TIMING_FIELDS), set(schema["$defs"]["timing"]["required"])
        )
        self.assertEqual(
            set(CAPTURE_SUMMARY_FIELDS),
            set(schema["$defs"]["capture_summary"]["required"]),
        )
        self.assertEqual(
            set(BASE_FILE_FIELDS), set(schema["$defs"]["base_file"]["required"])
        )
        self.assertEqual(
            set(SAMPLE_FILE_FIELDS),
            set(schema["$defs"]["sample_file"]["required"]),
        )
        serialized = json.dumps(schema, ensure_ascii=False).lower()
        self.assertNotIn('"bpm"', serialized)
        self.assertNotIn('"signal_quality"', serialized)

    def test_generated_optical_manifest_validates_against_json_schema(self) -> None:
        schema = self.load_schema(
            "dimas_heart_optical_capture_manifest_v1.schema.json"
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            capture_dir = create_capture_directory(Path(temp_dir))
            from server.dimas_server.optical_capture_archive import (
                create_capture_manifest,
            )

            manifest = create_capture_manifest(capture_dir, manifest_config())
        errors = sorted(
            Draft202012Validator(schema).iter_errors(manifest),
            key=lambda error: list(error.absolute_path),
        )
        self.assertEqual([], errors)


if __name__ == "__main__":
    unittest.main()
