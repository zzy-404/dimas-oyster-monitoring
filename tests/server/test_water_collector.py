from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from server.dimas_server.database import DimasDatabase
from server.dimas_server.water_collector import WaterCollector, WaterCollectorConfig
from server.dimas_server.water_vendor import VendorApiError


FIXTURE = Path("tests/fixtures/mordeniot_history_page.json")
REALTIME_FIXTURE = Path("tests/fixtures/mordeniot_realtime.json")


class FakeVendorClient:
    def __init__(
        self,
        *,
        history_pages: list[dict | Exception] | None = None,
        realtime: dict | Exception | None = None,
        hosts: dict | Exception | None = None,
    ) -> None:
        self.history_pages = list(history_pages or [])
        self.realtime = realtime
        self.hosts = hosts
        self.history_calls: list[dict] = []

    def get_history(self, host_id, start_local, end_local, *, page, per_page):
        self.history_calls.append(
            {
                "host_id": host_id,
                "start_local": start_local,
                "end_local": end_local,
                "page": page,
                "per_page": per_page,
            }
        )
        value = self.history_pages.pop(0)
        if isinstance(value, Exception):
            raise value
        return copy.deepcopy(value)

    def get_realtime(self, host_id):
        if isinstance(self.realtime, Exception):
            raise self.realtime
        return copy.deepcopy(self.realtime)

    def list_hosts(self, *, page=1, per_page=100):
        if isinstance(self.hosts, Exception):
            raise self.hosts
        return copy.deepcopy(self.hosts)


def load_history() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def empty_history() -> dict:
    payload = load_history()
    payload["data"]["sheet_list"] = []
    payload["data"]["sheet_total"] = 0
    return payload


class WaterCollectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = DimasDatabase(Path(self.temp_dir.name) / "collector.sqlite3")
        self.database.initialize()
        self.experiment_start = datetime(2026, 7, 30, 2, 35, tzinfo=timezone.utc)
        self.now = datetime(2026, 7, 30, 2, 40, tzinfo=timezone.utc)

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def build_collector(
        self,
        client: FakeVendorClient,
        *,
        experiment_start: datetime | None = None,
        per_page: int = 100,
        sleeps: list[float] | None = None,
    ) -> WaterCollector:
        sleep_values = sleeps if sleeps is not None else []
        return WaterCollector(
            client,
            self.database,
            WaterCollectorConfig(
                source_id="mordeniot-6396",
                run_id="run_001",
                tank_id="tank01",
                device_id="mordeniot-6396",
                host_id=6396,
                experiment_start=experiment_start or self.experiment_start,
                per_page=per_page,
                page_spacing_seconds=0.1,
            ),
            sleeper=sleep_values.append,
        )

    def test_first_history_query_starts_at_experiment_boundary(self) -> None:
        client = FakeVendorClient(history_pages=[empty_history()])

        self.build_collector(client).sync_history(self.now)

        self.assertEqual(
            self.experiment_start,
            client.history_calls[0]["start_local"].astimezone(timezone.utc),
        )

    def test_existing_record_moves_start_to_latest_minus_overlap(self) -> None:
        client = FakeVendorClient(history_pages=[load_history(), empty_history()])
        collector = self.build_collector(
            client,
            experiment_start=datetime(2026, 7, 30, 2, 0, tzinfo=timezone.utc),
        )
        collector.sync_history(self.now)

        collector.sync_history(self.now + timedelta(minutes=20))

        self.assertEqual(
            datetime(2026, 7, 30, 2, 27, 58, tzinfo=timezone.utc),
            client.history_calls[1]["start_local"].astimezone(timezone.utc),
        )

    def test_two_pages_are_merged_and_written_in_time_order(self) -> None:
        payload = load_history()
        newest, oldest = payload["data"]["sheet_list"]
        first_page = copy.deepcopy(payload)
        first_page["data"]["sheet_list"] = [newest]
        first_page["data"]["sheet_total"] = 2
        second_page = copy.deepcopy(payload)
        second_page["data"]["sheet_list"] = [oldest]
        second_page["data"]["sheet_total"] = 2
        sleeps: list[float] = []
        client = FakeVendorClient(history_pages=[first_page, second_page])

        summary = self.build_collector(
            client, per_page=1, sleeps=sleeps
        ).sync_history(self.now)
        records = self.database.fetch_water_records(
            "run_001",
            "tank01",
            self.experiment_start,
            self.now,
        )

        self.assertEqual(2, summary.fetched_count)
        self.assertEqual(2, summary.inserted_count)
        self.assertEqual(0, summary.duplicate_count)
        self.assertEqual(2, summary.page_count)
        self.assertEqual([0.1], sleeps)
        self.assertEqual(
            ["mordeniot:6396:187488436", "mordeniot:6396:187488437"],
            [record.record_id for record in records],
        )

    def test_repeat_sync_reuses_first_received_time_and_is_duplicate(self) -> None:
        client = FakeVendorClient(history_pages=[load_history(), load_history()])
        collector = self.build_collector(client)

        first = collector.sync_history(self.now)
        second = collector.sync_history(self.now + timedelta(minutes=1))

        self.assertEqual(2, first.inserted_count)
        self.assertEqual(0, second.inserted_count)
        self.assertEqual(2, second.duplicate_count)
        self.assertEqual(2, self.database.count_rows()["water_observations"])

    def test_records_before_experiment_start_are_filtered(self) -> None:
        boundary = datetime(2026, 7, 30, 2, 37, tzinfo=timezone.utc)
        client = FakeVendorClient(history_pages=[load_history()])

        summary = self.build_collector(
            client, experiment_start=boundary
        ).sync_history(self.now)

        self.assertEqual(2, summary.fetched_count)
        self.assertEqual(1, summary.inserted_count)

    def test_bad_sheet_is_rejected_without_losing_valid_sheet(self) -> None:
        payload = load_history()
        payload["data"]["sheet_list"][0]["ling_data"].pop()
        client = FakeVendorClient(history_pages=[payload])

        summary = self.build_collector(client).sync_history(self.now)

        self.assertEqual("partial", summary.status)
        self.assertEqual(1, summary.rejected_count)
        self.assertEqual(1, summary.inserted_count)

    def test_vendor_error_categories_update_auditable_status(self) -> None:
        cases = (
            ("rate_limited", "rate_limited"),
            ("auth_failed", "auth_failed"),
            ("network_error", "failed"),
        )
        for category, expected_status in cases:
            with self.subTest(category=category):
                client = FakeVendorClient(
                    history_pages=[
                        VendorApiError(category, retryable=category != "auth_failed")
                    ]
                )
                summary = self.build_collector(client).sync_history(self.now)
                source_status = self.database.fetch_source_status("mordeniot-6396")
                self.assertEqual(expected_status, summary.status)
                self.assertEqual(expected_status, source_status.sync_status)
                self.assertEqual(category, source_status.last_error_category)

        self.assertEqual(3, self.database.count_sync_rows()["source_sync_attempts"])

    def test_realtime_offline_updates_status_without_water_insert(self) -> None:
        realtime = json.loads(REALTIME_FIXTURE.read_text(encoding="utf-8"))
        client = FakeVendorClient(realtime=realtime)

        summary = self.build_collector(client).sync_realtime(self.now)
        status = self.database.fetch_source_status("mordeniot-6396")

        self.assertEqual("offline", summary.status)
        self.assertEqual("ok", status.sync_status)
        self.assertEqual("OFFLINE", status.platform_status)
        self.assertEqual(0, self.database.count_rows()["water_observations"])

    def test_before_experiment_start_writes_zero_success_without_request(self) -> None:
        future_start = self.now + timedelta(hours=1)
        client = FakeVendorClient(history_pages=[])

        summary = self.build_collector(
            client, experiment_start=future_start
        ).sync_history(self.now)

        self.assertEqual("success", summary.status)
        self.assertEqual(0, summary.fetched_count)
        self.assertEqual([], client.history_calls)
        self.assertEqual(1, self.database.count_sync_rows()["source_sync_attempts"])

    def test_host_sync_requires_exact_target_and_updates_device_name(self) -> None:
        client = FakeVendorClient(
            hosts={
                "code": 200,
                "data": {
                    "list": [
                        {
                            "id": 6396,
                            "name": "001-水质",
                            "status": "ONLINE",
                            "collection_interval_time": 60,
                        }
                    ],
                    "total": 1,
                },
            }
        )

        summary = self.build_collector(client).sync_hosts(self.now)
        status = self.database.fetch_source_status("mordeniot-6396")

        self.assertEqual("success", summary.status)
        self.assertEqual("001-水质", status.device_name)
        self.assertEqual("ONLINE", status.platform_status)


if __name__ == "__main__":
    unittest.main()
