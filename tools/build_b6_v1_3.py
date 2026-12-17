from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import yaml

try:
    from tools import build_b6_v1 as base
    from tools import build_b6_v1_2 as v12
except ModuleNotFoundError:
    import build_b6_v1 as base
    import build_b6_v1_2 as v12


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESTINATION = (
    ROOT
    / "基线模型和消融模型"
    / "最终版"
    / "DI-MAS-B6-v1.3-pending-memory-human-review-candidate.yml"
)

PENDING_MEMORY_DATASET_ID = "2526c12f-ae87-4a14-92b0-4c65972a932c"

IDS = dict(v12.IDS)
IDS.update(
    {
        "first_case_builder": "2300000000053",
        "first_memory_branch": "2300000000054",
        "first_memory_http": "2300000000055",
        "first_write_result": "2300000000056",
        "first_written_end": "2300000000057",
        "second_case_builder": "2300000000075",
        "second_memory_branch": "2300000000076",
        "second_memory_http": "2300000000077",
        "second_write_result": "2300000000078",
        "second_human_branch": "2300000000079",
        "second_written_end": "2300000000080",
        "human_end": "2300000000081",
    }
)

NODE_TYPES = dict(v12.NODE_TYPES)
NODE_TYPES.update(
    {
        IDS["first_case_builder"]: "code",
        IDS["first_memory_branch"]: "if-else",
        IDS["first_memory_http"]: "http-request",
        IDS["first_write_result"]: "code",
        IDS["first_written_end"]: "end",
        IDS["second_case_builder"]: "code",
        IDS["second_memory_branch"]: "if-else",
        IDS["second_memory_http"]: "http-request",
        IDS["second_write_result"]: "code",
        IDS["second_human_branch"]: "if-else",
        IDS["second_written_end"]: "end",
        IDS["human_end"]: "end",
    }
)

CASE_DRAFT_OUTPUTS = {
    **{name: "string" for name in base.VISIBLE_OUTPUTS},
    "should_write_pending_memory": "boolean",
    "needs_human_review": "boolean",
    "candidate_id": "string",
    "request_body_json": "string",
}

WRITE_RESULT_OUTPUTS = {
    **{name: "string" for name in base.VISIBLE_OUTPUTS},
    "needs_human_review": "boolean",
    "memory_write_ok": "boolean",
}


