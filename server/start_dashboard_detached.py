"""在 Windows 上以隐藏、脱离当前作业的方式启动软件演示服务。"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
import subprocess
import sys
import time


CREATE_BREAKAWAY_FROM_JOB = 0x01000000


def _clean_windows_environment(source: Mapping[str, str]) -> dict[str, str]:
    """按 Windows 的大小写不敏感规则移除重复环境变量。"""

    cleaned: dict[str, str] = {}
    normalized_keys: dict[str, str] = {}
    for key, value in source.items():
        normalized = key.casefold()
        previous = normalized_keys.get(normalized)
        if previous is not None:
            cleaned.pop(previous, None)
        cleaned[key] = value
        normalized_keys[normalized] = key
    return cleaned


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    log_path = project_root / "data" / "dashboard-detached.log"
    python_path = sys.argv[1] if len(sys.argv) > 1 else sys.executable
    port = sys.argv[2] if len(sys.argv) > 2 else "8000"
    environment = _clean_windows_environment(os.environ)
    environment.update(
        {
            "DIMAS_DATABASE_PATH": "data/dashboard-demo.sqlite3",
            "DIMAS_RUN_ID": "software_demo_001",
            "DIMAS_TANK_ID": "tank01",
            "DIMAS_API_HOST": "127.0.0.1",
            "DIMAS_API_PORT": port,
        }
    )
    environment.pop("DIMAS_DIFY_API_KEY", None)
    flags = (
        CREATE_BREAKAWAY_FROM_JOB
        | subprocess.CREATE_NEW_PROCESS_GROUP
        | subprocess.CREATE_NO_WINDOW
    )
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("ab") as log_file:
        process = subprocess.Popen(
            [python_path, "-m", "server.dimas_server.api_cli"],
            cwd=project_root,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            close_fds=True,
            creationflags=flags,
        )
    time.sleep(1.0)
    if process.poll() is not None:
        raise RuntimeError(f"演示服务启动失败，请查看日志：{log_path}")
    print(process.pid)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
