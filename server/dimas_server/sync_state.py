"""外部数据源同步审计使用的稳定数据对象。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SyncAttempt:
    source_id: str
    endpoint: str
    started_at: str
    finished_at: str
    status: str
    http_status: int | None
    business_code: int | None
    fetched_count: int
    inserted_count: int
    duplicate_count: int
    rejected_count: int
    error_category: str | None


@dataclass(frozen=True, slots=True)
class SourceStatus:
    source_id: str
    host_id: int
    device_name: str | None
    platform_status: str | None
    sync_status: str
    last_error_category: str | None
    last_attempt_at: str
    last_success_at: str | None
    last_observed_at: str | None
    consecutive_failures: int
    updated_at: str
