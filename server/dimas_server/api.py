"""DI-MAS 最终实验控制台的 FastAPI 应用。"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, contextmanager
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import secrets
from typing import Iterator, Literal
from uuid import uuid4

from fastapi import FastAPI, Header, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .aggregation import utc_text
from .api_config import ApiConfig, load_api_config
from .dashboard_service import (
    AnalysisExecutionError,
    AnalysisNotReadyError,
    DashboardService,
    DashboardServiceConfig,
)
from .database import DimasDatabase, RecordConflictError
from .dify_client import DifyWorkflowClient
from .heart_adapter import HeartAdapterConfig, HeartEdgePayloadError, HeartResultIngestor
from .live_scheduler import LiveAnalysisScheduler, SchedulerAttempt
from .replay_catalog import ReplayCatalog
from .service_repository import ExperimentEvent, ServiceRepository


SERVICE_VERSION = "0.7"


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["live", "replay"]
    window_id: str | None = Field(default=None, max_length=128)
    case_id: str | None = Field(default=None, max_length=128)


class EventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_type: Literal[
        "feeding",
        "partial_water_change",
        "freshwater_addition",
        "aerator_state_change",
        "chiller_state_change",
        "filter_maintenance",
        "sensor_maintenance",
        "oyster_handling",
        "other",
    ]
    phase: Literal["pre", "during", "recovery"]
    visible_to_agents: bool = True
    event_start: datetime
    event_end: datetime | None = None
    note: str = Field(default="", max_length=1000)


class ReviewResolution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "rejected"]
    note: str = Field(default="", max_length=1000)


def _utc_datetime(value: datetime, label: str) -> datetime:
    if value.utcoffset() is None:
        raise HTTPException(status_code=422, detail=f"{label}必须包含时区")
    return value.astimezone(timezone.utc)


def _analysis_dict(outcome) -> dict:
    return {"reused": outcome.reused, "analysis": asdict(outcome.run)}


def create_app(
    config: ApiConfig,
    *,
    dify_client: DifyWorkflowClient | None = None,
    clock=None,
    frontend_dist: Path | None = None,
) -> FastAPI:
    replay_catalog = ReplayCatalog(config.replay_manifest)
    owned_dify = dify_client is None and config.dify_api_key is not None
    workflow_client = dify_client
    if workflow_client is None and config.dify_api_key is not None:
        workflow_client = DifyWorkflowClient(
            config.dify_api_key, base_url=config.dify_base_url
        )
    now_provider = clock or (lambda: datetime.now(timezone.utc))
    scheduler: LiveAnalysisScheduler | None = None

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        scheduler_task = (
            asyncio.create_task(scheduler.run())
            if scheduler is not None
            else None
        )
        try:
            yield
        finally:
            if scheduler is not None:
                await scheduler.stop()
            if scheduler_task is not None:
                await scheduler_task
            if owned_dify and workflow_client is not None:
                workflow_client.close()

    app = FastAPI(
        title="DI-MAS实验控制台接口",
        version=SERVICE_VERSION,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type"],
    )

    @contextmanager
    def resources() -> Iterator[tuple[DimasDatabase, ServiceRepository, DashboardService]]:
        database = DimasDatabase(config.database_path)
        database.initialize()
        repository = ServiceRepository(database)
        service = DashboardService(
            database,
            repository,
            replay_catalog,
            workflow_client,
            DashboardServiceConfig(
                run_id=config.run_id,
                tank_id=config.tank_id,
                workflow_version=config.workflow_version,
                water_source_id=config.water_source_id,
            ),
            clock=now_provider,
        )
        try:
            yield database, repository, service
        finally:
            database.close()

    def run_live_analysis_once() -> SchedulerAttempt:
        with resources() as (_, repository, service):
            payload = repository.fetch_latest_model_input(
                config.run_id,
                config.tank_id,
                data_source="live",
            )
            if payload is None:
                return SchedulerAttempt(
                    state="waiting", error_category="live_window_not_found"
                )
            if payload.get("data_source") != "live":
                return SchedulerAttempt(
                    state="waiting", error_category="live_window_scope_mismatch"
                )
            window_id = payload.get("window_id")
            if not isinstance(window_id, str) or not window_id:
                return SchedulerAttempt(
                    state="waiting", error_category="live_window_not_found"
                )
            heart_rate = payload.get("heart_rate")
            valid_count = (
                heart_rate.get("valid_oyster_count")
                if isinstance(heart_rate, dict)
                else None
            )
            if not isinstance(valid_count, int) or valid_count < 6:
                return SchedulerAttempt(
                    state="waiting", error_category="heart_data_not_ready"
                )
            try:
                outcome = service.run_analysis(
                    mode="live", window_id=window_id
                )
            except AnalysisNotReadyError as exc:
                state = (
                    "waiting"
                    if exc.category
                    in {
                        "live_window_not_found",
                        "heart_data_not_ready",
                    }
                    else "failed"
                )
                return SchedulerAttempt(state=state, error_category=exc.category)
            except AnalysisExecutionError as exc:
                return SchedulerAttempt(
                    state="failed", error_category=exc.category
                )
            return SchedulerAttempt(
                state="succeeded",
                window_id=outcome.run.window_id,
                reused=outcome.reused,
            )

    @app.get("/api/v1/health")
    def health() -> dict:
        with resources() as (database, _, __):
            return {
                "status": "ok",
                "service_version": SERVICE_VERSION,
                "database_schema_version": database.get_schema_version(),
                "dify_configured": workflow_client is not None,
                "heart_ingest_configured": config.heart_ingest_token is not None,
                "replay_case_count": len(replay_catalog.list_cases()),
                "automatic_analysis": scheduler.snapshot()
                if scheduler is not None
                else {"enabled": False, "state": "disabled"},
            }

    @app.get("/api/v1/dashboard")
    def dashboard(mode: Literal["live", "replay"] = "live") -> dict:
        with resources() as (_, __, service):
            response = service.build_dashboard(mode=mode, now_utc=now_provider())
            response["automatic_analysis"] = (
                scheduler.snapshot()
                if scheduler is not None
                else {"enabled": False, "state": "disabled"}
            )
            return response

    @app.get("/api/v1/series")
    def series(
        hours: int = Query(default=6),
        mode: Literal["live", "replay"] = "live",
    ) -> dict:
        if hours not in {1, 6, 24}:
            raise HTTPException(status_code=422, detail="hours只能是1、6或24")
        with resources() as (_, __, service):
            return service.build_series(
                hours=hours, mode=mode, now_utc=now_provider()
            )

    @app.get("/api/v1/heart-profiles")
    def heart_profiles(mode: Literal["live", "replay"] = "live") -> dict:
        with resources() as (_, __, service):
            return service.build_heart_profiles(mode=mode, now_utc=now_provider())

    @app.post("/api/v1/ingest/heart-results")
    def ingest_heart_result(
        payload: dict,
        response: Response,
        x_dimas_heart_token: str | None = Header(
            default=None, alias="X-DIMAS-Heart-Token"
        ),
    ) -> dict:
        """接收已经完成确定性计算的八通道分钟心率结果。"""

        if config.heart_ingest_token is None:
            raise HTTPException(
                status_code=503, detail="heart_ingest_not_configured"
            )
        if x_dimas_heart_token is None or not secrets.compare_digest(
            x_dimas_heart_token, config.heart_ingest_token
        ):
            raise HTTPException(status_code=401, detail="heart_ingest_unauthorized")

        received_at = now_provider().astimezone(timezone.utc)
        with resources() as (database, _, __):
            ingestor = HeartResultIngestor(
                database,
                HeartAdapterConfig(
                    run_id=config.run_id,
                    tank_id=config.tank_id,
                    device_id=config.heart_device_id,
                ),
            )
            try:
                result = ingestor.ingest(payload, received_at)
            except HeartEdgePayloadError:
                raise HTTPException(
                    status_code=422, detail="heart_result_invalid"
                ) from None
            except RecordConflictError:
                raise HTTPException(
                    status_code=409, detail="heart_result_conflict"
                ) from None
        response.status_code = (
            status.HTTP_201_CREATED
            if result.status == "inserted"
            else status.HTTP_200_OK
        )
        return {
            "record_id": result.record_id,
            "status": result.status,
            "content_sha256": result.content_sha256,
        }

    @app.get("/api/v1/replay-cases")
    def replay_cases() -> dict:
        items = [asdict(item) for item in replay_catalog.list_cases()]
        return {"count": len(items), "items": items}

    @app.post("/api/v1/analysis/run")
    def run_analysis(request: AnalysisRequest) -> dict:
        with resources() as (_, __, service):
            try:
                outcome = service.run_analysis(
                    mode=request.mode,
                    window_id=request.window_id,
                    case_id=request.case_id,
                )
            except AnalysisNotReadyError as exc:
                raise HTTPException(status_code=409, detail=exc.category) from None
            except AnalysisExecutionError as exc:
                raise HTTPException(status_code=502, detail=exc.category) from None
            return _analysis_dict(outcome)

    @app.get("/api/v1/analysis/latest")
    def latest_analysis(mode: Literal["live", "replay"] = "live") -> dict:
        with resources() as (_, repository, __):
            analysis = repository.fetch_latest_analysis(
                config.run_id, config.tank_id, mode
            )
            return {"analysis": asdict(analysis) if analysis else None}

    @app.get("/api/v1/analysis/auto-status")
    def automatic_analysis_status() -> dict:
        return scheduler.snapshot() if scheduler is not None else {
            "enabled": False,
            "state": "disabled",
        }

    @app.get("/api/v1/alerts")
    def alerts() -> dict:
        with resources() as (_, repository, __):
            items = repository.list_open_alerts(config.run_id, config.tank_id)
            return {"open_count": len(items), "items": [asdict(item) for item in items]}

    @app.patch("/api/v1/alerts/{alert_id}/acknowledge")
    def acknowledge_alert(alert_id: str) -> dict:
        with resources() as (_, repository, __):
            try:
                repository.acknowledge_alert(
                    alert_id, utc_text(now_provider().astimezone(timezone.utc))
                )
            except KeyError:
                raise HTTPException(status_code=404, detail="alert_not_found") from None
            return {"status": "acknowledged", "alert_id": alert_id}

    @app.get("/api/v1/review-tasks")
    def review_tasks() -> dict:
        with resources() as (_, repository, __):
            items = repository.list_pending_review_tasks(
                config.run_id, config.tank_id
            )
            return {"pending_count": len(items), "items": [asdict(item) for item in items]}

    @app.patch("/api/v1/review-tasks/{task_id}")
    def resolve_review(task_id: str, request: ReviewResolution) -> dict:
        with resources() as (_, repository, __):
            try:
                repository.resolve_review_task(
                    task_id,
                    decision=request.decision,
                    note=request.note,
                    resolved_at=utc_text(now_provider().astimezone(timezone.utc)),
                )
            except KeyError:
                raise HTTPException(status_code=404, detail="review_task_not_found") from None
            return {"status": request.decision, "task_id": task_id}

    @app.post("/api/v1/events", status_code=status.HTTP_201_CREATED)
    def create_event(request: EventRequest) -> dict:
        start = _utc_datetime(request.event_start, "event_start")
        end = (
            _utc_datetime(request.event_end, "event_end")
            if request.event_end is not None
            else None
        )
        if end is not None and end < start:
            raise HTTPException(status_code=422, detail="event_end不得早于event_start")
        event = ExperimentEvent(
            event_id=f"event:{uuid4().hex}",
            run_id=config.run_id,
            tank_id=config.tank_id,
            event_type=request.event_type,
            phase=request.phase,
            visible_to_agents=request.visible_to_agents,
            event_start=utc_text(start),
            event_end=utc_text(end) if end is not None else None,
            note=request.note,
            created_at=utc_text(now_provider().astimezone(timezone.utc)),
        )
        with resources() as (_, repository, __):
            repository.create_event(event)
        return asdict(event)

    @app.get("/api/v1/events")
    def list_events(hours: int = Query(default=24, ge=1, le=720)) -> dict:
        end = now_provider().astimezone(timezone.utc)
        start = end - timedelta(hours=hours)
        with resources() as (_, repository, __):
            items = repository.list_events(
                config.run_id, config.tank_id, start, end
            )
            return {"count": len(items), "items": [asdict(item) for item in items]}

    static_root = (
        frontend_dist
        if frontend_dist is not None
        else Path(__file__).resolve().parents[2] / "frontend" / "dist"
    )
    if (static_root / "index.html").is_file():
        app.mount(
            "/",
            StaticFiles(directory=static_root, html=True),
            name="frontend",
        )

    scheduler = LiveAnalysisScheduler(
        run_live_analysis_once,
        interval_seconds=config.live_analysis_interval_seconds,
        enabled=config.live_analysis_enabled and workflow_client is not None,
        clock=now_provider,
    )

    return app


def create_default_app() -> FastAPI:
    return create_app(load_api_config(os.environ))
