from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parents[1]
CONTRACT_SOURCE = ROOT / "tools" / "dimas_contract_v1.py"
DEFAULT_DESTINATION = (
    ROOT
    / "基线模型和消融模型"
    / "改进模型"
    / "v1.0"
    / "DI-MAS-B6-v1.0-final.yml"
)

TONGYI_DEPENDENCY = (
    "langgenius/tongyi:0.1.18@"
    "a214145a5793380db3c576f5460b50a9086cdf5a84089e1897f8c8196b20d816"
)

DATASET_IDS = {
    "water": "He4OQXL7xRjFItyW+JCIG0wK991Absc9zbYFNEMyFMePOYFlu8JEsJ/JGlMxpWQH",
    "physiological": "RhduYZD0X8Tj9jjcoV4/m0u0dabq4C8kHOWVA35rJ/Zp4ijNLqzBM4uHM46h+9hk",
    "sensor": "RxXHlWWZ+LGULY7ONG/P/Xp6Ey5f1sFjgbdA5HhgO7gaBi3Li//YkG9cjVQVgSvn",
    "adjudication": "TnW7C/6pk1xEtKpJbKnPD5lViDW7pB4OJnU68PBMu54/6ca1P/HV+0F3447sCHPv",
    "verified_memory": "yYpQ7EVIQMzBymjhNRmo4J7/f8brBSKCWTvJVZ5Y/aZHuuY9azK6rh2AIiwnN038",
}

IDS = {
    "start": "2000000000001",
    "gate": "2000000000002",
    "full_branch": "2000000000003",
    "quick_end": "2000000000004",
    "water_rag": "2000000000011",
    "physio_rag": "2000000000012",
    "sensor_rag": "2000000000013",
    "adjudication_rag": "2000000000014",
    "memory_rag": "2000000000015",
    "water_agent": "2000000000021",
    "physio_agent": "2000000000022",
    "sensor_agent": "2000000000023",
    "domain_normalizer": "2000000000031",
    "adjudicator": "2000000000041",
    "adjudication_parser": "2000000000042",
    "conflict_branch": "2000000000043",
    "finalizer": "2000000000051",
    "final_end": "2000000000052",
    "conflict_reviewer": "2000000000061",
    "conflict_finalizer": "2000000000062",
    "conflict_end": "2000000000063",
}

VISIBLE_OUTPUTS = (
    "window_id",
    "analysis_route",
    "status",
    "summary",
    "action",
    "result_json",
)


WATER_AGENT_PROMPT = """你是DI-MAS的水质背景智能体，只解释当前十分钟窗口中的水质证据。

允许使用：水温、盐度、pH、DO、这些变量的统计量和历史基线偏移；电导率与TDS仅可作为盐度一致性的辅助信息；仅当输入上下文明确提供时，才可把已登记事件作为解释背景。

禁止使用：牡蛎心率、个体生理状态、疾病或病原信息、其他智能体结论、最终系统状态。不得诊断疾病，不得宣称某个水质变化已经导致牡蛎应激、死亡或特定病害。DO下降只能表述为观测到的水质变化，不能仅凭单个窗口断言已经造成生理损伤。不得把事件标签当作传感器证据；事件说明只能帮助解释已经存在的传感器变化。

只输出一个JSON对象，不得输出Markdown、代码围栏或额外文字。输出结构：
{
  "agent": "water_quality",
  "status": "normal|watch|warning|uncertain",
  "pattern": "none|temperature_shift|salinity_shift|ph_shift|do_shift|compound|unknown",
  "observations": [
    {"variable": "", "observation": "", "evidence_source": "window|rag|event_context"}
  ],
  "event_context_consistency": "not_used|consistent|inconsistent|insufficient",
  "evidence_strength": "low|moderate|high",
  "summary": "",
  "unsupported_claims": [],
  "domain_violations": []
}
"""

PHYSIO_AGENT_PROMPT = """你是DI-MAS的生理证据智能体，只解释O01至O08的个体心率及群体统计。

允许使用：每只牡蛎的心率、个体历史基线、稳健Z分数、变化方向、信号质量、有效个体数、异常个体数和异常比例。

禁止使用：水温、盐度、pH、DO、电导率、TDS、事件类型、设备运行记录、疾病或病原信息、其他智能体结论。不得诊断疾病，不得依据心率单独推断低氧、酸化、降雨、污染或死亡。低质量或缺失心率必须视为证据不足，不能视为心率降低或生理异常。

只输出一个JSON对象，不得输出Markdown、代码围栏或额外文字。输出结构：
{
  "agent": "physiological",
  "status": "normal|watch|warning|uncertain",
  "pattern": "stable|group_elevated|group_depressed|mixed|insufficient_valid_individuals|unknown",
  "valid_oyster_count": 0,
  "abnormal_oyster_count": 0,
  "observations": [
    {"oyster_ids": [], "observation": "", "evidence_source": "individual_baseline|group_summary|rag"}
  ],
  "evidence_strength": "low|moderate|high",
  "summary": "",
  "unsupported_claims": [],
  "domain_violations": []
}
"""

