from __future__ import annotations

import csv
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from server.dimas_server.optical_capture_archive import (
    MANIFEST_SCHEMA_VERSION,
    CaptureManifestConfig,
    OpticalCaptureArchiveError,
    create_capture_manifest,
    main,
    verify_capture_manifest,
)


CSV_FIELDS = (
    "received_at_utc",
    "sample_time_us",
    "frame_seq",
    "mux_channel",
    "oyster_id",
    "prox_raw",
    "als_raw",
    "white_raw",
    "status",
)


def manifest_config() -> CaptureManifestConfig:
    return CaptureManifestConfig(
        capture_id="pretest-20260901-001",
        run_id="pretest_001",
        tank_id="tank01",
        device_id="esp32-heart-01",
        firmware_version="dimas-vcnl4040-8ch-pretest-0.2",
        board_model="esp32-s3-devkitc-1",
        serial_baud=115_200,
    )


def _sample_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for frame_seq in range(2):
        for channel in range(8):
            rows.append(
                {
                    "received_at_utc": (
                        f"2026-09-01T01:00:0{frame_seq}.{channel:03d}Z"
                    ),
                    "sample_time_us": frame_seq * 100_000 + channel * 500,
                    "frame_seq": frame_seq,
                    "mux_channel": channel,
                    "oyster_id": f"O{channel + 1:02d}",
                    "prox_raw": 12_000 + channel,
                    "als_raw": 10 + channel,
                    "white_raw": 20 + channel,
                    "status": "ok",
                }
            )
    return rows


def _summary(row_count: int = 16) -> dict[str, object]:
    return {
        "status": "pass",
        "reasons": [],
        "criteria": {
            "minimum_duration_seconds": 0,
            "minimum_sample_rate_hz": 9.5,
            "maximum_non_ok_rate": 0.001,
        },
        "summary": {
            "row_count": row_count,
            "frame_count": 2,
            "complete_frame_count": 2,
            "frame_sequence_gap_count": 0,
            "frame_order_error_count": 0,
            "duplicate_channel_row_count": 0,
            "time_reversal_count": 0,
            "duration_seconds": 0.1035,
            "overall_non_ok_count": 0,
            "overall_non_ok_rate": 0,
            "channels": {
                f"O{channel + 1:02d}": {
                    "mux_channel": channel,
                    "row_count": 2,
                    "ok_count": 2,
                    "non_ok_count": 0,
                    "sample_rate_hz": 10.0,
                    "time_reversal_count": 0,
                }
                for channel in range(8)
            },
            "invalid_line_count": 0,
            "metadata_line_count": 2,
            "firmware_warning_count": 0,
            "firmware_fatal_count": 0,
        },
        "capture_interrupted": False,
    }


