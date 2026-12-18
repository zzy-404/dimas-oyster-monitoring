"""最终服务接口的安全环境配置。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping


class ConfigurationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ApiConfig:
    database_path: Path
    run_id: str
    tank_id: str
    water_source_id: str
    dify_base_url: str
    dify_api_key: str | None = field(repr=False)
    workflow_version: str
    replay_manifest: Path
    host: str
    port: int
    cors_origins: tuple[str, ...]
    live_analysis_enabled: bool = True
    live_analysis_interval_seconds: int = 600
    heart_device_id: str = "esp32-heart-01"
    heart_ingest_token: str | None = field(default=None, repr=False)


def _required(environ: Mapping[str, str], name: str) -> str:
    value = environ.get(name, "").strip()
    if not value:
        raise ConfigurationError(f"缺少必填环境变量{name}")
    return value


def _boolean(environ: Mapping[str, str], name: str, default: bool) -> bool:
    value = environ.get(name, str(default)).strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ConfigurationError(f"{name}必须是true或false")


def load_api_config(environ: Mapping[str, str]) -> ApiConfig:
    run_id = _required(environ, "DIMAS_RUN_ID")
    tank_id = environ.get("DIMAS_TANK_ID", "tank01").strip()
    if tank_id != "tank01":
        raise ConfigurationError("当前单缸协议的DIMAS_TANK_ID必须是tank01")
    port_text = environ.get("DIMAS_API_PORT", "8000").strip()
    try:
        port = int(port_text)
    except ValueError:
        raise ConfigurationError("DIMAS_API_PORT必须是整数") from None
    if not 1 <= port <= 65535:
        raise ConfigurationError("DIMAS_API_PORT必须在1至65535之间")
    cors_origins = tuple(
        value.strip()
        for value in environ.get(
            "DIMAS_CORS_ORIGINS",
            "http://127.0.0.1:5173,http://localhost:5173",
        ).split(",")
        if value.strip()
    )
    if not cors_origins:
        raise ConfigurationError("DIMAS_CORS_ORIGINS不能为空")
    live_analysis_enabled = _boolean(
        environ, "DIMAS_LIVE_ANALYSIS_ENABLED", True
    )
    interval_text = environ.get(
        "DIMAS_LIVE_ANALYSIS_INTERVAL_SECONDS", "600"
    ).strip()
    try:
        live_analysis_interval_seconds = int(interval_text)
    except ValueError:
        raise ConfigurationError(
            "DIMAS_LIVE_ANALYSIS_INTERVAL_SECONDS必须是整数"
        ) from None
    if live_analysis_interval_seconds <= 0:
        raise ConfigurationError(
            "DIMAS_LIVE_ANALYSIS_INTERVAL_SECONDS必须大于0"
        )
    api_key = environ.get("DIMAS_DIFY_API_KEY", "").strip() or None
    heart_device_id = environ.get(
        "DIMAS_HEART_DEVICE_ID", "esp32-heart-01"
    ).strip()
    if not heart_device_id:
        raise ConfigurationError("DIMAS_HEART_DEVICE_ID不能为空")
    heart_ingest_token = (
        environ.get("DIMAS_HEART_INGEST_TOKEN", "").strip() or None
    )
    return ApiConfig(
        database_path=Path(
            environ.get("DIMAS_DATABASE_PATH", "data/dimas.sqlite3").strip()
        ),
        run_id=run_id,
        tank_id=tank_id,
        water_source_id=environ.get(
            "DIMAS_WATER_SOURCE_ID", "mordeniot-1001"
        ).strip(),
        dify_base_url=environ.get(
            "DIMAS_DIFY_BASE_URL", "http://127.0.0.1/v1"
        ).strip(),
        dify_api_key=api_key,
        workflow_version=environ.get(
            "DIMAS_DIFY_WORKFLOW_VERSION", "oyster-monitoring-workflow-v1.6.1"
        ).strip(),
        replay_manifest=Path(
            environ.get(
                "DIMAS_REPLAY_MANIFEST",
                "demo_data/B6_v1.6/manifest.json",
            ).strip()
        ),
        host=environ.get("DIMAS_API_HOST", "127.0.0.1").strip(),
        port=port,
        cors_origins=cors_origins,
        live_analysis_enabled=live_analysis_enabled,
        live_analysis_interval_seconds=live_analysis_interval_seconds,
        heart_device_id=heart_device_id,
        heart_ingest_token=heart_ingest_token,
    )
