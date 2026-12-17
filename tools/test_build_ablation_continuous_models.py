from __future__ import annotations

import tempfile
import unittest
from pathlib import Path


class AblationContinuousModelBuilderTest(unittest.TestCase):
    def test_builds_four_ablation_models_with_unified_outputs(self) -> None:
        from build_ablation_continuous_models import (
            END_NODE_TITLES,
            FINAL_VISIBLE_FIELDS,
            FORBIDDEN_TERMS,
            MODEL_CONFIGS,
            build_all,
            extract_end_node_variables,
        )

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            generated = build_all(out_dir=out_dir)

            self.assertEqual(
                {path.name for path in generated},
                {config.dest_name for config in MODEL_CONFIGS},
            )

            for path in generated:
                text = path.read_text(encoding="utf-8")

                for term in FORBIDDEN_TERMS:
                    self.assertNotIn(term, text, msg=f"{path.name} still contains {term}")

                for title in END_NODE_TITLES:
                    self.assertEqual(
                        extract_end_node_variables(text, title),
                        FINAL_VISIBLE_FIELDS,
                        msg=f"{path.name} end node {title} has inconsistent outputs",
                    )

                self.assertNotIn("title: 输出 2", text)
                self.assertNotIn("title: 输出 3", text)
                self.assertNotIn("title: 输出 5", text)
                self.assertIn("event_label", text)
                self.assertIn("conductivity", text)
                self.assertIn("tds", text)

    def test_ablation_identity_is_preserved(self) -> None:
        from build_ablation_continuous_models import build_all

        with tempfile.TemporaryDirectory() as tmp:
            generated = {path.name: path.read_text(encoding="utf-8") for path in build_all(Path(tmp))}

        self.assertIn("A1 keeps global, non-domain-isolated context", generated["A1-NoDomainIsolation-v0.4-continuous.yml"])
        self.assertIn("heart_rate_available", generated["A2-NoHeartRate-v0.4-continuous.yml"])
        self.assertIn("Heart-rate evidence is unavailable", generated["A2-NoHeartRate-v0.4-continuous.yml"])
        self.assertIn("disabled_case_retrieval", generated["A2-NoHeartRate-v0.4-continuous.yml"])
        self.assertIn("Sensor Plausibility Analyst is disabled in A3-NoSensorPlausibility", generated["A3-NoSensorPlausibility-v0.4-continuous.yml"])
        self.assertIn("disabled_sensor_retrieval", generated["A3-NoSensorPlausibility-v0.4-continuous.yml"])
        self.assertIn("case_memory_available = False", generated["A4-NoEpisodicMemory-v0.4-continuous.yml"])
        self.assertIn("disabled_case_retrieval", generated["A4-NoEpisodicMemory-v0.4-continuous.yml"])


if __name__ == "__main__":
    unittest.main()
