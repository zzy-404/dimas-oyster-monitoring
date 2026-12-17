from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

try:
    from tools import build_b6_v1 as base
except ModuleNotFoundError:
    import build_b6_v1 as base


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESTINATION = (
    ROOT
    / "基线模型和消融模型"
    / "最终版"
    / "DI-MAS-B6-v1.1-dual-review-candidate.yml"
)

IDS = {
    "start": "2100000000001",
    "gate": "2100000000002",
    "full_branch": "2100000000003",
    "quick_end": "2100000000004",
    "water_rag": "2100000000011",
    "physio_rag": "2100000000012",
    "sensor_rag": "2100000000013",
    "adjudication_rag": "2100000000014",
    "memory_rag": "2100000000015",
    "water_agent": "2100000000021",
    "physio_agent": "2100000000022",
    "sensor_agent": "2100000000023",
    "domain_normalizer": "2100000000031",
    "first_adjudicator": "2100000000041",
    "first_parser": "2100000000042",
    "second_branch": "2100000000043",
    "first_finalizer": "2100000000051",
    "first_end": "2100000000052",
    "water_reviewer": "2100000000061",
    "physio_reviewer": "2100000000062",
    "review_normalizer": "2100000000063",
    "final_adjudicator": "2100000000071",
    "second_finalizer": "2100000000072",
    "second_end": "2100000000073",
}


FIRST_ADJUDICATOR_PROMPT = """你是DI-MAS的首轮跨域仲裁智能体。你需要综合三个已经规范化的领域输出、确定性入口理由、仲裁规则知识和冻结的已审核病例，判断本窗口能否首轮定案，或是否需要水质与生理双领域二审。

证据优先级：确定性质量与时间规则 > 当前传感器观测 > 个体心率相对历史基线 > 专家知识与已审核病例 > 事件背景。已审核病例只能辅助比较，不能替代当前证据。传感器智能体要求阻断生态解释时，应输出sensor_check或要求二审。不得诊断疾病，不得推断未测量因素，不得把事件标签当作传感器证据，状态等级最高只能到warning。

只输出一个JSON对象，不得输出Markdown、代码围栏或额外文字：
{
  "agent": "first_cross_domain_adjudicator",
  "adjudication_status": "final|second_pass_required|sensor_check_required|uncertain",
  "status": "normal|watch|warning|sensor_check|uncertain",
  "risk_type": "none|water_quality_shift|physiological_deviation|combined_anomaly|sensor_anomaly|insufficient_evidence",
  "evidence_strength": "low|moderate|high",
  "evidence": [
    {"source": "deterministic|water_quality_agent|physiological_agent|sensor_agent|adjudicator", "variable": "", "observation": "", "supports": "", "reliability": "low|moderate|high"}
  ],
  "conflicts_detected": [
    {"conflict_type": "sensor_plausibility|water_physio|event_water|knowledge_conflict|memory_conflict", "description": "", "severity": "low|moderate|high"}
  ],
  "summary": "",
  "action": "",
  "needs_human_review": false,
  "unsupported_claims": [],
  "domain_violations": [],
  "memory_candidate": null
}

仅当证据完整且无冲突时输出final。需要重新检查两个领域时输出second_pass_required。非正常且值得人工审核的模式可生成结构化memory_candidate，否则为null。
"""


WATER_REVIEW_PROMPT = """你是DI-MAS的水质二审智能体。首轮仲裁出现冲突或不确定性后，你需要独立复核水温、盐度、pH、DO及相关质量证据。

允许使用：水质窗口上下文、水质初审结果、传感器可信性摘要、首轮仲裁为水质二审生成的受限简报、水质知识库。电导率和TDS只能用于盐度一致性检查。

不得读取牡蛎个体心率、群体心率异常比例或生理智能体原始输出。不得诊断疾病，不得判断牡蛎已经受损，不得把事件标签当作传感器证据。事件背景只能解释已经存在的水质观测。状态等级最高只能到warning。

只输出一个JSON对象，不得输出Markdown、代码围栏或额外文字：
{
  "agent": "water_second_pass",
  "review_status": "resolved|unresolved|sensor_check_required",
  "revised_pattern": "none|temperature_shift|salinity_shift|ph_shift|do_shift|compound|sensor_artifact_possible|unknown",
  "evidence_strength": "low|moderate|high",
  "supporting_evidence": [],
  "evidence_gaps": [],
  "summary": "",
  "unsupported_claims": [],
  "domain_violations": []
}
"""


