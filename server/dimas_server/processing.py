"""把已到期原始记录依次封存为分钟、十分钟和 v2 输入。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .aggregation import AlignmentPolicy, require_utc
from .context import BaselinePolicy
from .database import DimasDatabase
from .pipeline import AggregationPipeline, ContextPipeline
from .service_repository import ServiceRepository


@dataclass(frozen=True, slots=True)
class ProcessingConfig:
    run_id: str
    tank_id: str
    experiment_start: datetime
    data_source: str = "live"
    force_full_analysis: bool = False

    def __post_init__(self) -> None:
        if not self.run_id:
            raise ValueError("run_id不能为空")
        if self.tank_id != "tank01":
            raise ValueError("当前单缸协议的tank_id必须是tank01")
        if self.experiment_start.tzinfo is None:
            raise ValueError("experiment_start必须带时区")
        if self.data_source not in {"live", "replay"}:
            raise ValueError("data_source必须是live或replay")


@dataclass(frozen=True, slots=True)
class ProcessingSummary:
    minute_inserted_count: int
    minute_duplicate_count: int
    window_inserted_count: int
    window_duplicate_count: int
    context_inserted_count: int
    context_duplicate_count: int


def _floor_minute(value: datetime) -> datetime:
    return value.astimezone(timezone.utc).replace(second=0, microsecond=0)


def _floor_ten_minutes(value: datetime) -> datetime:
    value = _floor_minute(value)
    return value.replace(minute=(value.minute // 10) * 10)


def _first_complete_window_start(experiment_start: datetime) -> datetime:
    start = _floor_minute(experiment_start)
    floor = _floor_ten_minutes(start)
    return floor if start == floor else floor + timedelta(minutes=10)


class WindowProcessingService:
    def __init__(
        self,
        database: DimasDatabase,
        repository: ServiceRepository,
        config: ProcessingConfig,
        *,
        alignment_policy: AlignmentPolicy | None = None,
        baseline_policy: BaselinePolicy | None = None,
    ) -> None:
        self.database = database
        self.repository = repository
        self.config = config
        self.alignment_policy = alignment_policy or AlignmentPolicy()
        self.aggregation = AggregationPipeline(database, self.alignment_policy)
        self.context = ContextPipeline(database, baseline_policy or BaselinePolicy())

    def process_due(self, now_utc: datetime) -> ProcessingSummary:
        require_utc(now_utc, "now_utc")
        now_utc = now_utc.astimezone(timezone.utc)
        lateness = timedelta(
            seconds=self.alignment_policy.allowed_lateness_seconds
        )
        minute_inserted = 0
        minute_duplicate = 0
        window_inserted = 0
        window_duplicate = 0
        context_inserted = 0
        context_duplicate = 0

        latest_minute = self.repository.fetch_latest_minute_start(
            self.config.run_id, self.config.tank_id
        )
        minute_start = (
            latest_minute + timedelta(minutes=1)
            if latest_minute is not None
            else _floor_minute(self.config.experiment_start)
        )
        while minute_start + timedelta(minutes=1) + lateness <= now_utc:
            finalized_at = minute_start + timedelta(minutes=1) + lateness
            result = self.aggregation.finalize_minute(
                self.config.run_id,
                self.config.tank_id,
                minute_start,
                finalized_at,
            )
            if result.persistence.status == "inserted":
                minute_inserted += 1
            else:
                minute_duplicate += 1
            minute_start += timedelta(minutes=1)

        first_window = _first_complete_window_start(self.config.experiment_start)
        due_window_end = _floor_ten_minutes(now_utc - lateness)
        latest_window = self.repository.fetch_latest_window_start(
            self.config.run_id, self.config.tank_id
        )
        window_start = (
            latest_window + timedelta(minutes=10)
            if latest_window is not None
            else first_window
        )
        while window_start + timedelta(minutes=10) <= due_window_end:
            frames = self.database.fetch_minute_frames(
                self.config.run_id,
                self.config.tank_id,
                window_start,
                window_start + timedelta(minutes=10),
            )
            if len(frames) != 10:
                break
            result = self.aggregation.finalize_ten_minute_window(
                self.config.run_id, self.config.tank_id, window_start
            )
            if result.persistence.status == "inserted":
                window_inserted += 1
            else:
                window_duplicate += 1
            window_start += timedelta(minutes=10)

        latest_context = self.repository.fetch_latest_model_input_window_start(
            self.config.run_id,
            self.config.tank_id,
            data_source=self.config.data_source,
        )
        context_start = (
            latest_context + timedelta(minutes=10)
            if latest_context is not None
            else first_window
        )
        while context_start + timedelta(minutes=10) <= due_window_end:
            aggregate = self.database.fetch_ten_minute_aggregate_by_start(
                self.config.run_id, self.config.tank_id, context_start
            )
            if aggregate is None:
                break
            context_end = context_start + timedelta(minutes=10)
            event_context = self.repository.event_context_for_window(
                self.config.run_id,
                self.config.tank_id,
                context_start,
                context_end,
            )
            result = self.context.finalize_model_input(
                self.config.run_id,
                self.config.tank_id,
                context_start,
                context_end + lateness,
                data_source=self.config.data_source,
                force_full_analysis=self.config.force_full_analysis,
                event_context=event_context,
            )
            if result.persistence.status == "inserted":
                context_inserted += 1
            else:
                context_duplicate += 1
            context_start += timedelta(minutes=10)

        return ProcessingSummary(
            minute_inserted,
            minute_duplicate,
            window_inserted,
            window_duplicate,
            context_inserted,
            context_duplicate,
        )