SENSOR_AGENT_PROMPT = """你是DI-MAS的传感器可信性智能体，只判断数据是否足以支持后续生态和生理解释。

允许使用：时间完整性、有效记录数、缺失率、重复记录、突跳、卡死、漂移、物理范围、盐度与电导率一致性、各心率通道的信号质量和有效分钟数。

禁止使用：疾病诊断、水质变化的生态因果、生理应激结论、事件标签的因果解释、最终风险状态。不得诊断疾病，不得把设备异常描述为牡蛎异常，也不得把多传感器一致变化轻率判成单一探头故障。

只输出一个JSON对象，不得输出Markdown、代码围栏或额外文字。输出结构：
{
  "agent": "sensor",
  "status": "reliable|suspected_fault|fault|uncertain",
  "pattern": "none|missing|spike|stuck|drift|gross_range|cross_sensor_inconsistency|heart_rate_signal_quality|multiple|unknown",
  "suspect_variables": [],
  "observations": [
    {"variable": "", "observation": "", "evidence_source": "quality_flag|cross_sensor|rag"}
  ],
  "block_ecological_interpretation": false,
  "evidence_strength": "low|moderate|high",
  "summary": "",
  "unsupported_claims": [],
  "domain_violations": []
}
"""

ADJUDICATOR_PROMPT = """你是DI-MAS的领域仲裁智能体。你只能综合已经规范化的三个领域输出、确定性入口理由、仲裁规则知识和已审核病例。已审核病例只能作为相似模式参考，不能替代当前窗口证据。

证据优先级：确定性数据质量与时间完整性 > 当前窗口传感器观测 > 个体心率相对基线 > 专家知识与已审核病例 > 事件背景。若传感器智能体要求阻断解释，应优先输出sensor_check或uncertain。不得诊断疾病，不得凭一个领域推断未测量因素，不得把事件标签当作传感器证据。状态等级最高只能到warning，不得自行增加更高紧急等级。

只输出一个JSON对象，不得输出Markdown、代码围栏或额外文字。输出结构：
{
  "status": "normal|watch|warning|sensor_check|uncertain",
  "risk_type": "none|water_quality_shift|physiological_deviation|combined_anomaly|sensor_anomaly|insufficient_evidence",
  "evidence_strength": "low|moderate|high",
  "summary": "",
  "action": "",
  "needs_human_review": false,
  "evidence": [
    {"source": "deterministic|water_quality_agent|physiological_agent|sensor_agent|adjudicator", "variable": "", "observation": "", "supports": "", "reliability": "low|moderate|high"}
  ],
  "unsupported_claims": [],
  "domain_violations": [],
  "memory_candidate": null
}

仅当窗口具有清晰、可复核且值得人工审核的非正常模式时，memory_candidate可写为：
{"eligible": true, "case_type": "water_quality_shift|physiological_deviation|combined_anomaly|sensor_anomaly|uncertain_case", "pattern": ""}
否则必须为null。
"""

CONFLICT_REVIEW_PROMPT = """你是DI-MAS的冲突复核智能体。只有在一轮仲裁存在解析失败、领域越界、无依据结论、传感器阻断冲突或证据结构不完整时才会调用你。

你必须优先删除无依据内容，而不是补写新的原因。不得诊断疾病，不得把事件标签当作传感器证据，不得使用大模型自报置信度控制结论。证据仍不足时输出uncertain并要求人工复核；传感器证据阻断生态解释时输出sensor_check。状态等级最高只能到warning，不得自行增加更高紧急等级。

只输出一个JSON对象，不得输出Markdown、代码围栏或额外文字。输出结构与领域仲裁智能体完全相同：
{
  "status": "normal|watch|warning|sensor_check|uncertain",
  "risk_type": "none|water_quality_shift|physiological_deviation|combined_anomaly|sensor_anomaly|insufficient_evidence",
  "evidence_strength": "low|moderate|high",
  "summary": "",
  "action": "",
  "needs_human_review": true,
  "evidence": [
    {"source": "deterministic|water_quality_agent|physiological_agent|sensor_agent|conflict_reviewer", "variable": "", "observation": "", "supports": "", "reliability": "low|moderate|high"}
  ],
  "unsupported_claims": [],
  "domain_violations": [],
  "memory_candidate": null
}
"""