PHYSIO_REVIEW_PROMPT = """你是DI-MAS的生理二审智能体。首轮仲裁出现冲突或不确定性后，你需要独立复核O01至O08的个体心率基线、稳健偏移、群体异常比例和信号质量。

允许使用：生理窗口上下文、生理初审结果、心率通道可信性摘要、首轮仲裁为生理二审生成的受限简报、生理知识库。

不得读取水温、盐度、pH或DO的数值和趋势，不得读取事件类型，不得依据心率推断低氧、酸化、降雨、污染、疾病或死亡。缺失和低质量心率只能视为证据不足或传感器问题。

只输出一个JSON对象，不得输出Markdown、代码围栏或额外文字：
{
  "agent": "physiological_second_pass",
  "review_status": "resolved|unresolved|sensor_check_required",
  "revised_pattern": "stable|group_elevated|group_depressed|mixed|sensor_artifact_possible|insufficient_valid_individuals|unknown",
  "evidence_strength": "low|moderate|high",
  "supporting_evidence": [],
  "evidence_gaps": [],
  "summary": "",
  "unsupported_claims": [],
  "domain_violations": []
}
"""


FINAL_ADJUDICATOR_PROMPT = """你是DI-MAS的最终仲裁智能体。只有首轮仲裁触发双领域二审时才会调用你。你必须综合首轮仲裁、传感器可信性、水质二审和生理二审、仲裁规则知识与冻结病例，形成保守终审结果。

水质二审和生理二审拥有独立边界。若任一二审解析失败、领域越界或仍未解决，输出uncertain并要求人工复核；若传感器问题仍可能阻断解释，输出sensor_check。不得诊断疾病，不得推断未测量因素，不得把事件标签当作传感器证据，不得使用大模型自报数值决定状态。状态等级最高只能到warning。

只输出一个JSON对象，不得输出Markdown、代码围栏或额外文字：
{
  "agent": "final_cross_domain_adjudicator",
  "status": "normal|watch|warning|sensor_check|uncertain",
  "risk_type": "none|water_quality_shift|physiological_deviation|combined_anomaly|sensor_anomaly|insufficient_evidence",
  "evidence_strength": "low|moderate|high",
  "evidence": [
    {"source": "deterministic|water_quality_agent|physiological_agent|sensor_agent|adjudicator", "variable": "", "observation": "", "supports": "", "reliability": "low|moderate|high"}
  ],
  "conflicts_resolved": [],
  "conflicts_remaining": [],
  "summary": "",
  "action": "",
  "needs_human_review": false,
  "unsupported_claims": [],
  "domain_violations": [],
  "memory_candidate": null
}
"""


