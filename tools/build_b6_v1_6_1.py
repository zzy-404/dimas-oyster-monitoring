from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import yaml

try:
    from tools import build_b6_v1_6 as v16
except ModuleNotFoundError:
    import build_b6_v1_6 as v16


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESTINATION = (
    ROOT
    / "基线模型和消融模型"
    / "最终版"
    / "DI-MAS-B6-v1.6.1-memory-policy-hardening.yml"
)

BIOLOGICAL_CASE_TYPES = {
    "water_quality_shift",
    "physiological_deviation",
    "combined_anomaly",
}


def _memory_builder_code(adjudication_round: str) -> str:
    round_literal = json.dumps(adjudication_round, ensure_ascii=False)
    biological_types = json.dumps(
        sorted(BIOLOGICAL_CASE_TYPES), ensure_ascii=False
    )
    return f'''
import json
import re


ADJUDICATION_ROUND = {round_literal}
BIOLOGICAL_CASE_TYPES = set({biological_types})
CASE_SEPARATOR = "\\n\\n---CASE-END---\\n\\n"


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


def as_list(value):
    return value if isinstance(value, list) else []


def clean_text(value, limit):
    text = re.sub(r"\\s+", " ", str(value or "")).strip()
    return text[:limit]


def unique_texts(values, limit, item_limit):
    result = []
    seen = set()
    for value in as_list(values):
        text = clean_text(value, item_limit)
        if text and text not in seen:
            seen.add(text)
            result.append(text)
        if len(result) >= limit:
            break
    return result


def safe_name(value):
    text = re.sub(r"[^0-9A-Za-z._-]+", "_", str(value)).strip("_")
    return text[:120] or "unknown_case"


def select_candidate(result):
    window_id = clean_text(result.get("window_id", "unknown_window"), 120)
    status = clean_text(result.get("status", "uncertain"), 40)
    risk_type = clean_text(result.get("risk_type", "insufficient_evidence"), 80)
    needs_review = bool(result.get("needs_human_review", False))

    is_sensor_only = status == "sensor_check" or risk_type == "sensor_anomaly"
    if is_sensor_only:
        return None, False, needs_review

    if status == "warning" and risk_type in BIOLOGICAL_CASE_TYPES:
        case_type = risk_type
    elif status == "uncertain" and needs_review:
        case_type = "uncertain_case"
    else:
        return None, False, needs_review

    raw = result.get("memory_candidate")
    raw = raw if isinstance(raw, dict) else {{}}
    summary = clean_text(result.get("summary", "当前证据不足。"), 800)
    pattern = clean_text(raw.get("pattern", summary), 600) or summary
    evidence_window_ids = unique_texts(
        raw.get("evidence_window_ids", [window_id]), 8, 120
    )
    if not evidence_window_ids:
        evidence_window_ids = [window_id]

    candidate = {{
        "candidate_id": f"{{window_id}}:{{ADJUDICATION_ROUND}}"[:160],
        "case_type": case_type,
        "pattern": pattern,
        "evidence_window_ids": evidence_window_ids,
        "review_status": "pending",
    }}
    return candidate, True, needs_review


def evidence_lines(result):
    lines = []
    for item in as_list(result.get("evidence")):
        if isinstance(item, dict):
            source = clean_text(item.get("source", "unknown"), 80)
            variable = clean_text(item.get("variable", "unknown"), 80)
            reliability = clean_text(item.get("reliability", "unknown"), 40)
            observation = clean_text(item.get("observation", ""), 360)
            if observation:
                lines.append(
                    f"- SOURCE={{source}} | VARIABLE={{variable}} | "
                    f"RELIABILITY={{reliability}} | OBSERVATION={{observation}}"
                )
        else:
            observation = clean_text(item, 360)
            if observation:
                lines.append(f"- OBSERVATION={{observation}}")
        if len(lines) >= 5:
            break
    return lines or ["- 当前终审结果未提供可压缩的结构化证据，需人工回查原始窗口。"]


def build_case_card(result, candidate, needs_review):
    trigger_reasons = unique_texts(result.get("trigger_reasons"), 8, 240)
    trigger_lines = [f"- {{item}}" for item in trigger_reasons]
    if not trigger_lines:
        trigger_lines = ["- 未提供确定性触发原因"]
    evidence_windows = [
        f"- {{item}}" for item in candidate["evidence_window_ids"]
    ]
    lines = [
        f"CASE_ID: {{candidate['candidate_id']}}",
        f"WINDOW_ID: {{clean_text(result.get('window_id', ''), 120)}}",
        f"ADJUDICATION_ROUND: {{ADJUDICATION_ROUND}}",
        f"STATUS: {{clean_text(result.get('status', 'uncertain'), 40)}}",
        f"RISK_TYPE: {{clean_text(result.get('risk_type', 'insufficient_evidence'), 80)}}",
        f"EVIDENCE_STRENGTH: {{clean_text(result.get('evidence_strength', 'low'), 40)}}",
        f"CASE_TYPE: {{candidate['case_type']}}",
        "CASE_REVIEW_STATUS: pending",
        f"OPERATIONAL_HUMAN_REVIEW_REQUIRED: {{str(needs_review).lower()}}",
        "",
        "TRIGGER_REASONS",
        *trigger_lines,
        "",
        "PATTERN",
        candidate["pattern"],
        "",
        "EVIDENCE_WINDOW_IDS",
        *evidence_windows,
        "",
        "CASE_SUMMARY",
        clean_text(result.get("summary", ""), 800),
        "",
        "KEY_EVIDENCE",
        *evidence_lines(result),
        "",
        "RECOMMENDED_ACTION",
        clean_text(result.get("action", ""), 600),
    ]
    return "\\n".join(lines).strip() + CASE_SEPARATOR


def main(result_json):
    result = parse_object(result_json)
    candidate, should_write, needs_review = select_candidate(result)
    request_body_json = "{{}}"
    candidate_id = ""

    if should_write and candidate is not None:
        result["memory_candidate"] = candidate
        candidate_id = candidate["candidate_id"]
        request_body_json = json.dumps(
            {{
                "name": f"待审核病例_{{safe_name(candidate_id)}}",
                "text": build_case_card(result, candidate, needs_review),
                "indexing_technique": "high_quality",
                "doc_form": "text_model",
                "doc_language": "Chinese Simplified",
                "process_rule": {{
                    "mode": "custom",
                    "rules": {{
                        "pre_processing_rules": [
                            {{"id": "remove_extra_spaces", "enabled": False}},
                            {{"id": "remove_urls_emails", "enabled": False}},
                        ],
                        "segmentation": {{
                            "separator": CASE_SEPARATOR,
                            "max_tokens": 1800,
                            "chunk_overlap": 0,
                        }},
                    }},
                }},
            }},
            ensure_ascii=False,
        )
    else:
        result["memory_candidate"] = None

    normalized_result_json = json.dumps(
        result, ensure_ascii=False, sort_keys=True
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
'''.strip() + "\n"


