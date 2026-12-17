"""水质历史补采、幂等入库和数据源状态编排。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import time
from typing import Any, Callable, Mapping, Sequence

from .aggregation import parse_utc_text, require_utc, utc_text
from .database import DimasDatabase, RecordConflictError
from .sync_state import SourceStatus, SyncAttempt
from .water_adapter import (
    AdapterConfig,
    VendorPayloadError,
    VendorWaterSample,
    build_water_record,
    parse_history_payload,
    parse_platform_local_time,
)
from .water_vendor import MordeniotClient, SHANGHAI, VendorApiError


@dataclass(frozen=True, slots=True)
class WaterCollectorConfig:
    source_id: str
    run_id: str
    tank_id: str
    device_id: str
    host_id: int
    experiment_start: datetime
    overlap_minutes: int = 10
    per_page: int = 100
    page_spacing_seconds: float = 6.1

    def __post_init__(self) -> None:
        if not all((self.source_id, self.run_id, self.device_id)):
            raise ValueError("采集器编号、实验批次和设备编号不能为空")
        if self.tank_id != "tank01":
            raise ValueError("当前单缸协议的tank_id必须是tank01")
        if self.experiment_start.tzinfo is None:
            raise ValueError("实验开始时间必须带时区")
        if (
            isinstance(self.host_id, bool)
            or not isinstance(self.host_id, int)
            or self.host_id <= 0
        ):
            raise ValueError("主机编号必须是正整数")
        if (
            isinstance(self.overlap_minutes, bool)
            or not isinstance(self.overlap_minutes, int)
            or self.overlap_minutes < 0
        ):
            raise ValueError("重叠分钟数必须是非负整数")
        if (
            isinstance(self.per_page, bool)
            or not isinstance(self.per_page, int)
            or not 1 <= self.per_page <= 100
        ):
            raise ValueError("每页条数必须在1至100之间")
        if self.page_spacing_seconds < 0:
            raise ValueError("分页间隔不得小于0")


@dataclass(frozen=True, slots=True)
class SyncSummary:
    status: str
    fetched_count: int
    inserted_count: int
    duplicate_count: int
    rejected_count: int
    page_count: int
    latest_observed_at: str | None
    error_category: str | None


class WaterCollector:
    """把厂商只读接口稳定接入现有 SQLite 数据链。"""

    def __init__(
        self,
        client: MordeniotClient,
        database: DimasDatabase,
        config: WaterCollectorConfig,
        *,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self.client = client
        self.database = database
        self.config = config
        self._sleep = sleeper
        self._adapter_config = AdapterConfig(
            run_id=config.run_id,
            tank_id=config.tank_id,
            device_id=config.device_id,
            host_id=config.host_id,
        )

    @staticmethod
    def _normalize_now(now_utc: datetime) -> datetime:
        require_utc(now_utc, "now_utc")
        return now_utc.astimezone(timezone.utc)

    def _latest_observed_text(self) -> str | None:
        latest = self.database.fetch_latest_water_observed_at(
            self.config.run_id,
            self.config.tank_id,
            self.config.device_id,
        )
        return utc_text(latest) if latest is not None else None

    def _store_attempt(
        self,
        *,
        endpoint: str,
        now_utc: datetime,
        status: str,
        fetched_count: int,
        inserted_count: int,
        duplicate_count: int,
        rejected_count: int,
        error_category: str | None,
        http_status: int | None = 200,
        business_code: int | None = 200,
    ) -> None:
        timestamp = utc_text(now_utc)
        self.database.store_sync_attempt(
            SyncAttempt(
                source_id=self.config.source_id,
                endpoint=endpoint,
                started_at=timestamp,
                finished_at=timestamp,
                status=status,
                http_status=http_status,
                business_code=business_code,
                fetched_count=fetched_count,
                inserted_count=inserted_count,
                duplicate_count=duplicate_count,
                rejected_count=rejected_count,
                error_category=error_category,
            )
        )

    def _mark_success(
        self,
        now_utc: datetime,
        *,
        device_name: str | None = None,
        platform_status: str | None = None,
        last_observed_at: str | None = None,
    ) -> None:
        previous = self.database.fetch_source_status(self.config.source_id)
        timestamp = utc_text(now_utc)
        self.database.upsert_source_status(
            SourceStatus(
                source_id=self.config.source_id,
                host_id=self.config.host_id,
                device_name=(
                    device_name
                    if device_name is not None
                    else previous.device_name if previous is not None else None
                ),
                platform_status=(
                    platform_status
                    if platform_status is not None
                    else previous.platform_status if previous is not None else None
                ),
                sync_status="ok",
                last_error_category=None,
                last_attempt_at=timestamp,
                last_success_at=timestamp,
                last_observed_at=(
                    last_observed_at
                    if last_observed_at is not None
                    else previous.last_observed_at if previous is not None else None
                ),
                consecutive_failures=0,
                updated_at=timestamp,
            )
        )

    def _mark_failure(
        self,
        now_utc: datetime,
        *,
        sync_status: str,
        error_category: str,
    ) -> None:
        previous = self.database.fetch_source_status(self.config.source_id)
        timestamp = utc_text(now_utc)
        self.database.upsert_source_status(
            SourceStatus(
                source_id=self.config.source_id,
                host_id=self.config.host_id,
                device_name=previous.device_name if previous is not None else None,
                platform_status=(
                    previous.platform_status if previous is not None else None
                ),
                sync_status=sync_status,
                last_error_category=error_category,
                last_attempt_at=timestamp,
                last_success_at=(
                    previous.last_success_at if previous is not None else None
                ),
                last_observed_at=(
                    previous.last_observed_at if previous is not None else None
                ),
                consecutive_failures=(
                    (previous.consecutive_failures if previous is not None else 0) + 1
                ),
                updated_at=timestamp,
            )
        )

    def _failure_summary(
        self,
        *,
        endpoint: str,
        now_utc: datetime,
        status: str,
        error_category: str,
        fetched_count: int = 0,
        inserted_count: int = 0,
        duplicate_count: int = 0,
        rejected_count: int = 0,
        page_count: int = 0,
        http_status: int | None = None,
        business_code: int | None = None,
    ) -> SyncSummary:
        self._store_attempt(
            endpoint=endpoint,
            now_utc=now_utc,
            status=status,
            fetched_count=fetched_count,
            inserted_count=inserted_count,
            duplicate_count=duplicate_count,
            rejected_count=rejected_count,
            error_category=error_category,
            http_status=http_status,
            business_code=business_code,
        )
        self._mark_failure(
            now_utc,
            sync_status=status if status in {"rate_limited", "auth_failed"} else "failed",
            error_category=error_category,
        )
        return SyncSummary(
            status=status,
            fetched_count=fetched_count,
            inserted_count=inserted_count,
            duplicate_count=duplicate_count,
            rejected_count=rejected_count,
            page_count=page_count,
            latest_observed_at=self._latest_observed_text(),
            error_category=error_category,
        )

    def sync_history(self, now_utc: datetime) -> SyncSummary:
        now_utc = self._normalize_now(now_utc)
        latest = self.database.fetch_latest_water_observed_at(
            self.config.run_id,
            self.config.tank_id,
            self.config.device_id,
        )
        start = self.config.experiment_start.astimezone(timezone.utc)
        if latest is not None:
            start = max(
                start,
                latest - timedelta(minutes=self.config.overlap_minutes),
            )
        if start >= now_utc:
            self._store_attempt(
                endpoint="history",
                now_utc=now_utc,
                status="success",
                fetched_count=0,
                inserted_count=0,
                duplicate_count=0,
                rejected_count=0,
                error_category=None,
            )
            self._mark_success(now_utc, last_observed_at=self._latest_observed_text())
            return SyncSummary("success", 0, 0, 0, 0, 0, self._latest_observed_text(), None)

        samples_by_id: dict[int, VendorWaterSample] = {}
        rejected_count = 0
        page_count = 0
        inserted_count = 0
        duplicate_count = 0
        try:
            page = 1
            while True:
                payload = self.client.get_history(
                    self.config.host_id,
                    start.astimezone(SHANGHAI),
                    now_utc.astimezone(SHANGHAI),
                    page=page,
                    per_page=self.config.per_page,
                )
                page_count += 1
                batch = parse_history_payload(payload)
                rejected_count += batch.rejected_count
                for sample in batch.samples:
                    previous = samples_by_id.get(sample.vendor_record_id)
                    if previous is not None and previous != sample:
                        raise VendorPayloadError("跨页记录编号内容冲突")
                    samples_by_id[sample.vendor_record_id] = sample

                raw_data = payload.get("data") if isinstance(payload, Mapping) else None
                raw_sheets = raw_data.get("sheet_list") if isinstance(raw_data, Mapping) else None
                current_page_count = (
                    len(raw_sheets)
                    if isinstance(raw_sheets, Sequence)
                    and not isinstance(raw_sheets, (str, bytes))
                    else 0
                )
                if current_page_count == 0 or page * self.config.per_page >= batch.total:
                    break
                self._sleep(self.config.page_spacing_seconds)
                page += 1

            ordered_samples = sorted(
                samples_by_id.values(),
                key=lambda item: (item.observed_local, item.vendor_record_id),
            )
            for sample in ordered_samples:
                observed_utc = sample.observed_local.astimezone(timezone.utc)
                if not start <= observed_utc <= now_utc:
                    continue
                record_id = f"mordeniot:{self.config.host_id}:{sample.vendor_record_id}"
                existing = self.database.fetch_record(record_id)
                received_at = (
                    parse_utc_text(existing["received_at"])
                    if existing is not None
                    else now_utc
                )
                record = build_water_record(
                    sample, self._adapter_config, received_at
                )
                result = self.database.ingest_water(record)
                if result.status == "inserted":
                    inserted_count += 1
                else:
                    duplicate_count += 1

            status = "partial" if rejected_count else "success"
            latest_text = self._latest_observed_text()
            self._store_attempt(
                endpoint="history",
                now_utc=now_utc,
                status=status,
                fetched_count=len(samples_by_id),
                inserted_count=inserted_count,
                duplicate_count=duplicate_count,
                rejected_count=rejected_count,
                error_category=None,
            )
            self._mark_success(now_utc, last_observed_at=latest_text)
            return SyncSummary(
                status,
                len(samples_by_id),
                inserted_count,
                duplicate_count,
                rejected_count,
                page_count,
                latest_text,
                None,
            )
        except VendorApiError as exc:
            status = (
                exc.category
                if exc.category in {"rate_limited", "auth_failed"}
                else "failed"
            )
            return self._failure_summary(
                endpoint="history",
                now_utc=now_utc,
                status=status,
                error_category=exc.category,
                fetched_count=len(samples_by_id),
                inserted_count=inserted_count,
                duplicate_count=duplicate_count,
                rejected_count=rejected_count,
                page_count=page_count,
                http_status=exc.http_status,
                business_code=exc.business_code,
            )
        except VendorPayloadError:
            return self._failure_summary(
                endpoint="history",
                now_utc=now_utc,
                status="failed",
                error_category="payload_invalid",
                fetched_count=len(samples_by_id),
                inserted_count=inserted_count,
                duplicate_count=duplicate_count,
                rejected_count=rejected_count,
                page_count=page_count,
            )
        except RecordConflictError:
            return self._failure_summary(
                endpoint="history",
                now_utc=now_utc,
                status="failed",
                error_category="record_conflict",
                fetched_count=len(samples_by_id),
                inserted_count=inserted_count,
                duplicate_count=duplicate_count,
                rejected_count=rejected_count,
                page_count=page_count,
            )
        except Exception:
            return self._failure_summary(
                endpoint="history",
                now_utc=now_utc,
                status="failed",
                error_category="collector_error",
                fetched_count=len(samples_by_id),
                inserted_count=inserted_count,
                duplicate_count=duplicate_count,
                rejected_count=rejected_count,
                page_count=page_count,
            )

    def sync_realtime(self, now_utc: datetime) -> SyncSummary:
        now_utc = self._normalize_now(now_utc)
        try:
            payload = self.client.get_realtime(self.config.host_id)
            if not isinstance(payload, Mapping) or payload.get("code") != 200:
                raise VendorPayloadError("实时响应业务码无效")
            data = payload.get("data")
            if not isinstance(data, Mapping):
                raise VendorPayloadError("实时响应缺少data")
            device_info = data.get("device_info")
            if not isinstance(device_info, Mapping):
                raise VendorPayloadError("实时响应缺少device_info")
            host_id = int(device_info["id"])
            if host_id != self.config.host_id:
                raise VendorPayloadError("实时响应主机编号不匹配")
            name = str(device_info["name"])
            platform_status = str(device_info["status"]).upper()
            observed = parse_platform_local_time(device_info["ts_time"])
            observed_text = utc_text(observed.astimezone(timezone.utc))
            attempt_status = "offline" if platform_status == "OFFLINE" else "success"
            self._store_attempt(
                endpoint="realtime",
                now_utc=now_utc,
                status=attempt_status,
                fetched_count=1,
                inserted_count=0,
                duplicate_count=0,
                rejected_count=0,
                error_category=None,
            )
            self._mark_success(
                now_utc,
                device_name=name,
                platform_status=platform_status,
                last_observed_at=observed_text,
            )
            return SyncSummary(
                attempt_status, 1, 0, 0, 0, 0, observed_text, None
            )
        except VendorApiError as exc:
            status = (
                exc.category
                if exc.category in {"rate_limited", "auth_failed"}
                else "failed"
            )
            return self._failure_summary(
                endpoint="realtime",
                now_utc=now_utc,
                status=status,
                error_category=exc.category,
                http_status=exc.http_status,
                business_code=exc.business_code,
            )
        except (KeyError, TypeError, ValueError, VendorPayloadError):
            return self._failure_summary(
                endpoint="realtime",
                now_utc=now_utc,
                status="failed",
                error_category="payload_invalid",
            )

    def sync_hosts(self, now_utc: datetime) -> SyncSummary:
        now_utc = self._normalize_now(now_utc)
        try:
            payload = self.client.list_hosts(page=1, per_page=100)
            if not isinstance(payload, Mapping) or payload.get("code") != 200:
                raise VendorPayloadError("主机列表业务码无效")
            data = payload.get("data")
            hosts = data.get("list") if isinstance(data, Mapping) else None
            if not isinstance(hosts, Sequence) or isinstance(hosts, (str, bytes)):
                raise VendorPayloadError("主机列表格式无效")
            matches = [
                host
                for host in hosts
                if isinstance(host, Mapping)
                and int(host.get("id", -1)) == self.config.host_id
            ]
            if len(matches) != 1:
                raise VendorPayloadError("目标主机必须且只能匹配一台")
            target = matches[0]
            interval = int(target["collection_interval_time"])
            if interval != 60:
                raise VendorPayloadError("主机采集间隔不是60秒")
            name = str(target["name"])
            platform_status = str(target["status"]).upper()
            self._store_attempt(
                endpoint="hosts",
                now_utc=now_utc,
                status="success",
                fetched_count=len(hosts),
                inserted_count=0,
                duplicate_count=0,
                rejected_count=0,
                error_category=None,
            )
            self._mark_success(
                now_utc,
                device_name=name,
                platform_status=platform_status,
            )
            return SyncSummary(
                "success",
                len(hosts),
                0,
                0,
                0,
                0,
                self._latest_observed_text(),
                None,
            )
        except VendorApiError as exc:
            status = (
                exc.category
                if exc.category in {"rate_limited", "auth_failed"}
                else "failed"
            )
            return self._failure_summary(
                endpoint="hosts",
                now_utc=now_utc,
                status=status,
                error_category=exc.category,
                http_status=exc.http_status,
                business_code=exc.business_code,
            )
        except (KeyError, TypeError, ValueError, VendorPayloadError):
            return self._failure_summary(
                endpoint="hosts",
                now_utc=now_utc,
                status="failed",
                error_category="payload_invalid",
            )