FIRST_PARSER_CODE = r'''
import json


ALLOWED_STATUS = {"normal", "watch", "warning", "sensor_check", "uncertain"}
ALLOWED_RISK = {"none", "water_quality_shift", "physiological_deviation", "combined_anomaly", "sensor_anomaly", "insufficient_evidence"}
ALLOWED_STRENGTH = {"low", "moderate", "high"}
ALLOWED_ADJUDICATION = {"final", "second_pass_required", "sensor_check_required", "uncertain"}


def parse_object(value):
    if isinstance(value, dict):
        return value, True
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return (parsed, True) if isinstance(parsed, dict) else ({}, False)
        except Exception:
            return {}, False
    return {}, False


def as_list(value):
    return value if isinstance(value, list) else []


def main(first_text, agent_bundle_json, normalization_issue_count, unsupported_claim_count, domain_violation_count):
    obj, parse_ok = parse_object(first_text)
    bundle, _ = parse_object(agent_bundle_json)
    reasons = []
    if not parse_ok:
        reasons.append("first_adjudication_json_parse_failed")

    adjudication_status = str(obj.get("adjudication_status", "uncertain"))
    status = str(obj.get("status", "uncertain"))
    risk_type = str(obj.get("risk_type", "insufficient_evidence"))
    strength = str(obj.get("evidence_strength", "low"))
    if adjudication_status not in ALLOWED_ADJUDICATION:
        adjudication_status = "uncertain"
        reasons.append("first_adjudication_status_invalid")
    if status not in ALLOWED_STATUS:
        status = "uncertain"
        reasons.append("first_status_invalid")
    if risk_type not in ALLOWED_RISK:
        risk_type = "insufficient_evidence"
        reasons.append("first_risk_type_invalid")
    if strength not in ALLOWED_STRENGTH:
        strength = "low"
        reasons.append("first_evidence_strength_invalid")

    unsupported = as_list(obj.get("unsupported_claims"))
    violations = as_list(obj.get("domain_violations"))
    if int(normalization_issue_count or 0) > 0:
        reasons.append("domain_output_normalization_issue")
    if int(unsupported_claim_count or 0) > 0 or unsupported:
        reasons.append("unsupported_claim_present")
    if int(domain_violation_count or 0) > 0 or violations:
        reasons.append("domain_violation_present")
    if adjudication_status in {"second_pass_required", "uncertain"}:
        reasons.append(f"adjudication_status:{adjudication_status}")

    sensor = bundle.get("sensor", {}) if isinstance(bundle, dict) else {}
    sensor_blocks = bool(sensor.get("block_ecological_interpretation", False))
    if sensor_blocks and status not in {"sensor_check", "uncertain"}:
        reasons.append("sensor_block_conflicts_with_first_adjudication")
    evidence = as_list(obj.get("evidence"))
    if status == "warning" and not evidence:
        reasons.append("warning_without_structured_evidence")
    if bool(obj.get("needs_human_review", False)):
        reasons.append("first_adjudicator_requests_review")

    normalized = {
        "agent": "first_cross_domain_adjudicator",
        "adjudication_status": adjudication_status,
        "status": status,
        "risk_type": risk_type,
        "evidence_strength": strength,
        "evidence": evidence,
        "conflicts_detected": as_list(obj.get("conflicts_detected")),
        "summary": str(obj.get("summary", "首轮证据不足。")),
        "action": str(obj.get("action", "继续复核当前窗口。")),
        "needs_human_review": bool(obj.get("needs_human_review", False)),
        "unsupported_claims": unsupported,
        "domain_violations": violations,
        "memory_candidate": obj.get("memory_candidate"),
    }
    conflict_types = []
    for item in normalized["conflicts_detected"]:
        if isinstance(item, dict):
            conflict_types.append(str(item.get("conflict_type", "unknown")))

    common = {
        "first_status": status,
        "first_risk_type": risk_type,
        "first_adjudication_status": adjudication_status,
        "conflict_types": conflict_types,
        "second_pass_reasons": reasons,
        "sensor_summary": {
            "status": sensor.get("status", "uncertain"),
            "pattern": sensor.get("pattern", "unknown"),
            "block_ecological_interpretation": sensor_blocks,
            "summary": sensor.get("summary", ""),
        },
    }
    water_brief = dict(common)
    water_brief["water_first_pass"] = bundle.get("water_quality", {})
    physio_brief = dict(common)
    physio_brief["physiological_first_pass"] = bundle.get("physiological", {})

    return {
        "should_second_pass": len(reasons) > 0,
        "second_pass_reasons_json": json.dumps(reasons, ensure_ascii=False),
        "normalized_first_adjudication_json": json.dumps(normalized, ensure_ascii=False),
        "water_review_brief_json": json.dumps(water_brief, ensure_ascii=False),
        "physiological_review_brief_json": json.dumps(physio_brief, ensure_ascii=False),
    }
'''