def _build_case_draft_code(adjudication_round: str) -> str:
    round_literal = json.dumps(adjudication_round, ensure_ascii=False)
    return f'''
import json
import re


ADJUDICATION_ROUND = {round_literal}
ALLOWED_CASE_TYPES = {{
    "water_quality_shift",
    "physiological_deviation",
    "combined_anomaly",
    "sensor_anomaly",
    "uncertain_case",
}}


def parse_object(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {{}}
        except Exception:
            return {{}}
    return {{}}


def normalize_candidate(result):
    window_id = str(result.get("window_id", "unknown_window"))
    status = str(result.get("status", "uncertain"))
    risk_type = str(result.get("risk_type", "insufficient_evidence"))
    summary = str(result.get("summary", "当前证据不足。"))
    needs_review = bool(result.get("needs_human_review", False))
    raw = result.get("memory_candidate")

    should_write = status != "normal" and (isinstance(raw, dict) or needs_review)
    if not should_write:
        return None, False, needs_review

    candidate_id = f"{{window_id}}:{{ADJUDICATION_ROUND}}"[:160]
    if isinstance(raw, dict):
        candidate_id = str(raw.get("candidate_id", candidate_id)).strip()[:160] or candidate_id
        case_type = str(raw.get("case_type", risk_type))
        pattern = str(raw.get("pattern", summary)).strip() or summary
        evidence_window_ids = raw.get("evidence_window_ids", [window_id])
        if not isinstance(evidence_window_ids, list) or not evidence_window_ids:
            evidence_window_ids = [window_id]
    else:
        case_type = risk_type
        pattern = summary
        evidence_window_ids = [window_id]

    if case_type not in ALLOWED_CASE_TYPES:
        case_type = "uncertain_case"
    candidate = {{
        "candidate_id": candidate_id,
        "case_type": case_type,
        "pattern": pattern[:2000],
        "evidence_window_ids": list(dict.fromkeys(str(item) for item in evidence_window_ids if str(item))),
        "review_status": "pending",
    }}
    if not candidate["evidence_window_ids"]:
        candidate["evidence_window_ids"] = [window_id]
    return candidate, True, needs_review


def safe_name(value):
    text = re.sub(r"[^0-9A-Za-z._-]+", "_", str(value)).strip("_")
    return text[:120] or "unknown_case"


def main(result_json):
    result = parse_object(result_json)
    candidate, should_write, needs_review = normalize_candidate(result)
    if candidate is not None:
        result["memory_candidate"] = candidate

    normalized_result_json = json.dumps(result, ensure_ascii=False, sort_keys=True)
    request_body_json = "{{}}"
    candidate_id = ""
    if should_write and candidate is not None:
        candidate_id = candidate["candidate_id"]
        header = [
            f"CASE_ID: {{candidate_id}}",
            f"WINDOW_ID: {{result.get('window_id', '')}}",
            f"ADJUDICATION_ROUND: {{ADJUDICATION_ROUND}}",
            f"STATUS: {{result.get('status', 'uncertain')}}",
            f"RISK_TYPE: {{result.get('risk_type', 'insufficient_evidence')}}",
            f"EVIDENCE_STRENGTH: {{result.get('evidence_strength', 'low')}}",
            "MEMORY_STATUS: pending",
            f"HUMAN_REVIEW_REQUIRED: {{str(needs_review).lower()}}",
        ]
        document_text = (
            "\\n".join(header)
            + "\\n\\nCASE SUMMARY\\n"
            + str(result.get("summary", ""))
            + "\\n\\nRECOMMENDED ACTION\\n"
            + str(result.get("action", ""))
            + "\\n\\nFULL RESULT JSON\\n"
            + normalized_result_json
        )
        request_body_json = json.dumps(
            {{
                "name": f"待审核病例_{{safe_name(candidate_id)}}",
                "text": document_text,
                "indexing_technique": "high_quality",
                "process_rule": {{"mode": "automatic"}},
            }},
            ensure_ascii=False,
        )

    return {{
        "window_id": str(result.get("window_id", "")),
        "analysis_route": str(result.get("analysis_route", "")),
        "status": str(result.get("status", "uncertain")),
        "summary": str(result.get("summary", "当前证据不足。")),
        "action": str(result.get("action", "人工复核原始数据。")),
        "result_json": normalized_result_json,
        "should_write_pending_memory": should_write,
        "needs_human_review": needs_review,
        "candidate_id": candidate_id,
        "request_body_json": request_body_json,
    }}
'''


WRITE_RESULT_CODE = r'''
import json


def parse_object(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def to_status_code(value):
    try:
        return int(value)
    except Exception:
        return 0


def main(window_id, analysis_route, status, summary, action, result_json, status_code):
    code = to_status_code(status_code)
    write_ok = 200 <= code < 300
    result = parse_object(result_json)
    agent_outputs = result.get("agent_outputs")
    if not isinstance(agent_outputs, dict):
        agent_outputs = {}
        result["agent_outputs"] = agent_outputs
    agent_outputs["memory_persistence"] = {
        "target": "pending_case_memory",
        "attempted": True,
        "written": write_ok,
        "status_code": code,
    }
    if not write_ok:
        suffix = "待审核病例草稿写入失败，请按candidate_id人工补录；本次分析结论仍有效。"
        action = f"{action}；{suffix}" if action else suffix
        result["action"] = action

    return {
        "window_id": str(window_id),
        "analysis_route": str(analysis_route),
        "status": str(status),
        "summary": str(summary),
        "action": str(action),
        "result_json": json.dumps(result, ensure_ascii=False, sort_keys=True),
        "needs_human_review": bool(result.get("needs_human_review", False)),
        "memory_write_ok": write_ok,
    }
'''


def _variable(source: str, output: str, name: str, value_type: str = "string") -> dict[str, Any]:
    return base._variable(source, output, name, value_type)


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


