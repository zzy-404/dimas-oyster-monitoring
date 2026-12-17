"""独立水质采集进程的环境配置和命令行入口。"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Callable, Mapping, Sequence

from .database import DimasDatabase
from .processing import ProcessingConfig, WindowProcessingService
from .service_repository import ServiceRepository
from .water_collector import (
    SyncSummary,
    WaterCollector,
    WaterCollectorConfig,
)
from .water_vendor import MordeniotClient


class ConfigurationError(ValueError):
    """运行环境变量缺失或格式不合法。"""


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    account: str = field(repr=False)
    password: str = field(repr=False)
    base_url: str
    host_id: int
    run_id: str
    tank_id: str
    experiment_start: datetime
    database_path: Path
    poll_seconds: int


def _required(environ: Mapping[str, str], name: str) -> str:
    value = environ.get(name, "").strip()
    if not value:
        raise ConfigurationError(f"缺少必填环境变量{name}")
    return value


def _positive_integer(value: str, name: str) -> int:
    try:
        parsed = int(value)
    except ValueError:
        raise ConfigurationError(f"{name}必须是整数") from None
    if parsed <= 0:
        raise ConfigurationError(f"{name}必须大于0")
    return parsed


def load_runtime_config(environ: Mapping[str, str]) -> RuntimeConfig:
    """仅从显式传入的环境映射构造运行配置。"""

    account = _required(environ, "DIMAS_WATER_ACCOUNT")
    password = _required(environ, "DIMAS_WATER_PASSWORD")
    host_id = _positive_integer(
        _required(environ, "DIMAS_WATER_HOST_ID"), "DIMAS_WATER_HOST_ID"
    )
    run_id = _required(environ, "DIMAS_RUN_ID")
    experiment_text = _required(environ, "DIMAS_EXPERIMENT_START")
    try:
        experiment_start = datetime.fromisoformat(experiment_text)
    except ValueError:
        raise ConfigurationError("DIMAS_EXPERIMENT_START不是有效ISO时间") from None
    if experiment_start.utcoffset() is None:
        raise ConfigurationError("DIMAS_EXPERIMENT_START必须包含时区")

    base_url = environ.get(
        "DIMAS_WATER_BASE_URL", "https://userapi.mordeniot.com"
    ).strip()
    if not base_url:
        raise ConfigurationError("DIMAS_WATER_BASE_URL不能为空")
    tank_id = environ.get("DIMAS_TANK_ID", "tank01").strip()
    if tank_id != "tank01":
        raise ConfigurationError("当前单缸协议的DIMAS_TANK_ID必须是tank01")
    database_path = Path(
        environ.get("DIMAS_DATABASE_PATH", "data/dimas.sqlite3").strip()
    )
    poll_seconds = _positive_integer(
        environ.get("DIMAS_WATER_POLL_SECONDS", "60"),
        "DIMAS_WATER_POLL_SECONDS",
    )
    if poll_seconds < 60:
        raise ConfigurationError("DIMAS_WATER_POLL_SECONDS必须至少为60秒")
    return RuntimeConfig(
        account=account,
        password=password,
        base_url=base_url,
        host_id=host_id,
        run_id=run_id,
        tank_id=tank_id,
        experiment_start=experiment_start,
        database_path=database_path,
        poll_seconds=poll_seconds,
    )


def _collector_config(config: RuntimeConfig) -> WaterCollectorConfig:
    source_id = f"mordeniot-{config.host_id}"
    return WaterCollectorConfig(
        source_id=source_id,
        run_id=config.run_id,
        tank_id=config.tank_id,
        device_id=source_id,
        host_id=config.host_id,
        experiment_start=config.experiment_start,
    )


def _overall_status(*summaries: SyncSummary) -> str:
    statuses = {summary.status for summary in summaries}
    for status in ("auth_failed", "rate_limited", "failed", "partial"):
        if status in statuses:
            return status
    return "success"


def _sanitized_result(
    hosts: SyncSummary,
    realtime: SyncSummary,
    history: SyncSummary,
) -> dict[str, object]:
    return {
        "sync_status": _overall_status(hosts, realtime, history),
        "device_status": realtime.status,
        "fetched_count": history.fetched_count,
        "inserted_count": history.inserted_count,
        "duplicate_count": history.duplicate_count,
        "rejected_count": history.rejected_count,
        "latest_observed_at": history.latest_observed_at,
    }


def execute_once(
    config: RuntimeConfig,
    *,
    client: MordeniotClient | None = None,
    now_utc: datetime | None = None,
) -> dict[str, object]:
    """执行一次只读设备核验、实时刷新和历史同步。"""

    owned_client = client is None
    vendor = client or MordeniotClient(
        config.account,
        config.password,
        base_url=config.base_url,
    )
    now = now_utc or datetime.now(timezone.utc)
    try:
        with DimasDatabase(config.database_path) as database:
            collector = WaterCollector(vendor, database, _collector_config(config))
            hosts = collector.sync_hosts(now)
            realtime = collector.sync_realtime(now)
            history = collector.sync_history(now)
            return _sanitized_result(hosts, realtime, history)
    finally:
        if owned_client:
            vendor.close()


def run_forever(
    config: RuntimeConfig,
    *,
    output: Callable[[str], None] = print,
    sleeper: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] | None = None,
    client: MordeniotClient | None = None,
    database: DimasDatabase | None = None,
) -> int:
    """长期运行单实例采集循环，直到收到键盘中断。"""

    owned_client = client is None
    owned_database = database is None
    vendor = client or MordeniotClient(
        config.account, config.password, base_url=config.base_url
    )
    store = database or DimasDatabase(config.database_path)
    store.initialize()
    collector = WaterCollector(vendor, store, _collector_config(config))
    processor = WindowProcessingService(
        store,
        ServiceRepository(store),
        ProcessingConfig(
            run_id=config.run_id,
            tank_id=config.tank_id,
            experiment_start=config.experiment_start,
        ),
    )
    now_provider = clock or (lambda: datetime.now(timezone.utc))
    iteration = 0
    last_hosts: SyncSummary | None = None
    last_realtime: SyncSummary | None = None
    try:
        while True:
            now = now_provider()
            if iteration % 60 == 0:
                last_hosts = collector.sync_hosts(now)
            if iteration % 5 == 0:
                last_realtime = collector.sync_realtime(now)
            history = collector.sync_history(now)
            processor.process_due(now)
            if last_hosts is None:
                last_hosts = SyncSummary("success", 0, 0, 0, 0, 0, None, None)
            if last_realtime is None:
                last_realtime = SyncSummary(
                    "failed", 0, 0, 0, 0, 0, None, "not_checked"
                )
            output(
                json.dumps(
                    _sanitized_result(last_hosts, last_realtime, history),
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            )
            iteration += 1
            sleeper(float(config.poll_seconds))
    except KeyboardInterrupt:
        return 0
    finally:
        if owned_database:
            store.close()
        if owned_client:
            vendor.close()


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="DI-MAS水质采集进程")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="执行一次后退出")
    mode.add_argument("command", nargs="?", choices=("run",), help="持续采集")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_argument_parser().parse_args(argv)
    config = load_runtime_config(os.environ)
    if arguments.once:
        print(
            json.dumps(
                execute_once(config),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
        return 0
    return run_forever(config)


if __name__ == "__main__":
    raise SystemExit(main())