REVIEW_NORMALIZER_CODE = r'''
import json


def parse_object(value):
    if isinstance(value, dict):
        return value, True
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return (parsed, True) if isinstance(parsed, dict) else ({}, False)
        except Exception:
            return {}, False
    return {}, False


def as_list(value):
    return value if isinstance(value, list) else []


def scan(obj, tokens):
    text = json.dumps(obj, ensure_ascii=False).lower()
    return [token for token in tokens if token.lower() in text]


def normalize_review(value, domain):
    obj, ok = parse_object(value)
    issues = []
    if not ok:
        issues.append(f"{domain}_second_pass_json_parse_failed")
    review_status = str(obj.get("review_status", "unresolved"))
    if review_status not in {"resolved", "unresolved", "sensor_check_required"}:
        review_status = "unresolved"
        issues.append(f"{domain}_review_status_invalid")
    strength = str(obj.get("evidence_strength", "low"))
    if strength not in {"low", "moderate", "high"}:
        strength = "low"
        issues.append(f"{domain}_evidence_strength_invalid")

    if domain == "water":
        forbidden = scan(obj, ["heart_rate", "bpm", "robust_z", "o01", "o02", "o03", "o04", "o05", "o06", "o07", "o08"])
        agent = "water_second_pass"
    else:
        forbidden = scan(obj, ["temperature_c", "salinity_ppt", "dissolved_oxygen", "water_quality", "event_type", "freshwater_addition"])
        agent = "physiological_second_pass"
    violations = as_list(obj.get("domain_violations")) + [f"{domain}_second_pass_forbidden_token:{item}" for item in forbidden]
    unsupported = as_list(obj.get("unsupported_claims"))
    if violations:
        issues.append(f"{domain}_second_pass_domain_violation")
    if unsupported:
        issues.append(f"{domain}_second_pass_unsupported_claim")
    normalized = {
        "agent": agent,
        "review_status": review_status,
        "revised_pattern": str(obj.get("revised_pattern", "unknown")),
        "evidence_strength": strength,
        "supporting_evidence": as_list(obj.get("supporting_evidence")),
        "evidence_gaps": as_list(obj.get("evidence_gaps")),
        "summary": str(obj.get("summary", "二审证据不足。")),
        "unsupported_claims": unsupported,
        "domain_violations": violations,
    }
    return normalized, issues


def main(water_review_text, physiological_review_text, first_adjudication_json, domain_bundle_json):
    water, water_issues = normalize_review(water_review_text, "water")
    physiological, physio_issues = normalize_review(physiological_review_text, "physiological")
    first, _ = parse_object(first_adjudication_json)
    domains, _ = parse_object(domain_bundle_json)
    issues = water_issues + physio_issues
    if water["review_status"] == "unresolved":
        issues.append("water_second_pass_unresolved")
    if physiological["review_status"] == "unresolved":
        issues.append("physiological_second_pass_unresolved")
    bundle = {
        "first_domains": domains,
        "first_adjudication": first,
        "water_second_pass": water,
        "physiological_second_pass": physiological,
        "review_normalization": {
            "issues": list(dict.fromkeys(issues)),
            "issue_count": len(list(dict.fromkeys(issues))),
        },
    }
    return {
        "review_bundle_json": json.dumps(bundle, ensure_ascii=False),
        "water_review_json": json.dumps(water, ensure_ascii=False),
        "physiological_review_json": json.dumps(physiological, ensure_ascii=False),
        "review_issue_count": bundle["review_normalization"]["issue_count"],
    }
'''