def _http_node(node_id: str, title: str, body_source: str, x: float, y: float) -> dict[str, Any]:
    data = {
        "authorization": {"config": None, "type": "no-auth"},
        "body": {
            "data": [
                {
                    "id": f"{node_id}-body",
                    "key": "",
                    "type": "text",
                    "value": f"{{{{#{body_source}.request_body_json#}}}}",
                }
            ],
            "type": "json",
        },
        "default_value": [{"key": "status_code", "type": "number", "value": 0}],
        "error_strategy": "default-value",
        "headers": "Authorization: Bearer {{#env.PENDING_MEMORY_API_KEY#}}\nContent-Type: application/json",
        "method": "post",
        "params": "",
        "retry_config": {"max_retries": 2, "retry_enabled": True, "retry_interval": 500},
        "selected": False,
        "ssl_verify": True,
        "timeout": {"max_connect_timeout": 0, "max_read_timeout": 0, "max_write_timeout": 0},
        "title": title,
        "type": "http-request",
        "url": "{{#env.DIFY_SERVICE_API_BASE_URL#}}/datasets/{{#env.PENDING_MEMORY_DATASET_ID#}}/document/create_by_text",
        "variables": [],
    }
    return base._node(node_id, data, x, y, 190)


def _case_builder_node(node_id: str, title: str, source: str, round_name: str, x: float, y: float) -> dict[str, Any]:
    return base._code_node(
        node_id,
        title,
        _build_case_draft_code(round_name),
        [_variable(source, "result_json", "result_json")],
        CASE_DRAFT_OUTPUTS,
        x,
        y,
    )


def _write_result_node(node_id: str, title: str, source: str, http_source: str, x: float, y: float) -> dict[str, Any]:
    variables = [
        _variable(source, output, output)
        for output in base.VISIBLE_OUTPUTS
    ]
    variables.append(_variable(http_source, "status_code", "status_code", "number"))
    return base._code_node(node_id, title, WRITE_RESULT_CODE, variables, WRITE_RESULT_OUTPUTS, x, y)


def _environment_variables() -> list[dict[str, Any]]:
    return [
        {
            "description": "Dify服务API根地址；Docker Desktop下由容器访问宿主机。",
            "id": "6d745557-234d-4cbf-a967-0b0b165343ad",
            "name": "DIFY_SERVICE_API_BASE_URL",
            "selector": ["env", "DIFY_SERVICE_API_BASE_URL"],
            "value": "http://host.docker.internal/v1",
            "value_type": "string",
        },
        {
            "description": "仅用于写入待审核病例草稿本，不能填写已审核病例库编号。",
            "id": "d69376f0-411d-4d9b-a128-487bcb869707",
            "name": "PENDING_MEMORY_DATASET_ID",
            "selector": ["env", "PENDING_MEMORY_DATASET_ID"],
            "value": PENDING_MEMORY_DATASET_ID,
            "value_type": "string",
        },
        {
            "description": "Dify知识库服务API密钥；导入后在环境变量中填写。",
            "id": "e3e06ff5-20ca-45f4-883f-a4dd3b21c9fa",
            "name": "PENDING_MEMORY_API_KEY",
            "selector": ["env", "PENDING_MEMORY_API_KEY"],
            "value": "",
            "value_type": "secret",
        },
    ]


def _replace_node(nodes: list[dict[str, Any]], replacement: dict[str, Any]) -> None:
    for index, node in enumerate(nodes):
        if node["id"] == replacement["id"]:
            nodes[index] = replacement
            return
    raise KeyError(f"未找到待替换节点：{replacement['id']}")