def _append_deterministic_memory_rule(node: dict[str, Any]) -> None:
    prompt_template = node["data"].get("prompt_template", [])
    if not prompt_template:
        return
    prompt_template[0]["text"] = str(prompt_template[0].get("text", "")).rstrip() + (
        "\n\n病例记忆规则：memory_candidate字段固定输出null。待审核病例是否准入由终审后的"
        "确定性规则判定，传感器异常不得作为牡蛎病例写入。"
    )


def build_workflow() -> dict[str, Any]:
    workflow = copy.deepcopy(v16.build_workflow())
    workflow["app"]["name"] = "DI-MAS-B6-v1.6.1-memory-policy-hardening"
    workflow["app"]["description"] = (
        "B6 v1.6.1病例记忆加固版：保留v1.6全部时间上下文与双领域二审拓扑，"
        "以确定性病例准入替代大模型自愿候选，排除纯传感器异常，并将待审核病例"
        "压缩为单病例单分段的中文病例卡。"
    )
    nodes = workflow["workflow"]["graph"]["nodes"]
    by_title = {node["data"].get("title", ""): node for node in nodes}

    by_title["首轮待审核病例构建器"]["data"]["code"] = _memory_builder_code(
        "first_pass"
    )
    by_title["二审待审核病例构建器"]["data"]["code"] = _memory_builder_code(
        "second_pass"
    )
    _append_deterministic_memory_rule(by_title["首轮跨域仲裁智能体"])
    _append_deterministic_memory_rule(by_title["最终仲裁智能体"])
    return workflow


def write_workflow(destination: Path = DEFAULT_DESTINATION) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        yaml.safe_dump(
            build_workflow(), allow_unicode=True, sort_keys=False, width=1000
        ),
        encoding="utf-8",
    )
    return destination


if __name__ == "__main__":
    print(write_workflow())
