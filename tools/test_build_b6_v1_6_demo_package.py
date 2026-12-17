from __future__ import annotations

import json
from pathlib import Path

from tools import build_b6_v1_6_demo_package as demo


def test_demo_package_contains_curated_and_continuous_cases(tmp_path: Path) -> None:
    output_dir = tmp_path / "B6_v1.6"

    manifest = demo.build_demo_package(output_dir)

    assert len(manifest["curated_cases"]) == 9
    assert len(manifest["continuous_story"]) == 7
    assert manifest["continuous_story"][0]["source_case_id"] == "C07_DO_DECLINE_3"
    assert manifest["continuous_story"][-1]["source_case_id"] == "C13_AFTER_DO_RECOVERY"
    assert all(
        item["payload_schema"] == "dimas.window.v2"
        for item in manifest["curated_cases"][:-1]
    )
    assert manifest["curated_cases"][-1]["payload_schema"] == "invalid_example"
    assert (output_dir / "README_演示说明.md").is_file()
    assert (output_dir / "manifest.json").is_file()


def test_demo_payloads_are_byte_identical_copies(tmp_path: Path) -> None:
    output_dir = tmp_path / "B6_v1.6"
    manifest = demo.build_demo_package(output_dir)

    for group in ("curated_cases", "continuous_story"):
        for item in manifest[group]:
            source = demo.SOURCE_SUITE_DIR / item["source_filename"]
            generated = output_dir / item["relative_path"]
            assert generated.read_bytes() == source.read_bytes(), item["source_case_id"]


def test_written_manifest_matches_return_value(tmp_path: Path) -> None:
    output_dir = tmp_path / "B6_v1.6"

    returned = demo.build_demo_package(output_dir)
    written = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))

    assert written == returned