def _build_added_nodes() -> list[dict[str, Any]]:
    return [
        _case_builder_node(
            IDS["first_case_builder"],
            "首轮待审核病例构建器",
            IDS["first_finalizer"],
            "first_pass",
            4050,
            40,
        ),
        base._if_node(
            IDS["first_memory_branch"],
            "首轮是否写入草稿本",
            IDS["first_case_builder"],
            "should_write_pending_memory",
            4390,
            40,
        ),
        _http_node(
            IDS["first_memory_http"],
            "写入草稿本知识库（首轮）",
            IDS["first_case_builder"],
            4730,
            -120,
        ),
        _write_result_node(
            IDS["first_write_result"],
            "首轮草稿写入结果整理",
            IDS["first_case_builder"],
            IDS["first_memory_http"],
            5070,
            -120,
        ),
        base._end_node(IDS["first_written_end"], "首轮结果输出（已尝试写草稿）", IDS["first_write_result"], 5410, -160),
        _case_builder_node(
            IDS["second_case_builder"],
            "二审待审核病例构建器",
            IDS["second_finalizer"],
            "second_pass",
            5410,
            550,
        ),
        base._if_node(
            IDS["second_memory_branch"],
            "二审是否写入草稿本",
            IDS["second_case_builder"],
            "should_write_pending_memory",
            5750,
            550,
        ),
        _http_node(
            IDS["second_memory_http"],
            "写入草稿本知识库（二审）",
            IDS["second_case_builder"],
            6090,
            430,
        ),
        _write_result_node(
            IDS["second_write_result"],
            "二审草稿写入结果整理",
            IDS["second_case_builder"],
            IDS["second_memory_http"],
            6430,
            430,
        ),
        base._if_node(
            IDS["second_human_branch"],
            "二审后是否转人工审核",
            IDS["second_write_result"],
            "needs_human_review",
            6770,
            430,
        ),
        base._end_node(IDS["second_written_end"], "二审结果输出（已尝试写草稿）", IDS["second_write_result"], 7110, 220),
        base._end_node(IDS["human_end"], "人工审核输出", IDS["second_write_result"], 7110, 610),
    ]


def _build_added_edges() -> list[dict[str, Any]]:
    return [
        _edge(IDS["first_finalizer"], IDS["first_case_builder"]),
        _edge(IDS["first_case_builder"], IDS["first_memory_branch"]),
        _edge(IDS["first_memory_branch"], IDS["first_memory_http"], "true"),
        _edge(IDS["first_memory_http"], IDS["first_write_result"]),
        _edge(IDS["first_write_result"], IDS["first_written_end"]),
        _edge(IDS["first_memory_branch"], IDS["first_end"], "false"),
        _edge(IDS["second_finalizer"], IDS["second_case_builder"]),
        _edge(IDS["second_case_builder"], IDS["second_memory_branch"]),
        _edge(IDS["second_memory_branch"], IDS["second_memory_http"], "true"),
        _edge(IDS["second_memory_http"], IDS["second_write_result"]),
        _edge(IDS["second_write_result"], IDS["second_human_branch"]),
        _edge(IDS["second_human_branch"], IDS["human_end"], "true"),
        _edge(IDS["second_human_branch"], IDS["second_written_end"], "false"),
        _edge(IDS["second_memory_branch"], IDS["second_end"], "false"),
    ]


def build_workflow() -> dict[str, Any]:
    workflow = copy.deepcopy(v12.build_workflow())
    workflow["app"]["name"] = "DI-MAS-B6-v1.3-pending-memory-human-review"
    workflow["app"]["description"] = (
        "单缸含DO与8只个体心率的连续监测工作流；保留完整双领域二审，"
        "将候选病例写入待审核草稿本，并对二审未决结果显式转人工审核。"
    )
    workflow["workflow"]["environment_variables"] = _environment_variables()

    graph = workflow["workflow"]["graph"]
    nodes = graph["nodes"]
    edges = graph["edges"]
    edges[:] = [
        edge
        for edge in edges
        if not (
            (edge["source"] == IDS["first_finalizer"] and edge["target"] == IDS["first_end"])
            or (edge["source"] == IDS["second_finalizer"] and edge["target"] == IDS["second_end"])
        )
    ]

    _replace_node(nodes, base._end_node(IDS["first_end"], "首轮结果输出（无需写草稿）", IDS["first_case_builder"], 4730, 170))
    _replace_node(nodes, base._end_node(IDS["second_end"], "二审结果输出（无需写草稿）", IDS["second_case_builder"], 6090, 850))
    nodes.extend(_build_added_nodes())
    edges.extend(_build_added_edges())
    graph["viewport"] = {"x": -80, "y": 80, "zoom": 0.40}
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