def _build_second_finalizer_code() -> str:
    code = base._build_finalizer_code("SECOND_PASS_FINAL", 7)
    code = code.replace(
        "    agent_bundle, _ = parse_object(agent_bundle_json)\n",
        "    agent_bundle, _ = parse_object(agent_bundle_json)\n"
        "    review_info = agent_bundle.get('review_normalization', {}) if isinstance(agent_bundle, dict) else {}\n"
        "    review_issue_count = int(review_info.get('issue_count', 0) or 0)\n"
        "    water_review_status = str(agent_bundle.get('water_second_pass', {}).get('review_status', 'unresolved')) if isinstance(agent_bundle, dict) else 'unresolved'\n"
        "    physio_review_status = str(agent_bundle.get('physiological_second_pass', {}).get('review_status', 'unresolved')) if isinstance(agent_bundle, dict) else 'unresolved'\n"
        "    sensor_check_required = 'sensor_check_required' in {water_review_status, physio_review_status}\n",
    )
    code = code.replace(
        "    needs_review = bool(final_source.get(\"needs_human_review\", False)) or not parse_ok\n",
        "    needs_review = bool(final_source.get(\"needs_human_review\", False)) or not parse_ok\n"
        "    if review_issue_count > 0:\n"
        "        status = 'uncertain'\n"
        "        risk_type = 'insufficient_evidence'\n"
        "        strength = 'low'\n"
        "        needs_review = True\n"
        "    elif sensor_check_required:\n"
        "        status = 'sensor_check'\n"
        "        risk_type = 'sensor_anomaly'\n"
        "        strength = 'moderate'\n"
        "        needs_review = True\n"
        "        action = '优先检查对应探头或心率通道，再解释养殖风险。'\n",
    )
    return code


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


def _variable(source: str, output: str, name: str, value_type: str = "string") -> dict[str, Any]:
    return base._variable(source, output, name, value_type)


def _retrieval_node(
    node_id: str,
    title: str,
    dataset_id: str,
    query_output: str,
    x: float,
    y: float,
    top_k: int = 5,
) -> dict[str, Any]:
    node = base._retrieval_node(node_id, title, dataset_id, query_output, x, y, top_k)
    node["data"]["query_variable_selector"] = [IDS["gate"], query_output]
    return node


def _finalizer_variables(bundle_node: str, bundle_output: str, final_node: str, final_output: str) -> list[dict[str, Any]]:
    return [
        _variable(IDS["gate"], "window_id", "window_id"),
        _variable(IDS["gate"], "analysis_route", "entry_route"),
        _variable(IDS["gate"], "data_source", "data_source"),
        _variable(IDS["gate"], "force_full_analysis", "force_full_analysis", "boolean"),
        _variable(IDS["gate"], "event_context_used", "event_context_used", "boolean"),
        _variable(IDS["gate"], "eligible_for_detection_metric", "eligible_for_detection_metric", "boolean"),
        _variable(IDS["gate"], "trigger_reasons_json", "trigger_reasons_json"),
        _variable(bundle_node, bundle_output, "agent_bundle_json"),
        _variable(final_node, final_output, "final_source_json"),
    ]


NODE_TYPES = {
    IDS["start"]: "start",
    IDS["gate"]: "code",
    IDS["full_branch"]: "if-else",
    IDS["quick_end"]: "end",
    IDS["water_rag"]: "knowledge-retrieval",
    IDS["physio_rag"]: "knowledge-retrieval",
    IDS["sensor_rag"]: "knowledge-retrieval",
    IDS["adjudication_rag"]: "knowledge-retrieval",
    IDS["memory_rag"]: "knowledge-retrieval",
    IDS["water_agent"]: "llm",
    IDS["physio_agent"]: "llm",
    IDS["sensor_agent"]: "llm",
    IDS["domain_normalizer"]: "code",
    IDS["first_adjudicator"]: "llm",
    IDS["first_parser"]: "code",
    IDS["second_branch"]: "if-else",
    IDS["first_finalizer"]: "code",
    IDS["first_end"]: "end",
    IDS["water_reviewer"]: "llm",
    IDS["physio_reviewer"]: "llm",
    IDS["review_normalizer"]: "code",
    IDS["final_adjudicator"]: "llm",
    IDS["second_finalizer"]: "code",
    IDS["second_end"]: "end",
}


