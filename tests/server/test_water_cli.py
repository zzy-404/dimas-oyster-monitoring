from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.water_cli import (
    ConfigurationError,
    execute_once,
    load_runtime_config,
    run_forever,
)
from server.dimas_server.database import DimasDatabase


class FakeVendorClient:
    def list_hosts(self, *, page=1, per_page=100):
        return {
            "code": 200,
            "data": {
                "list": [
                    {
                        "id": 6396,
                        "name": "001-水质",
                        "status": "OFFLINE",
                        "collection_interval_time": 60,
                    }
                ],
                "total": 1,
            },
        }

    def get_realtime(self, host_id):
        return {
            "code": 200,
            "data": {
                "device_info": {
                    "id": host_id,
                    "collection_interval_time": 60,
                    "ts_time": "2026-07-30 10:37:58",
                    "name": "001-水质",
                    "status": "OFFLINE",
                    "time": 1785379078,
                    "voltage": 11.8,
                },
                "passage": [],
            },
        }

    def get_history(self, host_id, start_local, end_local, *, page, per_page):
        return {
            "code": 200,
            "mess": "获取成功",
            "data": {"passage": [], "sheet_list": [], "sheet_total": 0},
        }


class WaterCliTests(unittest.TestCase):
    def valid_environment(self) -> dict[str, str]:
        return {
            "DIMAS_WATER_ACCOUNT": "account",
            "DIMAS_WATER_PASSWORD": "secret",
            "DIMAS_WATER_HOST_ID": "6396",
            "DIMAS_RUN_ID": "run_001",
            "DIMAS_EXPERIMENT_START": "2026-07-30T00:00:00+08:00",
        }

    def test_missing_password_names_the_required_variable(self) -> None:
        environ = self.valid_environment()
        environ.pop("DIMAS_WATER_PASSWORD")

        with self.assertRaisesRegex(ConfigurationError, "DIMAS_WATER_PASSWORD"):
            load_runtime_config(environ)

    def test_other_required_variables_are_checked_individually(self) -> None:
        for variable in (
            "DIMAS_WATER_ACCOUNT",
            "DIMAS_WATER_HOST_ID",
            "DIMAS_RUN_ID",
            "DIMAS_EXPERIMENT_START",
        ):
            with self.subTest(variable=variable):
                environ = self.valid_environment()
                environ.pop(variable)
                with self.assertRaisesRegex(ConfigurationError, variable):
                    load_runtime_config(environ)

    def test_experiment_time_must_include_timezone(self) -> None:
        environ = self.valid_environment()
        environ["DIMAS_EXPERIMENT_START"] = "2026-07-30T00:00:00"

        with self.assertRaisesRegex(ConfigurationError, "时区"):
            load_runtime_config(environ)

    def test_defaults_are_stable_and_secrets_are_hidden_from_repr(self) -> None:
        config = load_runtime_config(self.valid_environment())

        self.assertEqual("https://userapi.mordeniot.com", config.base_url)
        self.assertEqual("tank01", config.tank_id)
        self.assertEqual(Path("data/dimas.sqlite3"), config.database_path)
        self.assertEqual(60, config.poll_seconds)
        self.assertNotIn("account", repr(config))
        self.assertNotIn("secret", repr(config))

    def test_poll_interval_cannot_exceed_platform_request_rate(self) -> None:
        environ = self.valid_environment()
        environ["DIMAS_WATER_POLL_SECONDS"] = "30"

        with self.assertRaisesRegex(ConfigurationError, "至少为60秒"):
            load_runtime_config(environ)

    def test_once_result_contains_only_sanitized_operational_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            environ = self.valid_environment()
            environ["DIMAS_DATABASE_PATH"] = str(Path(temp_dir) / "once.sqlite3")
            config = load_runtime_config(environ)

            result = execute_once(
                config,
                client=FakeVendorClient(),
                now_utc=datetime(2026, 7, 30, 2, 40, tzinfo=timezone.utc),
            )

        output = json.dumps(result, ensure_ascii=False)
        self.assertEqual("success", result["sync_status"])
        self.assertEqual("offline", result["device_status"])
        self.assertEqual(0, result["fetched_count"])
        for forbidden in (
            "account",
            "secret",
            "token",
            "Authorization",
            "DIMAS_WATER_PASSWORD",
        ):
            self.assertNotIn(forbidden, output)

    def test_long_running_collector_processes_due_windows_after_sync(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            environ = self.valid_environment()
            database_path = Path(temp_dir) / "run.sqlite3"
            environ["DIMAS_DATABASE_PATH"] = str(database_path)
            environ["DIMAS_EXPERIMENT_START"] = "2026-07-31T00:00:00Z"
            config = load_runtime_config(environ)

            exit_code = run_forever(
                config,
                client=FakeVendorClient(),
                clock=lambda: datetime(2026, 7, 31, 0, 12, tzinfo=timezone.utc),
                sleeper=lambda _: (_ for _ in ()).throw(KeyboardInterrupt()),
                output=lambda _: None,
            )

            database = DimasDatabase(database_path)
            database.initialize()
            try:
                self.assertEqual(0, exit_code)
                self.assertEqual(10, database.count_derived_rows()["minute_frames"])
                self.assertEqual(1, database.count_context_rows()["model_inputs"])
            finally:
                database.close()


if __name__ == "__main__":
    unittest.main()