DOMAIN_NORMALIZER_CODE = r'''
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


def scan_forbidden(obj, tokens):
    text = json.dumps(obj, ensure_ascii=False).lower()
    return [token for token in tokens if token.lower() in text]


def normalize_water(value):
    obj, ok = parse_object(value)
    allowed_status = {"normal", "watch", "warning", "uncertain"}
    allowed_pattern = {"none", "temperature_shift", "salinity_shift", "ph_shift", "do_shift", "compound", "unknown"}
    issues = []
    if not ok:
        issues.append("water_json_parse_failed")
    forbidden = scan_forbidden(obj, ["heart_rate", "o01", "o02", "o03", "o04", "o05", "o06", "o07", "o08"])
    violations = as_list(obj.get("domain_violations")) + [f"water_forbidden_token:{item}" for item in forbidden]
    status = str(obj.get("status", "uncertain"))
    pattern = str(obj.get("pattern", "unknown"))
    if status not in allowed_status:
        status = "uncertain"
        issues.append("water_status_invalid")
    if pattern not in allowed_pattern:
        pattern = "unknown"
        issues.append("water_pattern_invalid")
    return {
        "agent": "water_quality",
        "status": status,
        "pattern": pattern,
        "observations": as_list(obj.get("observations")),
        "event_context_consistency": str(obj.get("event_context_consistency", "insufficient")),
        "evidence_strength": str(obj.get("evidence_strength", "low")),
        "summary": str(obj.get("summary", "水质智能体输出不足。")),
        "unsupported_claims": as_list(obj.get("unsupported_claims")),
        "domain_violations": violations,
    }, issues


def normalize_physio(value):
    obj, ok = parse_object(value)
    allowed_status = {"normal", "watch", "warning", "uncertain"}
    allowed_pattern = {"stable", "group_elevated", "group_depressed", "mixed", "insufficient_valid_individuals", "unknown"}
    issues = []
    if not ok:
        issues.append("physiological_json_parse_failed")
    forbidden = scan_forbidden(obj, ["temperature_c", "salinity_ppt", "water_quality", "event_type", "freshwater_addition", "partial_water_change"])
    violations = as_list(obj.get("domain_violations")) + [f"physiological_forbidden_token:{item}" for item in forbidden]
    status = str(obj.get("status", "uncertain"))
    pattern = str(obj.get("pattern", "unknown"))
    if status not in allowed_status:
        status = "uncertain"
        issues.append("physiological_status_invalid")
    if pattern not in allowed_pattern:
        pattern = "unknown"
        issues.append("physiological_pattern_invalid")
    return {
        "agent": "physiological",
        "status": status,
        "pattern": pattern,
        "valid_oyster_count": int(obj.get("valid_oyster_count", 0) or 0),
        "abnormal_oyster_count": int(obj.get("abnormal_oyster_count", 0) or 0),
        "observations": as_list(obj.get("observations")),
        "evidence_strength": str(obj.get("evidence_strength", "low")),
        "summary": str(obj.get("summary", "生理智能体输出不足。")),
        "unsupported_claims": as_list(obj.get("unsupported_claims")),
        "domain_violations": violations,
    }, issues


def normalize_sensor(value):
    obj, ok = parse_object(value)
    allowed_status = {"reliable", "suspected_fault", "fault", "uncertain"}
    allowed_pattern = {"none", "missing", "spike", "stuck", "drift", "gross_range", "cross_sensor_inconsistency", "heart_rate_signal_quality", "multiple", "unknown"}
    issues = []
    if not ok:
        issues.append("sensor_json_parse_failed")
    forbidden = scan_forbidden(obj, ["disease", "pathogen", "mortality", "疾病", "病原", "死亡"])
    violations = as_list(obj.get("domain_violations")) + [f"sensor_forbidden_token:{item}" for item in forbidden]
    status = str(obj.get("status", "uncertain"))
    pattern = str(obj.get("pattern", "unknown"))
    if status not in allowed_status:
        status = "uncertain"
        issues.append("sensor_status_invalid")
    if pattern not in allowed_pattern:
        pattern = "unknown"
        issues.append("sensor_pattern_invalid")
    return {
        "agent": "sensor",
        "status": status,
        "pattern": pattern,
        "suspect_variables": as_list(obj.get("suspect_variables")),
        "observations": as_list(obj.get("observations")),
        "block_ecological_interpretation": bool(obj.get("block_ecological_interpretation", status in {"fault", "uncertain"})),
        "evidence_strength": str(obj.get("evidence_strength", "low")),
        "summary": str(obj.get("summary", "传感器智能体输出不足。")),
        "unsupported_claims": as_list(obj.get("unsupported_claims")),
        "domain_violations": violations,
    }, issues


def main(water_text, physiological_text, sensor_text):
    water, water_issues = normalize_water(water_text)
    physiological, physiological_issues = normalize_physio(physiological_text)
    sensor, sensor_issues = normalize_sensor(sensor_text)
    issues = water_issues + physiological_issues + sensor_issues
    unsupported_count = sum(len(item.get("unsupported_claims", [])) for item in (water, physiological, sensor))
    violation_count = sum(len(item.get("domain_violations", [])) for item in (water, physiological, sensor))
    bundle = {
        "water_quality": water,
        "physiological": physiological,
        "sensor": sensor,
        "normalization": {
            "issues": issues,
            "unsupported_claim_count": unsupported_count,
            "domain_violation_count": violation_count,
        },
    }
    return {
        "agent_bundle_json": json.dumps(bundle, ensure_ascii=False),
        "water_agent_json": json.dumps(water, ensure_ascii=False),
        "physiological_agent_json": json.dumps(physiological, ensure_ascii=False),
        "sensor_agent_json": json.dumps(sensor, ensure_ascii=False),
        "normalization_issue_count": len(issues),
        "unsupported_claim_count": unsupported_count,
        "domain_violation_count": violation_count,
    }
'''


