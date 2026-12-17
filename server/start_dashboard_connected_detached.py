"""在 Windows 上从本机配置启动联网版隐藏后台服务。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import time


CREATE_BREAKAWAY_FROM_JOB = 0x01000000
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")


def load_local_environment(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise FileNotFoundError(f"找不到本机运行配置：{path}")
    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        name, separator, value = line.partition("=")
        name = name.strip()
        if not separator or not ENV_NAME.fullmatch(name):
            raise ValueError(f"本机运行配置第{line_number}行无效")
        values[name] = value.strip()
    return values


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--env-file", default=".env.local")
    parser.add_argument("--port", default=None)
    parser.add_argument("--database", default=None)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--log", default="data/dashboard-connected-api.log")
    parser.add_argument("--startup-wait-seconds", type=float, default=1.5)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    project_root = Path(__file__).resolve().parents[1]
    env_path = Path(args.env_file)
    if not env_path.is_absolute():
        env_path = project_root / env_path
    environment = dict(os.environ)
    environment.update(load_local_environment(env_path))
    if not environment.get("DIMAS_DIFY_API_KEY", "").strip():
        raise ValueError("本机运行配置缺少DIMAS_DIFY_API_KEY")
    if args.port is not None:
        environment["DIMAS_API_PORT"] = str(args.port)
    if args.database is not None:
        environment["DIMAS_DATABASE_PATH"] = str(args.database)
    if args.run_id is not None:
        environment["DIMAS_RUN_ID"] = str(args.run_id)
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
            [args.python, "-m", "server.dimas_server.api_cli"],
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
            f"联网后台服务启动失败，退出码{return_code}，请查看日志：{log_path}"
        )
    print(process.pid)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