def _build_nodes() -> list[dict[str, Any]]:
    gate_outputs = {
        "window_id": "string",
        "analysis_route": "string",
        "status": "string",
        "full_analysis_required": "boolean",
        "summary": "string",
        "action": "string",
        "trigger_reasons_json": "string",
        "event_context_used": "boolean",
        "eligible_for_detection_metric": "boolean",
        "water_context": "string",
        "physiological_context": "string",
        "sensor_context": "string",
        "adjudication_context": "string",
        "water_rag_query": "string",
        "physiological_rag_query": "string",
        "sensor_rag_query": "string",
        "adjudication_rag_query": "string",
        "data_source": "string",
        "force_full_analysis": "boolean",
        "result_json": "string",
    }

    start = base._start_node()
    start["id"] = IDS["start"]
    start["position"] = {"x": 0, "y": 340}
    start["positionAbsolute"] = {"x": 0, "y": 340}

    nodes = [
        start,
        base._code_node(
            IDS["gate"],
            "DI-MAS入口门控",
            base._build_gate_code(),
            [_variable(IDS["start"], "window_payload", "window_payload")],
            gate_outputs,
            340,
            340,
        ),
        base._if_node(IDS["full_branch"], "是否进入完整分析", IDS["gate"], "full_analysis_required", 680, 340),
        base._end_node(IDS["quick_end"], "快速路径输出", IDS["gate"], 1020, 900),
        _retrieval_node(IDS["water_rag"], "水质知识检索", base.DATASET_IDS["water"], "water_rag_query", 1020, 0),
        _retrieval_node(IDS["physio_rag"], "生理知识检索", base.DATASET_IDS["physiological"], "physiological_rag_query", 1020, 180),
        _retrieval_node(IDS["sensor_rag"], "传感器知识检索", base.DATASET_IDS["sensor"], "sensor_rag_query", 1020, 360),
        _retrieval_node(IDS["adjudication_rag"], "仲裁规则检索", base.DATASET_IDS["adjudication"], "adjudication_rag_query", 1020, 540, 6),
        _retrieval_node(IDS["memory_rag"], "已审核病例检索", base.DATASET_IDS["verified_memory"], "adjudication_rag_query", 1020, 700, 3),
        base._llm_node(
            IDS["water_agent"],
            "水质背景智能体",
            base.WATER_AGENT_PROMPT,
            f"[水质窗口上下文]\n{{{{#{IDS['gate']}.water_context#}}}}\n\n[水质专家知识]\n{{{{#{IDS['water_rag']}.result#}}}}\n\n只依据以上内容完成水质初审。",
            1380,
            0,
        ),
        base._llm_node(
            IDS["physio_agent"],
            "生理证据智能体",
            base.PHYSIO_AGENT_PROMPT,
            f"[生理窗口上下文]\n{{{{#{IDS['gate']}.physiological_context#}}}}\n\n[生理专家知识]\n{{{{#{IDS['physio_rag']}.result#}}}}\n\n只依据以上内容完成生理初审。",
            1380,
            250,
        ),
        base._llm_node(
            IDS["sensor_agent"],
            "传感器可信性智能体",
            base.SENSOR_AGENT_PROMPT,
            f"[传感器质量上下文]\n{{{{#{IDS['gate']}.sensor_context#}}}}\n\n[传感器专家知识]\n{{{{#{IDS['sensor_rag']}.result#}}}}\n\n只依据以上内容完成可信性初审。",
            1380,
            500,
        ),
        base._code_node(
            IDS["domain_normalizer"],
            "领域输出规范化",
            base.DOMAIN_NORMALIZER_CODE,
            [
                _variable(IDS["water_agent"], "text", "water_text"),
                _variable(IDS["physio_agent"], "text", "physiological_text"),
                _variable(IDS["sensor_agent"], "text", "sensor_text"),
            ],
            {
                "agent_bundle_json": "string",
                "water_agent_json": "string",
                "physiological_agent_json": "string",
                "sensor_agent_json": "string",
                "normalization_issue_count": "number",
                "unsupported_claim_count": "number",
                "domain_violation_count": "number",
            },
            1740,
            250,
        ),
        base._llm_node(
            IDS["first_adjudicator"],
            "首轮跨域仲裁智能体",
            FIRST_ADJUDICATOR_PROMPT,
            f"[确定性入口与事件可见性]\n{{{{#{IDS['gate']}.adjudication_context#}}}}\n\n[规范化领域输出]\n{{{{#{IDS['domain_normalizer']}.agent_bundle_json#}}}}\n\n[仲裁规则知识]\n{{{{#{IDS['adjudication_rag']}.result#}}}}\n\n[冻结的已审核病例]\n{{{{#{IDS['memory_rag']}.result#}}}}\n\n完成首轮跨域仲裁。",
            2100,
            250,
            2300,
        ),
        base._code_node(
            IDS["first_parser"],
            "首轮仲裁解析与二审判定",
            FIRST_PARSER_CODE,
            [
                _variable(IDS["first_adjudicator"], "text", "first_text"),
                _variable(IDS["domain_normalizer"], "agent_bundle_json", "agent_bundle_json"),
                _variable(IDS["domain_normalizer"], "normalization_issue_count", "normalization_issue_count", "number"),
                _variable(IDS["domain_normalizer"], "unsupported_claim_count", "unsupported_claim_count", "number"),
                _variable(IDS["domain_normalizer"], "domain_violation_count", "domain_violation_count", "number"),
            ],
            {
                "should_second_pass": "boolean",
                "second_pass_reasons_json": "string",
                "normalized_first_adjudication_json": "string",
                "water_review_brief_json": "string",
                "physiological_review_brief_json": "string",
            },
            2460,
            250,
        ),
        base._if_node(IDS["second_branch"], "是否进入双领域二审", IDS["first_parser"], "should_second_pass", 2800, 250),
        base._code_node(
            IDS["first_finalizer"],
            "首轮终审输出",
            base._build_finalizer_code("FIRST_PASS_FINAL", 4),
            _finalizer_variables(
                IDS["domain_normalizer"],
                "agent_bundle_json",
                IDS["first_parser"],
                "normalized_first_adjudication_json",
            ),
            {name: "string" for name in base.VISIBLE_OUTPUTS},
            3140,
            40,
        ),
        base._end_node(IDS["first_end"], "首轮结果输出", IDS["first_finalizer"], 3820, 20),
        base._llm_node(
            IDS["water_reviewer"],
            "水质二审智能体",
            WATER_REVIEW_PROMPT,
            f"[水质窗口上下文]\n{{{{#{IDS['gate']}.water_context#}}}}\n\n[水质二审受限简报]\n{{{{#{IDS['first_parser']}.water_review_brief_json#}}}}\n\n[水质专家知识]\n{{{{#{IDS['water_rag']}.result#}}}}\n\n独立完成水质二审。",
            3140,
            410,
            1900,
        ),
        base._llm_node(
            IDS["physio_reviewer"],
            "生理二审智能体",
            PHYSIO_REVIEW_PROMPT,
            f"[生理窗口上下文]\n{{{{#{IDS['gate']}.physiological_context#}}}}\n\n[生理二审受限简报]\n{{{{#{IDS['first_parser']}.physiological_review_brief_json#}}}}\n\n[生理专家知识]\n{{{{#{IDS['physio_rag']}.result#}}}}\n\n独立完成生理二审。",
            3140,
            680,
            1900,
        ),
        base._code_node(
            IDS["review_normalizer"],
            "二审输出规范化",
            REVIEW_NORMALIZER_CODE,
            [
                _variable(IDS["water_reviewer"], "text", "water_review_text"),
                _variable(IDS["physio_reviewer"], "text", "physiological_review_text"),
                _variable(IDS["first_parser"], "normalized_first_adjudication_json", "first_adjudication_json"),
                _variable(IDS["domain_normalizer"], "agent_bundle_json", "domain_bundle_json"),
            ],
            {
                "review_bundle_json": "string",
                "water_review_json": "string",
                "physiological_review_json": "string",
                "review_issue_count": "number",
            },
            3500,
            550,
        ),
        base._llm_node(
            IDS["final_adjudicator"],
            "最终仲裁智能体",
            FINAL_ADJUDICATOR_PROMPT,
            f"[确定性入口与事件可见性]\n{{{{#{IDS['gate']}.adjudication_context#}}}}\n\n[首轮与双领域二审证据包]\n{{{{#{IDS['review_normalizer']}.review_bundle_json#}}}}\n\n[仲裁规则知识]\n{{{{#{IDS['adjudication_rag']}.result#}}}}\n\n[冻结的已审核病例]\n{{{{#{IDS['memory_rag']}.result#}}}}\n\n完成最终跨域仲裁。",
            3860,
            550,
            2300,
        ),
        base._code_node(
            IDS["second_finalizer"],
            "二审终审输出",
            _build_second_finalizer_code(),
            _finalizer_variables(
                IDS["review_normalizer"],
                "review_bundle_json",
                IDS["final_adjudicator"],
                "text",
            ),
            {name: "string" for name in base.VISIBLE_OUTPUTS},
            4220,
            550,
        ),
        base._end_node(IDS["second_end"], "二审结果输出", IDS["second_finalizer"], 4560, 500),
    ]
    return nodes


