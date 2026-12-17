from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

try:
    from tools import build_b6_v1_5 as v15
except ModuleNotFoundError:
    import build_b6_v1_5 as v15


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESTINATION = (
    ROOT
    / "基线模型和消融模型"
    / "最终版"
    / "DI-MAS-B6-v1.5.1-runtime-hardening.yml"
)


def build_workflow() -> dict[str, Any]:
    workflow = copy.deepcopy(v15.build_workflow())
    workflow["app"]["name"] = "DI-MAS-B6-v1.5.1-runtime-hardening"
    workflow["app"]["description"] = (
        "B6 v1.5.1运行稳定性热修复版：保留v1.5动态仲裁RAG、双领域二审、"
        "待审病例草稿与人工升级；增加确定性传感器安全下限、非空终审文本、"
        "单领域非同步响应去伪冲突、简体中文约束和零温度推理。"
    )
    return workflow


def write_workflow(destination: Path = DEFAULT_DESTINATION) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        yaml.safe_dump(build_workflow(), allow_unicode=True, sort_keys=False, width=1000),
        encoding="utf-8",
    )
    return destination


if __name__ == "__main__":
    print(write_workflow())
