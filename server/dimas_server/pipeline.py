"""原始记录到一分钟帧和十分钟聚合核心的编排服务。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from .aggregation import (
    AlignmentPolicy,
    MinuteFrame,
    TenMinuteAggregate,
    aggregate_ten_minutes,
    align_minute,
    parse_utc_text,
)
from .database import DimasDatabase, IngestResult
from .context import (
    BaselinePolicy,
    ContextError,
    WindowAssembly,
    assemble_window_v2,
)


@dataclass(frozen=True, slots=True)
class FinalizedMinute:
    frame: MinuteFrame
    persistence: IngestResult


@dataclass(frozen=True, slots=True)
class FinalizedWindow:
    aggregate: TenMinuteAggregate
    persistence: IngestResult


@dataclass(frozen=True, slots=True)
class FinalizedContext:
    assembly: WindowAssembly
    persistence: IngestResult


class AggregationPipeline:
    """封存分钟帧并生成十分钟聚合核心。"""

    def __init__(
        self,
        database: DimasDatabase,
        policy: AlignmentPolicy | None = None,
    ) -> None:
        self.database = database
        self.policy = policy or AlignmentPolicy()

    def finalize_minute(
        self,
        run_id: str,
        tank_id: str,
        minute_start: datetime,
        finalized_at: datetime,
    ) -> FinalizedMinute:
        minute_end = minute_start + timedelta(minutes=1)
        water_records = self.database.fetch_water_records(
            run_id,
            tank_id,
            minute_start,
            minute_end,
        )
        heart_records = self.database.fetch_heart_records(
            run_id,
            tank_id,
            minute_start,
            minute_end,
        )
        frame = align_minute(
            run_id,
            tank_id,
            minute_start,
            water_records,
            heart_records,
            finalized_at,
            self.policy,
        )
        persistence = self.database.store_minute_frame(frame)
        return FinalizedMinute(frame=frame, persistence=persistence)

    def finalize_ten_minute_window(
        self,
        run_id: str,
        tank_id: str,
        window_start: datetime,
    ) -> FinalizedWindow:
        window_end = window_start + timedelta(minutes=10)
        frames = self.database.fetch_minute_frames(
            run_id,
            tank_id,
            window_start,
            window_end,
        )
        aggregate = aggregate_ten_minutes(frames, window_start, self.policy)
        persistence = self.database.store_ten_minute_aggregate(aggregate)
        return FinalizedWindow(aggregate=aggregate, persistence=persistence)


class ContextPipeline:
    """按时间顺序装配并保存完整 `dimas.window.v2`。"""

    def __init__(
        self,
        database: DimasDatabase,
        policy: BaselinePolicy | None = None,
    ) -> None:
        self.database = database
        self.policy = policy or BaselinePolicy()

    def finalize_model_input(
        self,
        run_id: str,
        tank_id: str,
        window_start: datetime,
        generated_at: datetime,
        *,
        data_source: str = "live",
        force_full_analysis: bool = False,
        event_context: dict[str, Any] | None = None,
    ) -> FinalizedContext:
        aggregate = self.database.fetch_ten_minute_aggregate_by_start(
            run_id,
            tank_id,
            window_start,
        )
        if aggregate is None:
            raise ContextError("当前十分钟聚合核心不存在，不能装配模型输入")
        if self.database.has_model_input_with_other_policy(
            run_id,
            tank_id,
            self.policy.policy_version,
            data_source=data_source,
        ):
            raise ContextError(
                "同一实验批次已存在其他基线策略版本，"
                "必须清理v3派生结果后按时间升序重放"
            )
        existing_current = self.database.fetch_model_input(aggregate["window_id"])
        if existing_current is None and self.database.has_later_model_input(
            run_id,
            tank_id,
            window_start,
            self.policy.policy_version,
            data_source=data_source,
        ):
            raise ContextError(
                "同策略已有更晚模型输入，必须清理v3派生结果后按时间升序重放"
            )
        history_start = window_start - timedelta(
            hours=self.policy.rolling_horizon_hours
        )
        previous_payloads = self.database.fetch_model_inputs(
            run_id,
            tank_id,
            history_start,
            window_start,
            baseline_policy_version=self.policy.policy_version,
            data_source=data_source,
        )
        assembly_generated_at = (
            parse_utc_text(existing_current["generated_at"])
            if existing_current is not None
            else generated_at
        )
        assembly = assemble_window_v2(
            aggregate,
            previous_payloads,
            assembly_generated_at,
            data_source=data_source,
            force_full_analysis=force_full_analysis,
            event_context=event_context,
            policy=self.policy,
        )
        persistence = self.database.store_context_assembly(assembly)
        return FinalizedContext(assembly=assembly, persistence=persistence)