ADJUDICATION_PARSER_CODE = r'''
import json


ALLOWED_STATUS = {"normal", "watch", "warning", "sensor_check", "uncertain"}
ALLOWED_RISK = {"none", "water_quality_shift", "physiological_deviation", "combined_anomaly", "sensor_anomaly", "insufficient_evidence"}
ALLOWED_STRENGTH = {"low", "moderate", "high"}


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


def main(adjudication_text, agent_bundle_json, normalization_issue_count, unsupported_claim_count, domain_violation_count):
    obj, parse_ok = parse_object(adjudication_text)
    bundle, _ = parse_object(agent_bundle_json)
    reasons = []
    status = str(obj.get("status", "uncertain"))
    risk_type = str(obj.get("risk_type", "insufficient_evidence"))
    strength = str(obj.get("evidence_strength", "low"))
    if not parse_ok:
        reasons.append("adjudication_json_parse_failed")
    if status not in ALLOWED_STATUS:
        status = "uncertain"
        reasons.append("adjudication_status_invalid")
    if risk_type not in ALLOWED_RISK:
        risk_type = "insufficient_evidence"
        reasons.append("adjudication_risk_type_invalid")
    if strength not in ALLOWED_STRENGTH:
        strength = "low"
        reasons.append("adjudication_evidence_strength_invalid")

    unsupported = as_list(obj.get("unsupported_claims"))
    violations = as_list(obj.get("domain_violations"))
    if int(normalization_issue_count or 0) > 0:
        reasons.append("domain_output_normalization_issue")
    if int(unsupported_claim_count or 0) > 0 or unsupported:
        reasons.append("unsupported_claim_present")
    if int(domain_violation_count or 0) > 0 or violations:
        reasons.append("domain_violation_present")

    sensor = bundle.get("sensor", {}) if isinstance(bundle, dict) else {}
    sensor_blocks = bool(sensor.get("block_ecological_interpretation", False))
    if sensor_blocks and status not in {"sensor_check", "uncertain"}:
        reasons.append("sensor_block_conflicts_with_adjudication")
    evidence = as_list(obj.get("evidence"))
    if status == "warning" and not evidence:
        reasons.append("warning_without_structured_evidence")
    if bool(obj.get("needs_human_review", False)):
        reasons.append("adjudicator_requests_human_review")

    normalized = {
        "status": status,
        "risk_type": risk_type,
        "evidence_strength": strength,
        "summary": str(obj.get("summary", "当前证据不足，无法形成稳定结论。")),
        "action": str(obj.get("action", "人工复核原始数据和设备状态。")),
        "needs_human_review": bool(obj.get("needs_human_review", False)),
        "evidence": evidence,
        "unsupported_claims": unsupported,
        "domain_violations": violations,
        "memory_candidate": obj.get("memory_candidate"),
    }
    return {
        "should_conflict_review": len(reasons) > 0,
        "review_reasons_json": json.dumps(reasons, ensure_ascii=False),
        "normalized_adjudication_json": json.dumps(normalized, ensure_ascii=False),
    }
'''


def _build_gate_code() -> str:
    source = CONTRACT_SOURCE.read_text(encoding="utf-8")
    prefix = source.split("\ndef main(window_payload:", maxsplit=1)[0]
    prefix = prefix.replace("from pathlib import Path\n", "")
    return prefix + r'''


def main(window_payload):
    payload, _ = _parse_payload(window_payload)
    decision = evaluate_window(window_payload)
    quick_result = build_quick_result(payload, decision)
    contexts = decision.get("contexts", {})
    rag_queries = decision.get("rag_queries", {})
    data_source = "live"
    force_full_analysis = False
    if isinstance(payload, dict):
        data_source = payload.get("data_source") if payload.get("data_source") in {"live", "replay"} else "live"
        force_full_analysis = bool(payload.get("force_full_analysis", False))
    return {
        "window_id": decision["window_id"],
        "analysis_route": decision["analysis_route"],
        "status": decision["status"],
        "full_analysis_required": decision["full_analysis_required"],
        "summary": decision["summary"],
        "action": decision["action"],
        "trigger_reasons_json": json.dumps(decision["trigger_reasons"], ensure_ascii=False),
        "event_context_used": decision["event_context_used"],
        "eligible_for_detection_metric": decision["eligible_for_detection_metric"],
        "water_context": contexts.get("water_quality", ""),
        "physiological_context": contexts.get("physiological", ""),
        "sensor_context": contexts.get("sensor", ""),
        "adjudication_context": contexts.get("adjudication", ""),
        "water_rag_query": rag_queries.get("water_quality", ""),
        "physiological_rag_query": rag_queries.get("physiological", ""),
        "sensor_rag_query": rag_queries.get("sensor", ""),
        "adjudication_rag_query": rag_queries.get("adjudication", ""),
        "data_source": data_source,
        "force_full_analysis": force_full_analysis,
        "result_json": json.dumps(quick_result, ensure_ascii=False),
    }
'''


