from __future__ import annotations

import copy
import uuid
from pathlib import Path
from typing import Any

import yaml

try:
    from tools import build_b6_v1 as base
    from tools import build_b6_v1_3 as v13
except ModuleNotFoundError:
    import build_b6_v1 as base
    import build_b6_v1_3 as v13


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESTINATION = (
    ROOT
    / "基线模型和消融模型"
    / "最终版"
    / "DI-MAS-B6-v1.4-dify-1.16-compatible.yml"
)

IDS = dict(v13.IDS)
IDS.update(
    {
        "terminal_aggregator": "2400000000001",
        "unified_end": "2400000000002",
    }
)

NODE_TYPES = dict(v13.NODE_TYPES)
NODE_TYPES.update(
    {
        IDS["terminal_aggregator"]: "variable-aggregator",
        IDS["unified_end"]: "end",
    }
)

LEGACY_END_IDS = {
    IDS["quick_end"],
    IDS["first_end"],
    IDS["second_end"],
    IDS["first_written_end"],
    IDS["second_written_end"],
    IDS["human_end"],
}

# Dify变量聚合器返回列表中第一个已执行节点的值，因此必须由最深路径向公共入口排序。
AGGREGATION_SOURCES = (
    IDS["second_write_result"],
    IDS["second_case_builder"],
    IDS["first_write_result"],
    IDS["first_case_builder"],
    IDS["gate"],
)

TERMINAL_ROUTES = (
    (IDS["full_branch"], "false"),
    (IDS["first_memory_branch"], "false"),
    (IDS["first_write_result"], "source"),
    (IDS["second_memory_branch"], "false"),
    (IDS["second_human_branch"], "false"),
    (IDS["second_human_branch"], "true"),
)


def _edge(source: str, target: str, source_handle: str = "source") -> dict[str, Any]:
    return {
        "data": {
            "isInIteration": False,
            "isInLoop": False,
            "sourceType": NODE_TYPES[source],
            "targetType": NODE_TYPES[target],
        },
        "id": f"{source}-{source_handle}-{target}-target",
        "source": source,
        "sourceHandle": source_handle,
        "target": target,
        "targetHandle": "target",
        "type": "custom",
        "zIndex": 0,
    }


def _group_id(output: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"dimas-b6-v1.4:{output}"))


def _terminal_aggregator_node() -> dict[str, Any]:
    groups = [
        {
            "groupId": _group_id(output),
            "group_name": output,
            "output_type": "string",
            "variables": [[source, output] for source in AGGREGATION_SOURCES],
        }
        for output in base.VISIBLE_OUTPUTS
    ]
    data = {
        "advanced_settings": {
            "group_enabled": True,
            "groups": groups,
        },
        "desc": "汇合六条互斥终止路径，并保持统一的六字段输出协议。",
        "output_type": "string",
        "selected": False,
        "title": "统一终审结果聚合器",
        "type": "variable-aggregator",
        "variables": groups[0]["variables"],
    }
    return base._node(IDS["terminal_aggregator"], data, 7450, 1020, 500)


def _unified_end_node() -> dict[str, Any]:
    data = {
        "desc": "Dify 1.16兼容的唯一工作流输出节点。",
        "outputs": [
            {
                "value_selector": [IDS["terminal_aggregator"], output, "output"],
                "value_type": "string",
                "variable": output,
            }
            for output in base.VISIBLE_OUTPUTS
        ],
        "selected": False,
        "title": "统一结果输出",
        "type": "end",
    }
    return base._node(IDS["unified_end"], data, 7790, 1080, 366)


def build_workflow() -> dict[str, Any]:
    workflow = copy.deepcopy(v13.build_workflow())
    workflow["app"]["name"] = "DI-MAS-B6-v1.4-dify-1.16-compatible"
    workflow["app"]["description"] = (
        "单缸含DO与8只个体心率的连续监测工作流；保留完整双领域二审、"
        "待审核病例草稿写入和人工审核分支，并以单一输出节点兼容Dify 1.16。"
    )

    graph = workflow["workflow"]["graph"]
    graph["nodes"] = [
        node
        for node in graph["nodes"]
        if node["id"] not in LEGACY_END_IDS
    ]
    graph["edges"] = [
        edge
        for edge in graph["edges"]
        if edge["source"] not in LEGACY_END_IDS and edge["target"] not in LEGACY_END_IDS
    ]

    graph["nodes"].extend([_terminal_aggregator_node(), _unified_end_node()])
    graph["edges"].extend(
        [
            _edge(source, IDS["terminal_aggregator"], source_handle)
            for source, source_handle in TERMINAL_ROUTES
        ]
        + [_edge(IDS["terminal_aggregator"], IDS["unified_end"])]
    )
    graph["viewport"] = {"x": -80, "y": 80, "zoom": 0.36}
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
