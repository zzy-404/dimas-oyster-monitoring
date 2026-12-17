from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.replay_catalog import ReplayCatalog, ReplayCatalogError


MANIFEST = Path("demo_data/B6_v1.6/manifest.json")


class ReplayCatalogTests(unittest.TestCase):
    def test_real_catalog_lists_only_valid_curated_v2_cases(self) -> None:
        catalog = ReplayCatalog(MANIFEST)

        cases = catalog.list_cases()

        self.assertEqual(8, len(cases))
        self.assertNotIn("I02_SCHEMA_ERROR", {case.case_id for case in cases})
        self.assertTrue(all(case.payload_schema == "dimas.window.v2" for case in cases))

    def test_case_payload_is_hash_verified_and_forced_to_replay(self) -> None:
        catalog = ReplayCatalog(MANIFEST)

        case, payload = catalog.load_case("C10_DO_DECLINE_6")

        self.assertEqual("C10_DO_DECLINE_6", case.case_id)
        self.assertEqual("replay", payload["data_source"])
        self.assertEqual(case.window_id, payload["window_id"])

    def test_changed_payload_is_rejected_by_manifest_hash(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            payload_path = root / "case.json"
            payload_path.write_text(
                json.dumps(
                    {
                        "schema_version": "dimas.window.v2",
                        "window_id": "window-test",
                        "data_source": "live",
                    }
                ),
                encoding="utf-8",
            )
            manifest = self.write_manifest(root, "case.json", "0" * 64)

            with self.assertRaisesRegex(ReplayCatalogError, "哈希"):
                ReplayCatalog(manifest)

    def test_relative_path_cannot_escape_demo_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            outside = root.parent / "outside-replay.json"
            outside.write_text("{}", encoding="utf-8")
            digest = hashlib.sha256(outside.read_bytes()).hexdigest()
            manifest = self.write_manifest(root, "../outside-replay.json", digest)
            try:
                with self.assertRaisesRegex(ReplayCatalogError, "目录"):
                    ReplayCatalog(manifest)
            finally:
                outside.unlink(missing_ok=True)

    @staticmethod
    def write_manifest(root: Path, relative_path: str, digest: str) -> Path:
        manifest = root / "manifest.json"
        manifest.write_text(
            json.dumps(
                {
                    "curated_cases": [
                        {
                            "source_case_id": "CASE_TEST",
                            "relative_path": relative_path,
                            "payload_schema": "dimas.window.v2",
                            "expected_entry_route": "FAST_PATH_NORMAL",
                            "verified_status": "normal",
                            "verified_risk_type": "none",
                            "needs_human_review": False,
                            "display_focus": "测试",
                            "source_sha256": digest,
                        }
                    ]
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return manifest


if __name__ == "__main__":
    unittest.main()
