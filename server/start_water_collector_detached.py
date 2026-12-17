"""在 Windows 上以脱离当前终端的方式启动水质采集进程。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

from .start_dashboard_connected_detached import (
    CREATE_BREAKAWAY_FROM_JOB,
    load_local_environment,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--env-file", default=".env.local")
    parser.add_argument("--database", default=None)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--log", default="data/live-water-collector.log")
    parser.add_argument("--startup-wait-seconds", type=float, default=2.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    project_root = Path(__file__).resolve().parents[1]
    env_path = Path(args.env_file)
    if not env_path.is_absolute():
        env_path = project_root / env_path

    environment = dict(os.environ)
    environment.update(load_local_environment(env_path))
    if args.database is not None:
        environment["DIMAS_DATABASE_PATH"] = str(args.database)
    if args.run_id is not None:
        environment["DIMAS_RUN_ID"] = str(args.run_id)

    required = (
        "DIMAS_WATER_ACCOUNT",
        "DIMAS_WATER_PASSWORD",
        "DIMAS_WATER_HOST_ID",
        "DIMAS_EXPERIMENT_START",
        "DIMAS_RUN_ID",
        "DIMAS_DATABASE_PATH",
    )
    missing = [name for name in required if not environment.get(name, "").strip()]
    if missing:
        raise ValueError("水质采集配置缺少：" + ", ".join(missing))
    if args.startup_wait_seconds <= 0:
        raise ValueError("启动等待时间必须大于0")

    log_path = Path(args.log)
    if not log_path.is_absolute():
        log_path = project_root / log_path
    log_path.parent.mkdir(parents=True, exist_ok=True)
    flags = (
        CREATE_BREAKAWAY_FROM_JOB
        | subprocess.CREATE_NEW_PROCESS_GROUP
        | subprocess.CREATE_NO_WINDOW
    )
    with log_path.open("ab") as log_file:
        process = subprocess.Popen(
            [args.python, "-u", "-m", "server.dimas_server.water_cli", "run"],
            cwd=project_root,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            close_fds=True,
            creationflags=flags,
        )
        time.sleep(args.startup_wait_seconds)
        return_code = process.poll()
    if return_code is not None:
        raise RuntimeError(
            f"水质采集进程启动失败，退出码{return_code}，请查看日志：{log_path}"
        )
    print(process.pid)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