def _build_finalizer_code(route: str, llm_call_count: int) -> str:
    route_literal = json.dumps(route, ensure_ascii=False)
    return f'''
import json

FINAL_ROUTE = {route_literal}
LLM_CALL_COUNT = {llm_call_count}
ALLOWED_STATUS = {{"normal", "watch", "warning", "sensor_check", "uncertain"}}
ALLOWED_RISK = {{"none", "water_quality_shift", "physiological_deviation", "combined_anomaly", "sensor_anomaly", "insufficient_evidence"}}
ALLOWED_STRENGTH = {{"low", "moderate", "high"}}
ALLOWED_SOURCE = {{"deterministic", "water_quality_agent", "physiological_agent", "sensor_agent", "adjudicator", "conflict_reviewer"}}


def parse_object(value):
    if isinstance(value, dict):
        return value, True
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return (parsed, True) if isinstance(parsed, dict) else ({{}}, False)
        except Exception:
            return {{}}, False
    return {{}}, False


def parse_list(value):
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []
    return []


def normalize_evidence(value):
    result = []
    if not isinstance(value, list):
        return result
    for item in value:
        if not isinstance(item, dict):
            continue
        source = str(item.get("source", "adjudicator"))
        if source not in ALLOWED_SOURCE:
            source = "adjudicator" if FINAL_ROUTE == "ADJUDICATED" else "conflict_reviewer"
        reliability = str(item.get("reliability", "low"))
        if reliability not in ALLOWED_STRENGTH:
            reliability = "low"
        result.append({{
            "source": source,
            "variable": str(item.get("variable", "")),
            "observation": str(item.get("observation", "")),
            "supports": str(item.get("supports", "")),
            "reliability": reliability,
        }})
    return result


def main(window_id, entry_route, data_source, force_full_analysis, event_context_used, eligible_for_detection_metric, trigger_reasons_json, agent_bundle_json, final_source_json):
    final_source, parse_ok = parse_object(final_source_json)
    agent_bundle, _ = parse_object(agent_bundle_json)
    status = str(final_source.get("status", "uncertain"))
    risk_type = str(final_source.get("risk_type", "insufficient_evidence"))
    strength = str(final_source.get("evidence_strength", "low"))
    if status not in ALLOWED_STATUS:
        status = "uncertain"
    if risk_type not in ALLOWED_RISK:
        risk_type = "insufficient_evidence"
    if strength not in ALLOWED_STRENGTH:
        strength = "low"
    summary = str(final_source.get("summary", "当前证据不足，无法形成稳定结论。"))
    action = str(final_source.get("action", "人工复核原始数据和设备状态。"))
    needs_review = bool(final_source.get("needs_human_review", False)) or not parse_ok
    evidence = normalize_evidence(final_source.get("evidence", []))
    unsupported = final_source.get("unsupported_claims", [])
    violations = final_source.get("domain_violations", [])
    if not isinstance(unsupported, list):
        unsupported = []
    if not isinstance(violations, list):
        violations = []
    if unsupported or violations:
        status = "uncertain"
        risk_type = "insufficient_evidence"
        strength = "low"
        needs_review = True

    memory_candidate = None
    raw_candidate = final_source.get("memory_candidate")
    allowed_cases = {{"water_quality_shift", "physiological_deviation", "combined_anomaly", "sensor_anomaly", "uncertain_case"}}
    if isinstance(raw_candidate, dict) and bool(raw_candidate.get("eligible", False)) and status != "normal":
        case_type = str(raw_candidate.get("case_type", "uncertain_case"))
        if case_type not in allowed_cases:
            case_type = "uncertain_case"
        pattern = str(raw_candidate.get("pattern", summary)).strip() or summary
        memory_candidate = {{
            "candidate_id": f"{{window_id}}:{{FINAL_ROUTE.lower()}}",
            "case_type": case_type,
            "pattern": pattern,
            "evidence_window_ids": [window_id],
            "review_status": "pending",
        }}

    trigger_reasons = parse_list(trigger_reasons_json)
    result = {{
        "schema_version": "dimas.result.v1",
        "window_id": window_id,
        "analysis_route": FINAL_ROUTE,
        "status": status,
        "risk_type": risk_type,
        "evidence_strength": strength,
        "summary": summary,
        "action": action,
        "needs_human_review": needs_review,
        "event_context_used": bool(event_context_used),
        "eligible_for_detection_metric": bool(eligible_for_detection_metric),
        "trigger_reasons": trigger_reasons,
        "evidence": evidence,
        "agent_outputs": {{
            "entry_route": entry_route,
            "domains": agent_bundle,
            "final_source": final_source,
        }},
        "memory_candidate": memory_candidate,
        "processing": {{
            "data_source": data_source if data_source in {{"live", "replay"}} else "live",
            "force_full_analysis": bool(force_full_analysis),
            "llm_invoked": True,
            "llm_call_count": LLM_CALL_COUNT,
        }},
    }}
    return {{
        "window_id": window_id,
        "analysis_route": FINAL_ROUTE,
        "status": status,
        "summary": summary,
        "action": action,
        "result_json": json.dumps(result, ensure_ascii=False),
    }}
'''


def _node(node_id: str, data: dict[str, Any], x: float, y: float, height: int = 90) -> dict[str, Any]:
    return {
        "data": data,
        "height": height,
        "id": node_id,
        "position": {"x": x, "y": y},
        "positionAbsolute": {"x": x, "y": y},
        "selected": False,
        "sourcePosition": "right",
        "targetPosition": "left",
        "type": "custom",
        "width": 242,
    }


def _start_node() -> dict[str, Any]:
    data = {
        "desc": "接收服务器生成的dimas.window.v1十分钟窗口JSON字符串。",
        "selected": False,
        "title": "开始",
        "type": "start",
        "variables": [
            {
                "default": "",
                "hint": "由Jetson/服务器提交的完整十分钟窗口JSON字符串",
                "label": "window_payload",
                "max_length": 200000,
                "options": [],
                "required": True,
                "type": "paragraph",
                "variable": "window_payload",
            }
        ],
    }
    return _node(IDS["start"], data, 0, 300, 116)


