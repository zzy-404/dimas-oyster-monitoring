from __future__ import annotations

import tempfile
import unittest
from pathlib import Path


class BaselineContinuousModelBuilderTest(unittest.TestCase):
    def test_builds_all_baseline_models_with_current_variables(self) -> None:
        from build_baseline_continuous_models import (
            BASELINE_CONFIGS,
            END_NODE_TITLES_BY_DEST,
            FINAL_VISIBLE_FIELDS,
            FORBIDDEN_TERMS,
            PYTHON_DEST_NAMES,
            build_all,
            extract_end_node_variables,
        )

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            generated = build_all(out_dir=out_dir)

            expected_names = {config.dest_name for config in BASELINE_CONFIGS} | set(PYTHON_DEST_NAMES)
            self.assertEqual({path.name for path in generated}, expected_names)

            for path in generated:
                text = path.read_text(encoding="utf-8")
                for term in FORBIDDEN_TERMS:
                    self.assertNotIn(term, text, msg=f"{path.name} still contains {term}")

                self.assertIn("water_temp", text)
                self.assertIn("salinity", text)
                self.assertIn("ph_value", text)
                self.assertIn("oyster_heart_rate", text)

            for config in BASELINE_CONFIGS:
                text = (out_dir / config.dest_name).read_text(encoding="utf-8").replace("\r\n", "\n")
                for title in END_NODE_TITLES_BY_DEST[config.dest_name]:
                    self.assertEqual(
                        extract_end_node_variables(text, title),
                        FINAL_VISIBLE_FIELDS,
                        msg=f"{config.dest_name} end node {title} has inconsistent outputs",
                    )

    def test_baseline_identity_is_preserved(self) -> None:
        from build_baseline_continuous_models import build_all

        with tempfile.TemporaryDirectory() as tmp:
            generated = {path.name: path.read_text(encoding="utf-8") for path in build_all(Path(tmp))}

        self.assertIn("Baseline_1_IoT_threshold", generated["Baseline_1_IoT-v0.4-continuous.yml"])
        self.assertIn("B4_single_llm_no_rag", generated["Baseline_4_Single_LLM-v0.4-continuous.yml"])
        self.assertIn("B5_single_llm_rag", generated["Baseline_5_LLM_RAG-v0.4-continuous.yml"])
        self.assertNotIn("return {{", generated["Baseline_4_Single_LLM-v0.4-continuous.yml"])
        self.assertNotIn("simple_output = {{", generated["Baseline_4_Single_LLM-v0.4-continuous.yml"])
        self.assertNotIn("return {{", generated["Baseline_5_LLM_RAG-v0.4-continuous.yml"])
        self.assertNotIn("simple_output = {{", generated["Baseline_5_LLM_RAG-v0.4-continuous.yml"])
        self.assertIn("MODEL_NAME = \"B2_ClassicalML_v0.4_continuous\"", generated["baseline_2_classical_ml_v0.4_continuous.py"])
        self.assertIn("MODEL_NAME = \"B3_LSTM_AE_v0.4_continuous\"", generated["baseline_3_lstm_autoencoder_v0.4_continuous.py"])

    def test_embedded_code_nodes_run_on_sample_inputs(self) -> None:
        from build_baseline_continuous_models import B1_CODE, B4_PARSER_CODE, B5_PARSER_CODE, FINAL_VISIBLE_FIELDS

        sample = [{
            "timestamp": "2026-06-24 10:00:00",
            "water_temp": 25,
            "salinity": 24,
            "ph_value": 8.0,
            "oyster_heart_rate": 32,
            "conductivity": 40,
            "tds": 25000,
            "heart_rate_quality": 0.9,
            "event_label": "none",
        }]

        namespace: dict[str, object] = {}
        exec(B1_CODE, namespace)
        b1_result = namespace["main"](sample)
        self.assertEqual(b1_result["risk_level"], "normal")
        self.assertEqual(set(b1_result).issuperset(FINAL_VISIBLE_FIELDS), True)

        namespace = {}
        exec(B4_PARSER_CODE, namespace)
        b4_result = namespace["main"](
            '{"risk_level":"normal","risk_type":"none","confidence":0.8,"evidence":[],"unsupported_claims":[]}'
        )
        self.assertEqual(b4_result["final_route"], "BASELINE_SINGLE_LLM_FINAL")

        namespace = {}
        exec(B5_PARSER_CODE, namespace)
        b5_result = namespace["main"](
            '{"risk_level":"watch","risk_type":"water_quality_shift","confidence":0.7,"evidence":[],"unsupported_claims":[]}'
        )
        self.assertEqual(b5_result["risk_level"], "watch")


if __name__ == "__main__":
    unittest.main()