def _build_edges() -> list[dict[str, Any]]:
    edges = [
        _edge(IDS["start"], IDS["gate"]),
        _edge(IDS["gate"], IDS["full_branch"]),
        _edge(IDS["full_branch"], IDS["quick_end"], "false"),
    ]
    for retrieval in ("water_rag", "physio_rag", "sensor_rag", "adjudication_rag", "memory_rag"):
        edges.append(_edge(IDS["full_branch"], IDS[retrieval], "true"))
    edges.extend(
        [
            _edge(IDS["water_rag"], IDS["water_agent"]),
            _edge(IDS["physio_rag"], IDS["physio_agent"]),
            _edge(IDS["sensor_rag"], IDS["sensor_agent"]),
            _edge(IDS["water_agent"], IDS["domain_normalizer"]),
            _edge(IDS["physio_agent"], IDS["domain_normalizer"]),
            _edge(IDS["sensor_agent"], IDS["domain_normalizer"]),
            _edge(IDS["domain_normalizer"], IDS["first_adjudicator"]),
            _edge(IDS["adjudication_rag"], IDS["first_adjudicator"]),
            _edge(IDS["memory_rag"], IDS["first_adjudicator"]),
            _edge(IDS["first_adjudicator"], IDS["first_parser"]),
            _edge(IDS["first_parser"], IDS["second_branch"]),
            _edge(IDS["second_branch"], IDS["first_finalizer"], "false"),
            _edge(IDS["first_finalizer"], IDS["first_end"]),
            _edge(IDS["second_branch"], IDS["water_reviewer"], "true"),
            _edge(IDS["second_branch"], IDS["physio_reviewer"], "true"),
            _edge(IDS["water_reviewer"], IDS["review_normalizer"]),
            _edge(IDS["physio_reviewer"], IDS["review_normalizer"]),
            _edge(IDS["review_normalizer"], IDS["final_adjudicator"]),
            _edge(IDS["adjudication_rag"], IDS["final_adjudicator"]),
            _edge(IDS["memory_rag"], IDS["final_adjudicator"]),
            _edge(IDS["final_adjudicator"], IDS["second_finalizer"]),
            _edge(IDS["second_finalizer"], IDS["second_end"]),
        ]
    )
    return edges


def build_workflow() -> dict[str, Any]:
    workflow = base.build_workflow()
    workflow["app"]["name"] = "DI-MAS-B6-v1.1-dual-review"
    workflow["app"]["description"] = "单缸牡蛎连续监测工作流，保留水质与生理双领域二审及独立最终仲裁。"
    workflow["workflow"]["graph"] = {
        "edges": _build_edges(),
        "nodes": _build_nodes(),
        "viewport": {"x": -40, "y": 60, "zoom": 0.55},
    }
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