def _code_node(
    node_id: str,
    title: str,
    code: str,
    variables: list[dict[str, Any]],
    outputs: dict[str, str],
    x: float,
    y: float,
) -> dict[str, Any]:
    data = {
        "code": code.strip() + "\n",
        "code_language": "python3",
        "outputs": {name: {"children": None, "type": value_type} for name, value_type in outputs.items()},
        "selected": False,
        "title": title,
        "type": "code",
        "variables": variables,
    }
    return _node(node_id, data, x, y, 54)


def _variable(source: str, output: str, name: str, value_type: str = "string") -> dict[str, Any]:
    return {
        "value_selector": [source, output],
        "value_type": value_type,
        "variable": name,
    }


def _if_node(node_id: str, title: str, source: str, output: str, x: float, y: float) -> dict[str, Any]:
    data = {
        "cases": [
            {
                "case_id": "true",
                "conditions": [
                    {
                        "comparison_operator": "is",
                        "id": f"condition-{node_id}",
                        "value": True,
                        "varType": "boolean",
                        "variable_selector": [source, output],
                    }
                ],
                "id": "true",
                "logical_operator": "and",
            }
        ],
        "selected": False,
        "title": title,
        "type": "if-else",
    }
    return _node(node_id, data, x, y, 126)


def _retrieval_node(
    node_id: str,
    title: str,
    dataset_id: str,
    query_output: str,
    x: float,
    y: float,
    top_k: int = 5,
) -> dict[str, Any]:
    data = {
        "dataset_ids": [dataset_id],
        "multiple_retrieval_config": {
            "reranking_enable": True,
            "reranking_mode": "reranking_model",
            "reranking_model": {"model": "gte-rerank", "provider": "langgenius/tongyi/tongyi"},
            "score_threshold": 0.35,
            "top_k": top_k,
        },
        "query_attachment_selector": [],
        "query_variable_selector": [IDS["gate"], query_output],
        "retrieval_mode": "multiple",
        "selected": False,
        "title": title,
        "type": "knowledge-retrieval",
    }
    return _node(node_id, data, x, y, 90)


def _llm_node(
    node_id: str,
    title: str,
    system_prompt: str,
    user_prompt: str,
    x: float,
    y: float,
    max_tokens: int = 1800,
) -> dict[str, Any]:
    data = {
        "context": {"enabled": False, "variable_selector": []},
        "model": {
            "completion_params": {
                "max_tokens": max_tokens,
                "response_format": "json_object",
                "temperature": 0.1,
                "top_p": 0.8,
            },
            "mode": "chat",
            "name": "deepseek-v3",
            "provider": "langgenius/tongyi/tongyi",
        },
        "prompt_template": [
            {"id": f"{node_id}-system", "role": "system", "text": system_prompt.strip()},
            {"id": f"{node_id}-user", "role": "user", "text": user_prompt.strip()},
        ],
        "selected": False,
        "title": title,
        "type": "llm",
        "vision": {"enabled": False},
    }
    return _node(node_id, data, x, y, 98)


def _end_node(node_id: str, title: str, source: str, x: float, y: float) -> dict[str, Any]:
    data = {
        "outputs": [
            {
                "value_selector": [source, output],
                "value_type": "string",
                "variable": output,
            }
            for output in VISIBLE_OUTPUTS
        ],
        "selected": False,
        "title": title,
        "type": "end",
    }
    return _node(node_id, data, x, y, 366)


def _edge(source: str, target: str, source_handle: str = "source") -> dict[str, Any]:
    source_type = _NODE_TYPES[source]
    target_type = _NODE_TYPES[target]
    return {
        "data": {
            "isInIteration": False,
            "isInLoop": False,
            "sourceType": source_type,
            "targetType": target_type,
        },
        "id": f"{source}-{source_handle}-{target}-target",
        "source": source,
        "sourceHandle": source_handle,
        "target": target,
        "targetHandle": "target",
        "type": "custom",
        "zIndex": 0,
    }


