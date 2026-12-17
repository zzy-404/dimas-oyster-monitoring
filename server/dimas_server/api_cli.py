"""启动 DI-MAS FastAPI 服务。"""

from __future__ import annotations

import os

import uvicorn

from .api import create_app
from .api_config import load_api_config


def main() -> int:
    config = load_api_config(os.environ)
    uvicorn.run(
        create_app(config),
        host=config.host,
        port=config.port,
        log_level="info",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