def create_capture_directory(root: Path) -> Path:
    capture_dir = root / "capture_20260901_010000"
    samples_dir = capture_dir / "samples"
    samples_dir.mkdir(parents=True)
    with (samples_dir / "part_000.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(_sample_rows())
    (capture_dir / "diagnostics.log").write_text(
        "2026-09-01T01:00:00.000Z\tINFO\t"
        "# firmware=dimas-vcnl4040-8ch-pretest-0.2\n"
        "2026-09-01T01:00:00.001Z\tINFO\t"
        "# channel_map=0:O01,1:O02,2:O03,3:O04,"
        "4:O05,5:O06,6:O07,7:O08\n",
        encoding="utf-8",
    )
    (capture_dir / "summary.json").write_text(
        json.dumps(_summary(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return capture_dir


class OpticalCaptureArchiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_manifest_is_deterministic_and_contains_raw_provenance(self) -> None:
        capture_dir = create_capture_directory(self.root)

        first = create_capture_manifest(capture_dir, manifest_config())
        first_bytes = (capture_dir / "manifest.json").read_bytes()
        second = create_capture_manifest(capture_dir, manifest_config())

        self.assertEqual(first, second)
        self.assertEqual(first_bytes, (capture_dir / "manifest.json").read_bytes())
        self.assertEqual(MANIFEST_SCHEMA_VERSION, first["schema_version"])
        self.assertEqual("not_computed", first["algorithm_status"])
        self.assertEqual("raw_optical_counts_only", first["data_semantics"])
        self.assertEqual(
            "diagnostics_log", first["device"]["firmware_version_source"]
        )
        self.assertEqual(
            "operator_declared", first["device"]["device_id_source"]
        )
        self.assertEqual(
            "operator_declared", first["device"]["board_model_source"]
        )
        self.assertEqual(
            "capture_configuration", first["device"]["serial_baud_source"]
        )
        self.assertEqual(
            [{"mux_channel": index, "oyster_id": f"O{index + 1:02d}"}
             for index in range(8)],
            first["channel_map"],
        )
        self.assertEqual(0, first["timing"]["first_sample_time_us"])
        self.assertEqual(103_500, first["timing"]["last_sample_time_us"])
        self.assertEqual(16, first["capture_summary"]["row_count"])
        sample_file = next(
            item for item in first["files"]
            if item["role"] == "raw_optical_samples"
        )
        self.assertEqual(16, sample_file["data_row_count"])
        self.assertEqual(64, len(sample_file["sha256"]))
        serialized = json.dumps(first, ensure_ascii=False)
        self.assertNotIn('"bpm"', serialized.lower())
        self.assertNotIn('"signal_quality"', serialized.lower())

    def test_copied_capture_passes_jetson_side_verification(self) -> None:
        capture_dir = create_capture_directory(self.root)
        create_capture_manifest(capture_dir, manifest_config())
        transferred = self.root / "jetson-transfer" / capture_dir.name
        shutil.copytree(capture_dir, transferred)

        result = verify_capture_manifest(transferred)

        self.assertEqual("verified", result["status"])
        self.assertEqual("pretest-20260901-001", result["capture_id"])
        self.assertEqual(16, result["row_count"])

    def test_verification_detects_modified_sample_file(self) -> None:
        capture_dir = create_capture_directory(self.root)
        create_capture_manifest(capture_dir, manifest_config())
        sample_path = capture_dir / "samples" / "part_000.csv"
        sample_path.write_text(
            sample_path.read_text(encoding="utf-8").replace("12000", "12001", 1),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(OpticalCaptureArchiveError, "SHA-256"):
            verify_capture_manifest(capture_dir)

    def test_verification_detects_missing_and_unexpected_files(self) -> None:
        missing_dir = create_capture_directory(self.root / "missing")
        create_capture_manifest(missing_dir, manifest_config())
        (missing_dir / "diagnostics.log").unlink()
        with self.assertRaisesRegex(OpticalCaptureArchiveError, "缺失文件"):
            verify_capture_manifest(missing_dir)

        extra_dir = create_capture_directory(self.root / "extra")
        create_capture_manifest(extra_dir, manifest_config())
        (extra_dir / "notes.txt").write_text("未纳入清单", encoding="utf-8")
        with self.assertRaisesRegex(OpticalCaptureArchiveError, "未预期文件"):
            verify_capture_manifest(extra_dir)

        nested_manifest_dir = create_capture_directory(self.root / "nested")
        create_capture_manifest(nested_manifest_dir, manifest_config())
        nested_path = nested_manifest_dir / "notes" / "manifest.json"
        nested_path.parent.mkdir()
        nested_path.write_text("额外文件", encoding="utf-8")
        with self.assertRaisesRegex(OpticalCaptureArchiveError, "未预期文件"):
            verify_capture_manifest(nested_manifest_dir)

    def test_creation_rejects_non_raw_csv_header(self) -> None:
        capture_dir = create_capture_directory(self.root)
        sample_path = capture_dir / "samples" / "part_000.csv"
        sample_path.write_text(
            sample_path.read_text(encoding="utf-8").replace(
                "prox_raw,als_raw,white_raw", "bpm,signal_quality,white_raw", 1
            ),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(OpticalCaptureArchiveError, "CSV表头"):
            create_capture_manifest(capture_dir, manifest_config())

    def test_creation_rejects_channel_mapping_mismatch(self) -> None:
        capture_dir = create_capture_directory(self.root)
        sample_path = capture_dir / "samples" / "part_000.csv"
        sample_path.write_text(
            sample_path.read_text(encoding="utf-8").replace("0,O01", "0,O02", 1),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(OpticalCaptureArchiveError, "通道映射"):
            create_capture_manifest(capture_dir, manifest_config())

    def test_creation_rejects_summary_row_count_mismatch(self) -> None:
        capture_dir = create_capture_directory(self.root)
        (capture_dir / "summary.json").write_text(
            json.dumps(_summary(row_count=15), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(OpticalCaptureArchiveError, "汇总行数"):
            create_capture_manifest(capture_dir, manifest_config())

    def test_failed_partial_channel_capture_is_still_archivable(self) -> None:
        capture_dir = create_capture_directory(self.root)
        sample_path = capture_dir / "samples" / "part_000.csv"
        with sample_path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        rows = [row for row in rows if row["oyster_id"] != "O08"]
        with sample_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        summary = _summary(row_count=14)
        summary["status"] = "fail"
        summary["reasons"] = ["missing_channel"]
        summary["summary"]["channels"]["O08"] = {
            "mux_channel": 7,
            "row_count": 0,
            "ok_count": 0,
            "non_ok_count": 0,
            "sample_rate_hz": None,
            "time_reversal_count": 0,
        }
        summary["summary"]["duration_seconds"] = 0.103
        (capture_dir / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        manifest = create_capture_manifest(capture_dir, manifest_config())

        self.assertEqual("fail", manifest["capture_summary"]["capture_status"])
        self.assertEqual(14, manifest["capture_summary"]["row_count"])
        self.assertEqual("not_computed", manifest["algorithm_status"])
        self.assertEqual("verified", verify_capture_manifest(capture_dir)["status"])

    def test_creation_rejects_firmware_mismatch(self) -> None:
        capture_dir = create_capture_directory(self.root)
        config = CaptureManifestConfig(
            capture_id="pretest-20260901-001",
            run_id="pretest_001",
            tank_id="tank01",
            device_id="esp32-heart-01",
            firmware_version="wrong-firmware",
            board_model="esp32-s3-devkitc-1",
            serial_baud=115_200,
        )

        with self.assertRaisesRegex(OpticalCaptureArchiveError, "固件版本"):
            create_capture_manifest(capture_dir, config)

    def test_verification_rejects_manifest_claiming_computed_algorithm(self) -> None:
        capture_dir = create_capture_directory(self.root)
        create_capture_manifest(capture_dir, manifest_config())
        manifest_path = capture_dir / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["algorithm_status"] = "computed"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        with self.assertRaisesRegex(OpticalCaptureArchiveError, "not_computed"):
            verify_capture_manifest(capture_dir)

    def test_command_line_create_and_verify_round_trip(self) -> None:
        capture_dir = create_capture_directory(self.root)
        stdout = io.StringIO()

        with redirect_stdout(stdout):
            create_status = main(
                [
                    "create",
                    str(capture_dir),
                    "--capture-id",
                    "pretest-20260901-001",
                    "--run-id",
                    "pretest_001",
                    "--device-id",
                    "esp32-heart-01",
                    "--firmware-version",
                    "dimas-vcnl4040-8ch-pretest-0.2",
                    "--board-model",
                    "esp32-s3-devkitc-1",
                ]
            )
            verify_status = main(["verify", str(capture_dir)])

        self.assertEqual(0, create_status)
        self.assertEqual(0, verify_status)
        self.assertIn("清单已生成", stdout.getvalue())
        self.assertIn("复核通过", stdout.getvalue())

    def test_command_line_returns_nonzero_for_tampered_archive(self) -> None:
        capture_dir = create_capture_directory(self.root)
        create_capture_manifest(capture_dir, manifest_config())
        (capture_dir / "samples" / "part_000.csv").write_text(
            "tampered", encoding="utf-8"
        )
        stderr = io.StringIO()

        with redirect_stderr(stderr):
            status = main(["verify", str(capture_dir)])

        self.assertEqual(2, status)
        self.assertIn("归档失败", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