_NODE_TYPES = {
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
    IDS["adjudicator"]: "llm",
    IDS["adjudication_parser"]: "code",
    IDS["conflict_branch"]: "if-else",
    IDS["finalizer"]: "code",
    IDS["final_end"]: "end",
    IDS["conflict_reviewer"]: "llm",
    IDS["conflict_finalizer"]: "code",
    IDS["conflict_end"]: "end",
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
    nodes = [
        _start_node(),
        _code_node(
            IDS["gate"],
            "DI-MAS入口门控",
            _build_gate_code(),
            [_variable(IDS["start"], "window_payload", "window_payload")],
            gate_outputs,
            340,
            300,
        ),
        _if_node(IDS["full_branch"], "是否进入完整分析", IDS["gate"], "full_analysis_required", 680, 300),
        _end_node(IDS["quick_end"], "快速路径输出", IDS["gate"], 1020, 820),
        _retrieval_node(IDS["water_rag"], "水质知识检索", DATASET_IDS["water"], "water_rag_query", 1020, 0),
        _retrieval_node(IDS["physio_rag"], "生理知识检索", DATASET_IDS["physiological"], "physiological_rag_query", 1020, 180),
        _retrieval_node(IDS["sensor_rag"], "传感器知识检索", DATASET_IDS["sensor"], "sensor_rag_query", 1020, 360),
        _retrieval_node(IDS["adjudication_rag"], "仲裁规则检索", DATASET_IDS["adjudication"], "adjudication_rag_query", 1020, 540, 6),
        _retrieval_node(IDS["memory_rag"], "已审核病例检索", DATASET_IDS["verified_memory"], "adjudication_rag_query", 1020, 700, 3),
        _llm_node(
            IDS["water_agent"],
            "水质背景智能体",
            WATER_AGENT_PROMPT,
            f"""[水质窗口上下文]\n{{{{#{IDS['gate']}.water_context#}}}}\n\n[水质专家知识]\n{{{{#{IDS['water_rag']}.result#}}}}\n\n只依据以上内容完成水质背景分析。""",
            1380,
            0,
        ),
        _llm_node(
            IDS["physio_agent"],
            "生理证据智能体",
            PHYSIO_AGENT_PROMPT,
            f"""[个体与群体心率上下文]\n{{{{#{IDS['gate']}.physiological_context#}}}}\n\n[生理专家知识]\n{{{{#{IDS['physio_rag']}.result#}}}}\n\n只依据以上内容完成生理证据分析。""",
            1380,
            250,
        ),
        _llm_node(
            IDS["sensor_agent"],
            "传感器可信性智能体",
            SENSOR_AGENT_PROMPT,
            f"""[传感器质量上下文]\n{{{{#{IDS['gate']}.sensor_context#}}}}\n\n[传感器专家知识]\n{{{{#{IDS['sensor_rag']}.result#}}}}\n\n只依据以上内容判断数据可信性。""",
            1380,
            500,
        ),
        _code_node(
            IDS["domain_normalizer"],
            "领域输出规范化",
            DOMAIN_NORMALIZER_CODE,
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
        _llm_node(
            IDS["adjudicator"],
            "领域仲裁智能体",
            ADJUDICATOR_PROMPT,
            f"""[确定性入口与事件可见性]\n{{{{#{IDS['gate']}.adjudication_context#}}}}\n\n[规范化领域输出]\n{{{{#{IDS['domain_normalizer']}.agent_bundle_json#}}}}\n\n[仲裁规则知识]\n{{{{#{IDS['adjudication_rag']}.result#}}}}\n\n[冻结的已审核病例]\n{{{{#{IDS['memory_rag']}.result#}}}}\n\n形成一次仲裁结果。""",
            2100,
            250,
            2200,
        ),
        _code_node(
            IDS["adjudication_parser"],
            "仲裁结果规范化与冲突判定",
            ADJUDICATION_PARSER_CODE,
            [
                _variable(IDS["adjudicator"], "text", "adjudication_text"),
                _variable(IDS["domain_normalizer"], "agent_bundle_json", "agent_bundle_json"),
                _variable(IDS["domain_normalizer"], "normalization_issue_count", "normalization_issue_count", "number"),
                _variable(IDS["domain_normalizer"], "unsupported_claim_count", "unsupported_claim_count", "number"),
                _variable(IDS["domain_normalizer"], "domain_violation_count", "domain_violation_count", "number"),
            ],
            {
                "should_conflict_review": "boolean",
                "review_reasons_json": "string",
                "normalized_adjudication_json": "string",
            },
            2460,
            250,
        ),
        _if_node(IDS["conflict_branch"], "是否需要冲突复核", IDS["adjudication_parser"], "should_conflict_review", 2800, 250),
        _code_node(
            IDS["finalizer"],
            "完整路径终审输出",
            _build_finalizer_code("ADJUDICATED", 4),
            _finalizer_variables(IDS["adjudication_parser"], "normalized_adjudication_json"),
            {name: "string" for name in VISIBLE_OUTPUTS},
            3140,
            80,
        ),
        _end_node(IDS["final_end"], "完整路径输出", IDS["finalizer"], 3820, 40),
        _llm_node(
            IDS["conflict_reviewer"],
            "冲突复核智能体",
            CONFLICT_REVIEW_PROMPT,
            f"""[冲突触发原因]\n{{{{#{IDS['adjudication_parser']}.review_reasons_json#}}}}\n\n[一次仲裁结果]\n{{{{#{IDS['adjudication_parser']}.normalized_adjudication_json#}}}}\n\n[规范化领域输出]\n{{{{#{IDS['domain_normalizer']}.agent_bundle_json#}}}}\n\n[仲裁规则知识]\n{{{{#{IDS['adjudication_rag']}.result#}}}}\n\n删除无依据内容并形成保守复核结果。""",
            3140,
            470,
            2200,
        ),
        _code_node(
            IDS["conflict_finalizer"],
            "冲突复核终审输出",
            _build_finalizer_code("CONFLICT_REVIEWED", 5),
            _finalizer_variables(IDS["conflict_reviewer"], "text"),
            {name: "string" for name in VISIBLE_OUTPUTS},
            3480,
            470,
        ),
        _end_node(IDS["conflict_end"], "冲突复核输出", IDS["conflict_finalizer"], 3820, 470),
    ]
    return nodes


def _finalizer_variables(final_source_node: str, final_source_output: str) -> list[dict[str, Any]]:
    return [
        _variable(IDS["gate"], "window_id", "window_id"),
        _variable(IDS["gate"], "analysis_route", "entry_route"),
        _variable(IDS["gate"], "data_source", "data_source"),
        _variable(IDS["gate"], "force_full_analysis", "force_full_analysis", "boolean"),
        _variable(IDS["gate"], "event_context_used", "event_context_used", "boolean"),
        _variable(IDS["gate"], "eligible_for_detection_metric", "eligible_for_detection_metric", "boolean"),
        _variable(IDS["gate"], "trigger_reasons_json", "trigger_reasons_json"),
        _variable(IDS["domain_normalizer"], "agent_bundle_json", "agent_bundle_json"),
        _variable(final_source_node, final_source_output, "final_source_json"),
    ]


def _build_edges() -> list[dict[str, Any]]:
    edges = [
        _edge(IDS["start"], IDS["gate"]),
        _edge(IDS["gate"], IDS["full_branch"]),
        _edge(IDS["full_branch"], IDS["quick_end"], "false"),
    ]
    for retrieval_id in (IDS["water_rag"], IDS["physio_rag"], IDS["sensor_rag"], IDS["adjudication_rag"], IDS["memory_rag"]):
        edges.append(_edge(IDS["full_branch"], retrieval_id, "true"))
    edges.extend(
        [
            _edge(IDS["water_rag"], IDS["water_agent"]),
            _edge(IDS["physio_rag"], IDS["physio_agent"]),
            _edge(IDS["sensor_rag"], IDS["sensor_agent"]),
            _edge(IDS["water_agent"], IDS["domain_normalizer"]),
            _edge(IDS["physio_agent"], IDS["domain_normalizer"]),
            _edge(IDS["sensor_agent"], IDS["domain_normalizer"]),
            _edge(IDS["domain_normalizer"], IDS["adjudicator"]),
            _edge(IDS["adjudication_rag"], IDS["adjudicator"]),
            _edge(IDS["memory_rag"], IDS["adjudicator"]),
            _edge(IDS["adjudicator"], IDS["adjudication_parser"]),
            _edge(IDS["adjudication_parser"], IDS["conflict_branch"]),
            _edge(IDS["conflict_branch"], IDS["finalizer"], "false"),
            _edge(IDS["finalizer"], IDS["final_end"]),
            _edge(IDS["conflict_branch"], IDS["conflict_reviewer"], "true"),
            _edge(IDS["conflict_reviewer"], IDS["conflict_finalizer"]),
            _edge(IDS["conflict_finalizer"], IDS["conflict_end"]),
        ]
    )
    return edges


def build_workflow() -> dict[str, Any]:
    return {
        "app": {
            "description": "面向单缸牡蛎连续监测的领域隔离多智能体风险监测与异常解释工作流。",
            "icon": "🤖",
            "icon_background": "#D1E0FF",
            "mode": "workflow",
            "name": "DI-MAS-B6-v1.0-final",
            "use_icon_as_answer_icon": False,
        },
        "dependencies": [
            {
                "current_identifier": None,
                "type": "marketplace",
                "value": {
                    "marketplace_plugin_unique_identifier": TONGYI_DEPENDENCY,
                    "version": None,
                },
            }
        ],
        "kind": "app",
        "version": "0.5.0",
        "workflow": {
            "conversation_variables": [],
            "environment_variables": [],
            "features": {
                "file_upload": {
                    "allowed_file_extensions": [".JPG", ".JPEG", ".PNG", ".GIF", ".WEBP", ".SVG"],
                    "allowed_file_types": ["image"],
                    "allowed_file_upload_methods": ["local_file", "remote_url"],
                    "enabled": False,
                    "fileUploadConfig": {
                        "audio_file_size_limit": 50,
                        "batch_count_limit": 5,
                        "file_size_limit": 15,
                        "image_file_batch_limit": 10,
                        "image_file_size_limit": 10,
                        "single_chunk_attachment_limit": 10,
                        "video_file_size_limit": 100,
                        "workflow_file_upload_limit": 10,
                    },
                    "image": {
                        "enabled": False,
                        "number_limits": 3,
                        "transfer_methods": ["local_file", "remote_url"],
                    },
                    "number_limits": 3,
                },
                "opening_statement": "",
                "retriever_resource": {"enabled": True},
                "sensitive_word_avoidance": {"enabled": False},
                "speech_to_text": {"enabled": False},
                "suggested_questions": [],
                "suggested_questions_after_answer": {"enabled": False},
                "text_to_speech": {"enabled": False, "language": "", "voice": ""},
            },
            "graph": {
                "edges": _build_edges(),
                "nodes": _build_nodes(),
                "viewport": {"x": -80, "y": 80, "zoom": 0.65},
            },
            "rag_pipeline_variables": [],
        },
    }


def write_workflow(destination: Path = DEFAULT_DESTINATION) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        yaml.safe_dump(build_workflow(), allow_unicode=True, sort_keys=False, width=1000),
        encoding="utf-8",
    )
    return destination


if __name__ == "__main__":
    print(write_workflow())
