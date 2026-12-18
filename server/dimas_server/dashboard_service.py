"""最终控制台的分析编排与确定性副作用。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from typing import Callable
from uuid import uuid4

from .aggregation import utc_text
from .database import DimasDatabase
from .dify_client import DifyWorkflowClient, DifyWorkflowError
from .replay_catalog import ReplayCatalog
from .service_repository import AnalysisRun, ServiceRepository


class AnalysisNotReadyError(RuntimeError):
    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


class AnalysisExecutionError(RuntimeError):
    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


@dataclass(frozen=True, slots=True)
class DashboardServiceConfig:
    run_id: str
    tank_id: str
    workflow_version: str
    water_source_id: str = "mordeniot-1001"

    def __post_init__(self) -> None:
        if not self.run_id or not self.workflow_version:
            raise ValueError("实验批次和工作流版本不能为空")
        if self.tank_id != "tank01":
            raise ValueError("当前单缸协议的tank_id必须是tank01")
        if not self.water_source_id:
            raise ValueError("water_source_id不能为空")


@dataclass(frozen=True, slots=True)
class AnalysisOutcome:
    run: AnalysisRun
    reused: bool


class DashboardService:
    _DEMO_HEART_BASELINES = (54.0, 58.5, 61.0, 57.5, 63.0, 55.5, 59.5, 66.0)
    _DEMO_HEART_ABNORMAL_OFFSETS = {4: 8.2, 7: -8.2}
    _HEART_PROFILE_FIELDS = (
        "oyster_id",
        "bpm_mean",
        "bpm_min",
        "bpm_max",
        "bpm_std",
        "valid_minutes",
        "expected_minutes",
        "missing_rate",
        "signal_quality",
        "quality_flag",
        "baseline_bpm",
        "baseline_mad",
        "deviation_pct",
        "robust_z",
        "direction",
        "abnormal",
    )

    def __init__(
        self,
        database: DimasDatabase,
        repository: ServiceRepository,
        replay_catalog: ReplayCatalog,
        dify_client: DifyWorkflowClient | None,
        config: DashboardServiceConfig,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.database = database
        self.repository = repository
        self.replay_catalog = replay_catalog
        self.dify_client = dify_client
        self.config = config
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def _select_payload(
        self,
        *,
        mode: str,
        window_id: str | None,
        case_id: str | None,
    ) -> dict:
        if mode == "replay":
            if not case_id:
                raise AnalysisNotReadyError("replay_case_required")
            try:
                _, payload = self.replay_catalog.load_case(case_id)
            except KeyError:
                raise AnalysisNotReadyError("replay_case_not_found") from None
            return payload
        if mode != "live":
            raise AnalysisNotReadyError("analysis_mode_invalid")
        payload = (
            self.database.fetch_model_input(window_id)
            if window_id is not None
            else self.repository.fetch_latest_model_input(
                self.config.run_id,
                self.config.tank_id,
                data_source="live",
            )
        )
        if payload is None:
            raise AnalysisNotReadyError("live_window_not_found")
        if (
            payload.get("run_id") != self.config.run_id
            or payload.get("tank_id") != self.config.tank_id
            or payload.get("data_source") != "live"
        ):
            raise AnalysisNotReadyError("live_window_scope_mismatch")
        heart_rate = payload.get("heart_rate")
        valid_count = (
            heart_rate.get("valid_oyster_count")
            if isinstance(heart_rate, dict)
            else None
        )
        if not isinstance(valid_count, int) or valid_count < 6:
            raise AnalysisNotReadyError("heart_data_not_ready")
        return payload

    def run_analysis(
        self,
        *,
        mode: str,
        window_id: str | None = None,
        case_id: str | None = None,
    ) -> AnalysisOutcome:
        if self.dify_client is None:
            raise AnalysisNotReadyError("dify_not_configured")
        payload = self._select_payload(
            mode=mode, window_id=window_id, case_id=case_id
        )
        selected_window_id = str(payload["window_id"])
        existing = self.repository.find_successful_analysis(
            selected_window_id,
            self.config.workflow_version,
            data_source=mode,
        )
        if existing is not None:
            return AnalysisOutcome(existing, True)

        canonical = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        started = self._clock().astimezone(timezone.utc)
        analysis_id = f"analysis:{uuid4().hex}"
        running = AnalysisRun(
            analysis_id=analysis_id,
            window_id=selected_window_id,
            run_id=self.config.run_id,
            tank_id=self.config.tank_id,
            data_source=mode,
            workflow_version=self.config.workflow_version,
            status="running",
            started_at=utc_text(started),
            finished_at=None,
            latency_ms=None,
            request_sha256=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            result=None,
            error_category=None,
        )
        self.repository.create_analysis(running)
        try:
            result = self.dify_client.run_workflow(payload)
        except DifyWorkflowError as exc:
            finished = self._clock().astimezone(timezone.utc)
            invalid = exc.category in {
                "invalid_result_json",
                "invalid_result_schema",
                "window_id_mismatch",
                "result_missing",
            }
            self.repository.finish_analysis(
                analysis_id,
                status="invalid" if invalid else "failed",
                result=None,
                error_category=exc.category,
                finished_at=utc_text(finished),
                latency_ms=max(0, int((finished - started).total_seconds() * 1000)),
            )
            raise AnalysisExecutionError(exc.category) from None

        finished = self._clock().astimezone(timezone.utc)
        finished_text = utc_text(finished)
        self.repository.finish_analysis(
            analysis_id,
            status="succeeded",
            result=result,
            error_category=None,
            finished_at=finished_text,
            latency_ms=max(0, int((finished - started).total_seconds() * 1000)),
        )
        if result["status"] in {"warning", "sensor_check", "uncertain"}:
            self.repository.create_alert(
                analysis_id=analysis_id,
                window_id=selected_window_id,
                run_id=self.config.run_id,
                tank_id=self.config.tank_id,
                risk_type=result["risk_type"],
                title=self._alert_title(result["status"], result["risk_type"]),
                summary=result["summary"],
                created_at=finished_text,
            )
        if result["needs_human_review"]:
            self.repository.create_review_task(
                analysis_id=analysis_id,
                window_id=selected_window_id,
                run_id=self.config.run_id,
                tank_id=self.config.tank_id,
                task_type="human_review",
                title="分析结果待人工复核",
                reason=result["summary"],
                created_at=finished_text,
            )
        memory = result.get("memory_candidate")
        if isinstance(memory, dict):
            self.repository.create_review_task(
                analysis_id=analysis_id,
                window_id=selected_window_id,
                run_id=self.config.run_id,
                tank_id=self.config.tank_id,
                task_type="memory_candidate",
                title="候选病例待审核",
                reason=str(memory.get("pattern", "候选病例需要人工审核")),
                created_at=finished_text,
            )
        stored = self.repository.find_successful_analysis(
            selected_window_id,
            self.config.workflow_version,
            data_source=mode,
        )
        assert stored is not None
        return AnalysisOutcome(stored, False)

    @staticmethod
    def _alert_title(status: str, risk_type: str) -> str:
        status_names = {
            "warning": "监测警告",
            "sensor_check": "传感器复核",
            "uncertain": "不确定结果",
        }
        risk_names = {
            "water_quality_shift": "水质变化",
            "physiological_deviation": "生理偏离",
            "combined_anomaly": "复合异常",
            "sensor_anomaly": "传感器异常",
            "insufficient_evidence": "证据不足",
        }
        return f"{status_names.get(status, '分析提示')}：{risk_names.get(risk_type, risk_type)}"

    def build_dashboard(self, *, mode: str, now_utc: datetime) -> dict:
        if mode not in {"live", "replay"}:
            raise ValueError("mode必须是live或replay")
        now_utc = now_utc.astimezone(timezone.utc)
        water = self.repository.fetch_dashboard_water(
            self.config.run_id, self.config.tank_id
        )
        heart_channels = (
            self._demo_heart_channels(now_utc)
            if mode == "replay"
            else self.repository.fetch_latest_heart_channels(
                self.config.run_id, self.config.tank_id
            )
        )
        latest_input = self.repository.fetch_latest_model_input(
            self.config.run_id,
            self.config.tank_id,
            data_source="live",
        )
        live_ready = False
        if isinstance(latest_input, dict):
            heart = latest_input.get("heart_rate")
            live_ready = (
                isinstance(heart, dict)
                and isinstance(heart.get("valid_oyster_count"), int)
                and heart["valid_oyster_count"] >= 6
                and latest_input.get("data_source") == "live"
            )
        source = self.database.fetch_source_status(self.config.water_source_id)
        latest_analysis = self.repository.fetch_latest_analysis(
            self.config.run_id, self.config.tank_id, mode
        )
        alerts = self.repository.list_open_alerts(
            self.config.run_id, self.config.tank_id, data_source=mode
        )
        tasks = self.repository.list_pending_review_tasks(
            self.config.run_id, self.config.tank_id, data_source=mode
        )
        return {
            "generated_at": utc_text(now_utc),
            "mode": mode,
            "run_id": self.config.run_id,
            "water": self._water_view(water, now_utc),
            "heart_rate": self._heart_view(heart_channels),
            "device": self._device_view(source, water, now_utc),
            "analysis": asdict(latest_analysis) if latest_analysis else None,
            "alerts": {
                "open_count": len(alerts),
                "items": [asdict(item) for item in alerts],
            },
            "review_tasks": {
                "pending_count": len(tasks),
                "items": [asdict(item) for item in tasks],
            },
            "capabilities": {
                "dify_configured": self.dify_client is not None,
                "live_analysis_ready": self.dify_client is not None and live_ready,
                "replay_analysis_ready": (
                    self.dify_client is not None
                    and bool(self.replay_catalog.list_cases())
                ),
                "heart_connected": bool(heart_channels),
            },
        }

    def build_series(
        self, *, hours: int, now_utc: datetime, mode: str = "live"
    ) -> dict:
        if hours not in {1, 6, 24}:
            raise ValueError("hours只能是1、6或24")
        if mode not in {"live", "replay"}:
            raise ValueError("mode必须是live或replay")
        now_utc = now_utc.astimezone(timezone.utc)
        start = now_utc - timedelta(hours=hours)
        return {
            "hours": hours,
            "start": utc_text(start),
            "end": utc_text(now_utc),
            "water": self.repository.fetch_water_series(
                self.config.run_id, self.config.tank_id, start, now_utc
            ),
            "heart_rate": (
                self._demo_heart_series(start, now_utc)
                if mode == "replay"
                else self.repository.fetch_heart_series(
                    self.config.run_id, self.config.tank_id, start, now_utc
                )
            ),
        }

    @staticmethod
    def _empty_heart_individual(oyster_id: str) -> dict:
        return {
            "oyster_id": oyster_id,
            "bpm_mean": None,
            "bpm_min": None,
            "bpm_max": None,
            "bpm_std": None,
            "valid_minutes": 0,
            "expected_minutes": 10,
            "missing_rate": 1.0,
            "signal_quality": None,
            "quality_flag": "missing",
            "baseline_bpm": None,
            "baseline_mad": None,
            "deviation_pct": None,
            "robust_z": None,
            "direction": "unknown",
            "abnormal": False,
        }

    def _empty_heart_profiles(self, now_utc: datetime) -> dict:
        return {
            "data_source": "live",
            "synthetic": False,
            "generated_at": utc_text(now_utc.astimezone(timezone.utc)),
            "window_id": None,
            "window_start": None,
            "window_end": None,
            "expected_oyster_count": 8,
            "minimum_valid_oyster_count": 6,
            "valid_oyster_count": 0,
            "abnormal_oyster_count": 0,
            "abnormal_ratio": 0.0,
            "median_robust_z": None,
            "group_direction": "unknown",
            "baseline_ready": False,
            "individuals": [
                self._empty_heart_individual(f"O{index:02d}")
                for index in range(1, 9)
            ],
        }

    @classmethod
    def _demo_heart_reading(
        cls,
        oyster_index: int,
        observed_at: datetime,
        *,
        abnormal_progress: float = 1.0,
    ) -> dict:
        baseline = cls._DEMO_HEART_BASELINES[oyster_index - 1]
        phase = observed_at.timestamp() / 600.0
        offset = cls._DEMO_HEART_ABNORMAL_OFFSETS.get(oyster_index, 0.0)
        bpm = baseline + 1.1 * math.sin(phase + oyster_index * 0.55)
        bpm += offset * max(0.0, min(1.0, abnormal_progress))
        signal_quality = 0.89 + 0.04 * math.sin(phase * 0.17 + oyster_index)
        return {
            "oyster_id": f"O{oyster_index:02d}",
            "sensor_channel": oyster_index - 1,
            "bpm": round(bpm, 1),
            "signal_quality": round(max(0.82, min(0.97, signal_quality)), 2),
            "status": "valid",
            "flags": [],
            "observed_at": utc_text(observed_at),
        }

    @classmethod
    def _demo_heart_channels(cls, now_utc: datetime) -> list[dict]:
        return [
            cls._demo_heart_reading(index, now_utc)
            for index in range(1, len(cls._DEMO_HEART_BASELINES) + 1)
        ]

    @classmethod
    def _demo_heart_series(
        cls, start: datetime, end: datetime
    ) -> list[dict]:
        points: list[dict] = []
        cursor = start
        interval = timedelta(minutes=10)
        while cursor <= end:
            recent_progress = max(
                0.0,
                min(
                    1.0,
                    (cursor - (end - timedelta(hours=1))).total_seconds()
                    / timedelta(hours=1).total_seconds(),
                ),
            )
            points.extend(
                cls._demo_heart_reading(
                    index,
                    cursor,
                    abnormal_progress=recent_progress,
                )
                for index in range(1, len(cls._DEMO_HEART_BASELINES) + 1)
            )
            cursor += interval
        return points

    @classmethod
    def _demo_heart_profiles(cls, now_utc: datetime) -> dict:
        window_end = now_utc.replace(second=0, microsecond=0)
        window_start = window_end - timedelta(minutes=10)
        channels = cls._demo_heart_channels(window_end)
        individuals = []
        robust_z_values = []
        for channel in channels:
            oyster_index = int(channel["oyster_id"][1:])
            baseline = cls._DEMO_HEART_BASELINES[oyster_index - 1]
            deviation = channel["bpm"] - baseline
            baseline_mad = 1.9 if oyster_index in cls._DEMO_HEART_ABNORMAL_OFFSETS else 2.1
            robust_z = round(deviation / (1.4826 * baseline_mad), 2)
            robust_z_values.append(robust_z)
            abnormal = abs(robust_z) >= 2.5
            direction = (
                "elevated"
                if deviation > 2.5
                else "depressed"
                if deviation < -2.5
                else "stable"
            )
            bpm = channel["bpm"]
            individuals.append(
                {
                    "oyster_id": channel["oyster_id"],
                    "bpm_mean": bpm,
                    "bpm_min": round(bpm - 1.4, 1),
                    "bpm_max": round(bpm + 1.6, 1),
                    "bpm_std": 0.9 if not abnormal else 1.3,
                    "valid_minutes": 10,
                    "expected_minutes": 10,
                    "missing_rate": 0.0,
                    "signal_quality": channel["signal_quality"],
                    "quality_flag": "good" if channel["signal_quality"] >= 0.88 else "usable",
                    "baseline_bpm": baseline,
                    "baseline_mad": baseline_mad,
                    "deviation_pct": round(deviation / baseline * 100, 1),
                    "robust_z": robust_z,
                    "direction": direction,
                    "abnormal": abnormal,
                }
            )
        sorted_z = sorted(robust_z_values)
        median_z = (sorted_z[3] + sorted_z[4]) / 2
        abnormal_count = sum(item["abnormal"] for item in individuals)
        return {
            "data_source": "replay",
            "synthetic": True,
            "generated_at": utc_text(now_utc),
            "window_id": f"demo-heart-window-{window_end.strftime('%Y%m%dT%H%MZ')}",
            "window_start": utc_text(window_start),
            "window_end": utc_text(window_end),
            "expected_oyster_count": 8,
            "minimum_valid_oyster_count": 6,
            "valid_oyster_count": 8,
            "abnormal_oyster_count": abnormal_count,
            "abnormal_ratio": round(abnormal_count / 8, 3),
            "median_robust_z": round(median_z, 2),
            "group_direction": "mixed",
            "baseline_ready": True,
            "individuals": individuals,
        }

    def build_heart_profiles(
        self, *, now_utc: datetime, mode: str = "live"
    ) -> dict:
        if mode not in {"live", "replay"}:
            raise ValueError("mode必须是live或replay")
        now_utc = now_utc.astimezone(timezone.utc)
        if mode == "replay":
            return self._demo_heart_profiles(now_utc)
        payload = self.repository.fetch_latest_model_input(
            self.config.run_id,
            self.config.tank_id,
            data_source="live",
        )
        if (
            not isinstance(payload, dict)
            or payload.get("data_source") != "live"
            or payload.get("run_id") != self.config.run_id
            or payload.get("tank_id") != self.config.tank_id
        ):
            return self._empty_heart_profiles(now_utc)

        heart = payload.get("heart_rate")
        window = payload.get("window")
        if not isinstance(heart, dict) or not isinstance(window, dict):
            return self._empty_heart_profiles(now_utc)

        raw_individuals = heart.get("individuals")
        if not isinstance(raw_individuals, list):
            raw_individuals = []
        by_oyster = {
            item.get("oyster_id"): item
            for item in raw_individuals
            if isinstance(item, dict)
            and item.get("oyster_id") in {f"O{index:02d}" for index in range(1, 9)}
        }
        individuals = []
        for index in range(1, 9):
            oyster_id = f"O{index:02d}"
            default = self._empty_heart_individual(oyster_id)
            source = by_oyster.get(oyster_id, {})
            individuals.append(
                {
                    key: source.get(key, default[key])
                    for key in self._HEART_PROFILE_FIELDS
                }
            )

        return {
            "data_source": "live",
            "synthetic": False,
            "generated_at": utc_text(now_utc),
            "window_id": payload.get("window_id"),
            "window_start": window.get("window_start"),
            "window_end": window.get("window_end"),
            "expected_oyster_count": heart.get("expected_oyster_count", 8),
            "minimum_valid_oyster_count": heart.get(
                "minimum_valid_oyster_count", 6
            ),
            "valid_oyster_count": heart.get("valid_oyster_count", 0),
            "abnormal_oyster_count": heart.get("abnormal_oyster_count", 0),
            "abnormal_ratio": heart.get("abnormal_ratio", 0.0),
            "median_robust_z": heart.get("median_robust_z"),
            "group_direction": heart.get("group_direction", "unknown"),
            "baseline_ready": bool(heart.get("baseline_ready", False)),
            "individuals": individuals,
        }

    @staticmethod
    def _water_view(water: dict | None, now_utc: datetime) -> dict:
        if water is None:
            return {
                "status": "empty",
                "observed_at": None,
                "age_seconds": None,
                "stale": True,
                "metrics": {
                    "temperature_c": None,
                    "salinity_ppt": None,
                    "ph": None,
                    "dissolved_oxygen_mg_l": None,
                },
                "auxiliary": {"conductivity_ms_cm": None, "tds_mg_l": None},
            }
        observed = datetime.fromisoformat(
            water["observed_at"][:-1] + "+00:00"
        ).astimezone(timezone.utc)
        age = max(0, int((now_utc - observed).total_seconds()))
        return {
            "status": "available",
            "observed_at": water["observed_at"],
            "age_seconds": age,
            "stale": age > 180,
            "metrics": {
                key: water[key]
                for key in (
                    "temperature_c",
                    "salinity_ppt",
                    "ph",
                    "dissolved_oxygen_mg_l",
                )
            },
            "auxiliary": {
                "conductivity_ms_cm": water["conductivity_ms_cm"],
                "tds_mg_l": water["tds_mg_l"],
            },
        }

    @staticmethod
    def _heart_view(channels: list[dict]) -> dict:
        if channels:
            return {
                "status": "available",
                "observed_at": channels[0]["observed_at"],
                "channels": channels,
            }
        return {
            "status": "not_connected",
            "observed_at": None,
            "channels": [
                {
                    "oyster_id": f"O{index:02d}",
                    "sensor_channel": index - 1,
                    "bpm": None,
                    "signal_quality": None,
                    "status": "missing",
                    "flags": ["channel_missing"],
                    "observed_at": None,
                }
                for index in range(1, 9)
            ],
        }

    @staticmethod
    def _device_view(source, water: dict | None, now_utc: datetime) -> dict:
        if source is None:
            return {
                "status": "unknown",
                "platform_status": None,
                "sync_status": "unknown",
                "last_attempt_at": None,
                "last_success_at": None,
                "last_observed_at": water["observed_at"] if water else None,
                "last_error_category": None,
            }
        if source.sync_status in {"failed", "rate_limited", "auth_failed"}:
            status = "interface_error"
        elif source.platform_status == "OFFLINE":
            status = "offline"
        elif water is None:
            status = "data_lag"
        else:
            observed = datetime.fromisoformat(
                water["observed_at"][:-1] + "+00:00"
            ).astimezone(timezone.utc)
            status = (
                "online"
                if (now_utc - observed).total_seconds() <= 180
                else "data_lag"
            )
        return {
            "status": status,
            "platform_status": source.platform_status,
            "sync_status": source.sync_status,
            "last_attempt_at": source.last_attempt_at,
            "last_success_at": source.last_success_at,
            "last_observed_at": source.last_observed_at,
            "last_error_category": source.last_error_category,
        }
