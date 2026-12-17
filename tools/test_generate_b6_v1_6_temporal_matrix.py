from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]


class GenerateB6V16TemporalMatrixTest(unittest.TestCase):
    def test_matrix_covers_required_temporal_routes_and_writes_valid_json(self) -> None:
        from tools import generate_b6_v1_6_temporal_matrix as generator
        from tools.dimas_contract_v2 import evaluate_window
        from tools.test_dimas_contract_v2 import load_json

        cases = generator.build_cases()
        self.assertEqual(
            {
                "T01_NORMAL_HISTORY",
                "T02_PROGRESSIVE_DO",
                "T03_PERSISTENT_HEART",
                "T04_COMBINED_TEMP_HEART",
                "T05_TRANSIENT_WATER",
                "T06_RECOVERING_FORCED",
                "T07_INSUFFICIENT_HISTORY",
            },
            {case["case_id"] for case in cases},
        )
        expected_routes = {
            "T01_NORMAL_HISTORY": "FAST_PATH_NORMAL",
            "T02_PROGRESSIVE_DO": "FULL_ANALYSIS_WATER",
            "T03_PERSISTENT_HEART": "FULL_ANALYSIS_PHYSIO",
            "T04_COMBINED_TEMP_HEART": "FULL_ANALYSIS_COMBINED",
            "T05_TRANSIENT_WATER": "FAST_PATH_NORMAL",
            "T06_RECOVERING_FORCED": "FULL_ANALYSIS_FORCED",
            "T07_INSUFFICIENT_HISTORY": "FAST_PATH_NORMAL",
        }
        schema = Draft202012Validator(
            load_json(ROOT / "schemas" / "dimas_window_v2.schema.json"),
            format_checker=FormatChecker(),
        )
        for case in cases:
            errors = list(schema.iter_errors(case["payload"]))
            self.assertEqual([], [error.message for error in errors], case["case_id"])
            self.assertEqual(
                expected_routes[case["case_id"]],
                evaluate_window(case["payload"])["analysis_route"],
                case["case_id"],
            )

        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "matrix"
            normal_path = Path(tmp) / "normal.json"
            manifest = generator.write_cases(output_dir, normal_path)
            self.assertEqual(7, len(manifest))
            self.assertTrue(normal_path.exists())
            self.assertTrue((output_dir / "manifest.json").exists())
            self.assertEqual(7, len(list(output_dir.glob("T*.json"))))


if __name__ == "__main__":
    unittest.main()
