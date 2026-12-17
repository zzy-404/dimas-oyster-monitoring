from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

try:
    from tools import build_b6_v1 as base
    from tools import build_b6_v1_1 as v11
except ModuleNotFoundError:
    import build_b6_v1 as base
    import build_b6_v1_1 as v11


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESTINATION = (
    ROOT
    / "基线模型和消融模型"
    / "最终版"
    / "DI-MAS-B6-v1.2-audited-full-chain-candidate.yml"
)

IDS = {
    "start": "2200000000001",
    "gate": "2200000000002",
    "full_branch": "2200000000003",
    "quick_end": "2200000000004",
    "water_rag": "2200000000011",
    "physio_rag": "2200000000012",
    "sensor_rag": "2200000000013",
    "adjudication_rag": "2200000000014",
    "memory_rag": "2200000000015",
    "rag_organizer": "2200000000020",
    "water_agent": "2200000000021",
    "physio_agent": "2200000000022",
    "sensor_agent": "2200000000023",
    "water_parser": "2200000000031",
    "physio_parser": "2200000000032",
    "sensor_parser": "2200000000033",
    "first_adjudicator": "2200000000041",
    "first_parser": "2200000000042",
    "second_trigger": "2200000000043",
    "second_branch": "2200000000044",
    "first_finalizer": "2200000000051",
    "first_end": "2200000000052",
    "water_reviewer": "2200000000061",
    "physio_reviewer": "2200000000062",
    "water_review_parser": "2200000000063",
    "physio_review_parser": "2200000000064",
    "final_adjudicator": "2200000000071",
    "final_parser": "2200000000072",
    "second_finalizer": "2200000000073",
    "second_end": "2200000000074",
}


RAG_ORGANIZER_CODE = r'''
import json
import re


SOURCE_CONFIG = {
    "water": ("WATER_RAG_CONTEXT", 5, 1200, False),
    "physiological": ("PHYSIOLOGICAL_RAG_CONTEXT", 5, 1200, False),
    "sensor": ("SENSOR_RAG_CONTEXT", 5, 1200, False),
    "adjudication": ("ADJUDICATION_RAG_CONTEXT", 6, 1400, False),
    "verified_memory": ("VERIFIED_MEMORY_RAG_CONTEXT", 3, 1500, True),
}


def strip_fence(text):
    if not isinstance(text, str):
        return text
    text = re.sub(r"```json\s*", "", text)
    return re.sub(r"```\s*", "", text).strip()


def parse_retrieval(value):
    if value is None:
        return []
    if isinstance(value, str):
        text = strip_fence(value)
        try:
            return parse_retrieval(json.loads(text))
        except Exception:
            return [{"content": text}] if text else []
    if isinstance(value, list):
        if len(value) == 1 and isinstance(value[0], dict):
            first = value[0]
            for key in ("result", "data", "records", "documents", "retriever_resources", "items", "output"):
                if key in first:
                    return parse_retrieval(first.get(key))
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        for key in ("result", "data", "records", "documents", "retriever_resources", "items", "output"):
            if key in value:
                return parse_retrieval(value.get(key))
        return [value]
    return []


def pick_content(item):
    for key in ("content", "text", "page_content", "answer", "body"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    segment = item.get("segment")
    if isinstance(segment, str) and segment.strip():
        return segment.strip()
    if isinstance(segment, dict):
        for key in ("content", "text"):
            value = segment.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        for key in ("content", "text", "body"):
            value = metadata.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return json.dumps(item, ensure_ascii=False, sort_keys=True)


def pick_doc_id(item, index):
    for key in ("document_id", "segment_id", "doc_id", "source_id", "id"):
        if item.get(key) not in (None, ""):
            return str(item.get(key))
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        for key in ("document_id", "segment_id", "doc_id", "case_id", "file_name", "source", "id"):
            if metadata.get(key) not in (None, ""):
                return str(metadata.get(key))
    content = pick_content(item)
    for pattern in (r"CASE_ID:\s*([^\n\r]+)", r"\[SEGMENT_ID\]:\s*([^\n\r]+)"):
        match = re.search(pattern, content)
        if match:
            return match.group(1).strip()
    return f"unknown_{index}"


def pick_score(item):
    for key in ("score", "relevance_score", "similarity", "rerank_score"):
        if item.get(key) is not None:
            return str(item.get(key))
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        for key in ("score", "relevance_score", "similarity", "rerank_score"):
            if metadata.get(key) is not None:
                return str(metadata.get(key))
    return ""


def case_header(content):
    result = {}
    for key in (
        "CASE_ID", "RUN_ID", "SCENARIO_ID", "ADJUDICATION_ROUND",
        "RISK_LEVEL", "RISK_TYPE", "SENSOR_STATUS", "MEMORY_STATUS",
        "TRIGGER_CONDITION"
    ):
        match = re.search(rf"{key}:\s*([^\n\r]+)", content)
        if match:
            result[key] = match.group(1).strip()
    return result


def organize(value, source_key):
    title, max_items, max_chars, include_header = SOURCE_CONFIG[source_key]
    items = parse_retrieval(value)
    blocks = []
    doc_ids = []
    for index, item in enumerate(items[:max_items]):
        content = pick_content(item)[:max_chars]
        doc_id = pick_doc_id(item, index)
        doc_ids.append(doc_id)
        lines = [
            f"[{source_key}_{index}]",
            f"document_id={doc_id}",
            f"score={pick_score(item)}",
        ]
        if include_header:
            header = case_header(content)
            if header:
                lines.append("case_header=" + json.dumps(header, ensure_ascii=False, sort_keys=True))
        lines.append("content=" + content)
        blocks.append("\n".join(lines))
    if not blocks:
        blocks.append("NO_RETRIEVAL_RESULT")
    context = f"{title}_START\n\n" + "\n\n".join(blocks) + f"\n\n{title}_END"
    trace = {
        "hit_count": len(items),
        "included_count": min(len(items), max_items),
        "document_ids": doc_ids,
    }
    return context, doc_ids, trace


def main(water_retrieval=None, physiological_retrieval=None, sensor_retrieval=None, adjudication_retrieval=None, memory_retrieval=None):
    raw = {
        "water": water_retrieval,
        "physiological": physiological_retrieval,
        "sensor": sensor_retrieval,
        "adjudication": adjudication_retrieval,
        "verified_memory": memory_retrieval,
    }
    contexts = {}
    doc_ids = {}
    trace = {}
    for key, value in raw.items():
        contexts[key], doc_ids[key], trace[key] = organize(value, key)
    return {
        "water_rag_context": contexts["water"],
        "physiological_rag_context": contexts["physiological"],
        "sensor_rag_context": contexts["sensor"],
        "adjudication_rag_context": contexts["adjudication"],
        "memory_rag_context": contexts["verified_memory"],
        "water_doc_ids_json": json.dumps(doc_ids["water"], ensure_ascii=False),
        "physiological_doc_ids_json": json.dumps(doc_ids["physiological"], ensure_ascii=False),
        "sensor_doc_ids_json": json.dumps(doc_ids["sensor"], ensure_ascii=False),
        "adjudication_doc_ids_json": json.dumps(doc_ids["adjudication"], ensure_ascii=False),
        "memory_doc_ids_json": json.dumps(doc_ids["verified_memory"], ensure_ascii=False),
        "water_hit_count": trace["water"]["hit_count"],
        "physiological_hit_count": trace["physiological"]["hit_count"],
        "sensor_hit_count": trace["sensor"]["hit_count"],
        "adjudication_hit_count": trace["adjudication"]["hit_count"],
        "memory_hit_count": trace["verified_memory"]["hit_count"],
        "rag_trace_json": json.dumps(trace, ensure_ascii=False, sort_keys=True),
    }
'''


PARSER_ENGINE_CODE = r'''
import json


COMMON_FORBIDDEN = ["vibrio", "disease", "病原", "疾病", "死亡", "中毒"]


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


def unique(items):
    return list(dict.fromkeys(str(item) for item in items if str(item)))


def strict_bool(value, default, issues, label):
    if isinstance(value, bool):
        return value
    issues.append(f"{label}_must_be_boolean")
    return default


def scan_forbidden(obj, tokens):
    text = json.dumps(obj, ensure_ascii=False).lower()
    return [token for token in tokens if token.lower() in text]


def check_shape(obj, required, allowed, issues):
    for name in sorted(required - set(obj)):
        issues.append(f"missing_required_field:{name}")
    for name in sorted(set(obj) - allowed):
        issues.append(f"unknown_field:{name}")


def enum_value(obj, field, allowed, fallback, issues):
    value = str(obj.get(field, fallback))
    if value not in allowed:
        issues.append(f"invalid_{field}:{value}")
        return fallback
    return value


def normalize_initial(obj, parse_ok, issues):
    configs = {
        "water": {
            "agent": "water_quality",
            "statuses": {"normal", "watch", "warning", "uncertain"},
            "patterns": {"none", "temperature_shift", "salinity_shift", "ph_shift", "do_shift", "compound", "unknown"},
            "required": {"agent", "status", "pattern", "observations", "event_context_consistency", "evidence_strength", "summary", "unsupported_claims", "domain_violations"},
            "forbidden": ["heart_rate", "bpm", "robust_z", "o01", "o02", "o03", "o04", "o05", "o06", "o07", "o08"],
        },
        "physiological": {
            "agent": "physiological",
            "statuses": {"normal", "watch", "warning", "uncertain"},
            "patterns": {"stable", "group_elevated", "group_depressed", "mixed", "insufficient_valid_individuals", "unknown"},
            "required": {"agent", "status", "pattern", "valid_oyster_count", "abnormal_oyster_count", "observations", "evidence_strength", "summary", "unsupported_claims", "domain_violations"},
            "forbidden": ["temperature_c", "salinity_ppt", "dissolved_oxygen", "conductivity_ms_cm", "tds_mg_l", "event_type", "freshwater_addition", "partial_water_change"],
        },
        "sensor": {
            "agent": "sensor",
            "statuses": {"reliable", "suspected_fault", "fault", "uncertain"},
            "patterns": {"none", "missing", "spike", "stuck", "drift", "gross_range", "cross_sensor_inconsistency", "heart_rate_signal_quality", "multiple", "unknown"},
            "required": {"agent", "status", "pattern", "suspect_variables", "observations", "block_ecological_interpretation", "evidence_strength", "summary", "unsupported_claims", "domain_violations"},
            "forbidden": [],
        },
    }
    config = configs[PARSER_SCHEMA]
    if parse_ok:
        check_shape(obj, config["required"], config["required"], issues)
    if str(obj.get("agent", config["agent"])) != config["agent"]:
        issues.append("agent_identity_mismatch")
    status = enum_value(obj, "status", config["statuses"], "uncertain", issues)
    pattern = enum_value(obj, "pattern", config["patterns"], "unknown", issues)
    strength = enum_value(obj, "evidence_strength", {"low", "moderate", "high"}, "low", issues)
    unsupported = as_list(obj.get("unsupported_claims"))
    violations = as_list(obj.get("domain_violations"))
    violations += [f"forbidden_token:{token}" for token in scan_forbidden(obj, config["forbidden"] + COMMON_FORBIDDEN)]
    if unsupported:
        issues.append("unsupported_claim_present")
    if violations:
        issues.append("domain_violation_present")
    block = False
    normalized = {
        "agent": config["agent"],
        "status": status,
        "pattern": pattern,
        "observations": as_list(obj.get("observations")),
        "evidence_strength": strength,
        "summary": str(obj.get("summary", "该领域输出证据不足。")),
        "unsupported_claims": unsupported,
        "domain_violations": unique(violations),
    }
    if PARSER_SCHEMA == "water":
        normalized["event_context_consistency"] = enum_value(
            obj,
            "event_context_consistency",
            {"not_used", "consistent", "inconsistent", "insufficient"},
            "insufficient",
            issues,
        )
    elif PARSER_SCHEMA == "physiological":
        for field in ("valid_oyster_count", "abnormal_oyster_count"):
            try:
                normalized[field] = int(obj.get(field, 0) or 0)
            except Exception:
                normalized[field] = 0
                issues.append(f"invalid_integer:{field}")
    else:
        normalized["suspect_variables"] = as_list(obj.get("suspect_variables"))
        block = strict_bool(obj.get("block_ecological_interpretation", True), True, issues, "block_ecological_interpretation")
        normalized["block_ecological_interpretation"] = block
    return normalized, block


def normalize_review(obj, parse_ok, issues):
    configs = {
        "water_review": {
            "agent": "water_second_pass",
            "patterns": {"none", "temperature_shift", "salinity_shift", "ph_shift", "do_shift", "compound", "sensor_artifact_possible", "unknown"},
            "forbidden": ["heart_rate", "bpm", "robust_z", "o01", "o02", "o03", "o04", "o05", "o06", "o07", "o08"],
        },
        "physiological_review": {
            "agent": "physiological_second_pass",
            "patterns": {"stable", "group_elevated", "group_depressed", "mixed", "sensor_artifact_possible", "insufficient_valid_individuals", "unknown"},
            "forbidden": ["temperature_c", "salinity_ppt", "dissolved_oxygen", "conductivity_ms_cm", "tds_mg_l", "event_type", "freshwater_addition", "partial_water_change"],
        },
    }
    config = configs[PARSER_SCHEMA]
    required = {"agent", "review_status", "revised_pattern", "evidence_strength", "supporting_evidence", "evidence_gaps", "summary", "unsupported_claims", "domain_violations"}
    if parse_ok:
        check_shape(obj, required, required, issues)
    if str(obj.get("agent", config["agent"])) != config["agent"]:
        issues.append("agent_identity_mismatch")
    review_status = enum_value(obj, "review_status", {"resolved", "unresolved", "sensor_check_required"}, "unresolved", issues)
    pattern = enum_value(obj, "revised_pattern", config["patterns"], "unknown", issues)
    strength = enum_value(obj, "evidence_strength", {"low", "moderate", "high"}, "low", issues)
    unsupported = as_list(obj.get("unsupported_claims"))
    violations = as_list(obj.get("domain_violations"))
    violations += [f"forbidden_token:{token}" for token in scan_forbidden(obj, config["forbidden"] + COMMON_FORBIDDEN)]
    if unsupported:
        issues.append("unsupported_claim_present")
    if violations:
        issues.append("domain_violation_present")
    normalized = {
        "agent": config["agent"],
        "review_status": review_status,
        "revised_pattern": pattern,
        "evidence_strength": strength,
        "supporting_evidence": as_list(obj.get("supporting_evidence")),
        "evidence_gaps": as_list(obj.get("evidence_gaps")),
        "summary": str(obj.get("summary", "二审证据不足。")),
        "unsupported_claims": unsupported,
        "domain_violations": unique(violations),
    }
    return normalized, review_status == "sensor_check_required"


def main(llm_output):
    obj, parse_ok = parse_object(llm_output)
    issues = []
    if not parse_ok:
        issues.append("json_parse_failed")
    if PARSER_SCHEMA in {"water", "physiological", "sensor"}:
        normalized, block = normalize_initial(obj, parse_ok, issues)
        status = normalized["status"]
        pattern = normalized["pattern"]
    else:
        normalized, block = normalize_review(obj, parse_ok, issues)
        status = normalized["review_status"]
        pattern = normalized["revised_pattern"]
    issues = unique(issues)
    validation = {
        "parser_schema": PARSER_SCHEMA,
        "parse_ok": parse_ok,
        "issues": issues,
        "issue_count": len(issues),
        "unsupported_claims_count": len(normalized["unsupported_claims"]),
        "domain_violations_count": len(normalized["domain_violations"]),
    }
    return {
        "agent_json": json.dumps(normalized, ensure_ascii=False, sort_keys=True),
        "validation_json": json.dumps(validation, ensure_ascii=False, sort_keys=True),
        "parse_ok": parse_ok,
        "issue_count": len(issues),
        "issues_json": json.dumps(issues, ensure_ascii=False),
        "unsupported_claims_count": validation["unsupported_claims_count"],
        "domain_violations_count": validation["domain_violations_count"],
        "status": status,
        "pattern": pattern,
        "evidence_strength": normalized["evidence_strength"],
        "block_ecological_interpretation": block,
    }
'''


def _build_parser_code(schema: str) -> str:
    return f"PARSER_SCHEMA = {json.dumps(schema, ensure_ascii=False)}\n" + PARSER_ENGINE_CODE


FIRST_ADJUDICATOR_PARSER_CODE = r'''
import json


ALLOWED_STATUS = {"normal", "watch", "warning", "sensor_check", "uncertain"}
ALLOWED_RISK = {"none", "water_quality_shift", "physiological_deviation", "combined_anomaly", "sensor_anomaly", "insufficient_evidence"}
ALLOWED_STRENGTH = {"low", "moderate", "high"}
ALLOWED_ADJUDICATION = {"final", "second_pass_required", "sensor_check_required", "uncertain"}
REQUIRED = {
    "agent", "adjudication_status", "status", "risk_type", "evidence_strength",
    "evidence", "conflicts_detected", "summary", "action", "needs_human_review",
    "unsupported_claims", "domain_violations", "memory_candidate"
}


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


def enum_value(obj, field, allowed, fallback, issues):
    value = str(obj.get(field, fallback))
    if value not in allowed:
        issues.append(f"invalid_{field}:{value}")
        return fallback
    return value


def main(llm_output):
    obj, parse_ok = parse_object(llm_output)
    issues = []
    if not parse_ok:
        issues.append("json_parse_failed")
    else:
        for field in sorted(REQUIRED - set(obj)):
            issues.append(f"missing_required_field:{field}")
        for field in sorted(set(obj) - REQUIRED):
            issues.append(f"unknown_field:{field}")
    if str(obj.get("agent", "first_cross_domain_adjudicator")) != "first_cross_domain_adjudicator":
        issues.append("agent_identity_mismatch")
    adjudication_status = enum_value(obj, "adjudication_status", ALLOWED_ADJUDICATION, "uncertain", issues)
    status = enum_value(obj, "status", ALLOWED_STATUS, "uncertain", issues)
    risk_type = enum_value(obj, "risk_type", ALLOWED_RISK, "insufficient_evidence", issues)
    strength = enum_value(obj, "evidence_strength", ALLOWED_STRENGTH, "low", issues)
    if status == "sensor_check" and risk_type != "sensor_anomaly":
        issues.append("sensor_check_requires_sensor_anomaly")
    if adjudication_status == "sensor_check_required" and status != "sensor_check":
        issues.append("sensor_check_required_requires_sensor_check_status")
    if status == "normal" and risk_type != "none":
        issues.append("normal_status_requires_none_risk_type")
    evidence = as_list(obj.get("evidence"))
    conflicts = as_list(obj.get("conflicts_detected"))
    unsupported = as_list(obj.get("unsupported_claims"))
    violations = as_list(obj.get("domain_violations"))
    if unsupported:
        issues.append("unsupported_claim_present")
    if violations:
        issues.append("domain_violation_present")
    raw_review = obj.get("needs_human_review", True)
    if isinstance(raw_review, bool):
        needs_review = raw_review
    else:
        needs_review = True
        issues.append("needs_human_review_must_be_boolean")
    memory_candidate = obj.get("memory_candidate")
    if memory_candidate is not None and not isinstance(memory_candidate, dict):
        memory_candidate = None
        issues.append("memory_candidate_must_be_object_or_null")
    issues = list(dict.fromkeys(issues))
    normalized = {
        "agent": "first_cross_domain_adjudicator",
        "adjudication_status": adjudication_status,
        "status": status,
        "risk_type": risk_type,
        "evidence_strength": strength,
        "evidence": evidence,
        "conflicts_detected": conflicts,
        "summary": str(obj.get("summary", "首轮证据不足。")),
        "action": str(obj.get("action", "继续复核当前窗口。")),
        "needs_human_review": needs_review,
        "unsupported_claims": unsupported,
        "domain_violations": violations,
        "memory_candidate": memory_candidate,
    }
    validation = {
        "parser_schema": "first_adjudicator",
        "parse_ok": parse_ok,
        "issues": issues,
        "issue_count": len(issues),
        "unsupported_claims_count": len(unsupported),
        "domain_violations_count": len(violations),
    }
    return {
        "agent_json": json.dumps(normalized, ensure_ascii=False, sort_keys=True),
        "validation_json": json.dumps(validation, ensure_ascii=False, sort_keys=True),
        "parse_ok": parse_ok,
        "issue_count": len(issues),
        "issues_json": json.dumps(issues, ensure_ascii=False),
        "unsupported_claims_count": len(unsupported),
        "domain_violations_count": len(violations),
        "status": status,
        "risk_type": risk_type,
        "adjudication_status": adjudication_status,
        "evidence_count": len(evidence),
        "needs_human_review": needs_review,
    }
'''


SECOND_TRIGGER_CODE = r'''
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


def validation_reasons(prefix, validation):
    reasons = []
    if not bool(validation.get("parse_ok", False)):
        reasons.append(f"{prefix}_parse_failed")
    if int(validation.get("issue_count", 0) or 0) > 0:
        reasons.append(f"{prefix}_validation_issue")
    if int(validation.get("unsupported_claims_count", 0) or 0) > 0:
        reasons.append(f"{prefix}_unsupported_claim")
    if int(validation.get("domain_violations_count", 0) or 0) > 0:
        reasons.append(f"{prefix}_domain_violation")
    return reasons


def main(
    first_json,
    first_validation_json,
    water_json,
    water_validation_json,
    physiological_json,
    physiological_validation_json,
    sensor_json,
    sensor_validation_json,
    rag_trace_json,
):
    first = parse_object(first_json)
    water = parse_object(water_json)
    physiological = parse_object(physiological_json)
    sensor = parse_object(sensor_json)
    validations = {
        "first_adjudication": parse_object(first_validation_json),
        "water_quality": parse_object(water_validation_json),
        "physiological": parse_object(physiological_validation_json),
        "sensor": parse_object(sensor_validation_json),
    }
    reasons = []
    for prefix, validation in validations.items():
        reasons.extend(validation_reasons(prefix, validation))

    adjudication_status = str(first.get("adjudication_status", "uncertain"))
    first_status = str(first.get("status", "uncertain"))
    if adjudication_status in {"second_pass_required", "uncertain"}:
        reasons.append(f"adjudication_status:{adjudication_status}")
    if bool(first.get("needs_human_review", False)):
        reasons.append("first_adjudicator_requests_review")
    conflicts = first.get("conflicts_detected", [])
    if isinstance(conflicts, list) and conflicts:
        reasons.append("first_conflict_present")
    evidence = first.get("evidence", [])
    if first_status == "warning" and (not isinstance(evidence, list) or not evidence):
        reasons.append("warning_without_structured_evidence")
    sensor_blocks = bool(sensor.get("block_ecological_interpretation", True))
    if sensor_blocks and first_status not in {"sensor_check", "uncertain"}:
        reasons.append("sensor_block_conflicts_with_first_adjudication")

    reasons = list(dict.fromkeys(reasons))
    first_bundle = {
        "water_quality": water,
        "physiological": physiological,
        "sensor": sensor,
        "first_adjudication": first,
        "validation": validations,
        "rag_trace": parse_object(rag_trace_json),
    }
    conflict_types = [
        str(item.get("conflict_type", "unknown"))
        for item in conflicts
        if isinstance(item, dict)
    ] if isinstance(conflicts, list) else []
    common = {
        "first_status": first_status,
        "first_risk_type": str(first.get("risk_type", "insufficient_evidence")),
        "first_adjudication_status": adjudication_status,
        "conflict_types": conflict_types,
        "second_pass_reasons": reasons,
        "sensor_gate": {
            "block_ecological_interpretation": sensor_blocks,
        },
    }
    water_brief = dict(common)
    water_brief["water_first_pass"] = water
    physiological_brief = dict(common)
    physiological_brief["physiological_first_pass"] = physiological
    return {
        "should_second_pass": len(reasons) > 0,
        "second_pass_reasons_json": json.dumps(reasons, ensure_ascii=False),
        "first_agent_bundle_json": json.dumps(first_bundle, ensure_ascii=False, sort_keys=True),
        "water_review_brief_json": json.dumps(water_brief, ensure_ascii=False, sort_keys=True),
        "physiological_review_brief_json": json.dumps(physiological_brief, ensure_ascii=False, sort_keys=True),
    }
'''


FINAL_ADJUDICATOR_PARSER_CODE = r'''
import json


ALLOWED_STATUS = {"normal", "watch", "warning", "sensor_check", "uncertain"}
ALLOWED_RISK = {"none", "water_quality_shift", "physiological_deviation", "combined_anomaly", "sensor_anomaly", "insufficient_evidence"}
ALLOWED_STRENGTH = {"low", "moderate", "high"}
REQUIRED = {
    "agent", "status", "risk_type", "evidence_strength", "evidence",
    "conflicts_resolved", "conflicts_remaining", "summary", "action",
    "needs_human_review", "unsupported_claims", "domain_violations",
    "memory_candidate"
}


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


def enum_value(obj, field, allowed, fallback, issues):
    value = str(obj.get(field, fallback))
    if value not in allowed:
        issues.append(f"invalid_{field}:{value}")
        return fallback
    return value


def review_issues(prefix, review, validation):
    issues = []
    if not bool(validation.get("parse_ok", False)):
        issues.append(f"{prefix}_parse_failed")
    if int(validation.get("issue_count", 0) or 0) > 0:
        issues.append(f"{prefix}_validation_issue")
    if str(review.get("review_status", "unresolved")) == "unresolved":
        issues.append(f"{prefix}_unresolved")
    return issues


def main(
    llm_output,
    first_agent_bundle_json,
    water_review_json,
    water_validation_json,
    physiological_review_json,
    physiological_validation_json,
):
    obj, parse_ok = parse_object(llm_output)
    first_bundle, _ = parse_object(first_agent_bundle_json)
    water, _ = parse_object(water_review_json)
    water_validation, _ = parse_object(water_validation_json)
    physiological, _ = parse_object(physiological_review_json)
    physiological_validation, _ = parse_object(physiological_validation_json)
    issues = []
    if not parse_ok:
        issues.append("json_parse_failed")
    else:
        for field in sorted(REQUIRED - set(obj)):
            issues.append(f"missing_required_field:{field}")
        for field in sorted(set(obj) - REQUIRED):
            issues.append(f"unknown_field:{field}")
    if str(obj.get("agent", "final_cross_domain_adjudicator")) != "final_cross_domain_adjudicator":
        issues.append("agent_identity_mismatch")
    status = enum_value(obj, "status", ALLOWED_STATUS, "uncertain", issues)
    risk_type = enum_value(obj, "risk_type", ALLOWED_RISK, "insufficient_evidence", issues)
    strength = enum_value(obj, "evidence_strength", ALLOWED_STRENGTH, "low", issues)
    unsupported = as_list(obj.get("unsupported_claims"))
    violations = as_list(obj.get("domain_violations"))
    conflicts_remaining = as_list(obj.get("conflicts_remaining"))
    if unsupported:
        issues.append("unsupported_claim_present")
    if violations:
        issues.append("domain_violation_present")
    if conflicts_remaining:
        issues.append("unresolved_final_conflict")
    if status == "sensor_check" and risk_type != "sensor_anomaly":
        issues.append("sensor_check_requires_sensor_anomaly")
    if status == "normal" and risk_type != "none":
        issues.append("normal_status_requires_none_risk_type")
    raw_review = obj.get("needs_human_review", True)
    if isinstance(raw_review, bool):
        needs_review = raw_review
    else:
        needs_review = True
        issues.append("needs_human_review_must_be_boolean")
    memory_candidate = obj.get("memory_candidate")
    if memory_candidate is not None and not isinstance(memory_candidate, dict):
        memory_candidate = None
        issues.append("memory_candidate_must_be_object_or_null")
    if issues:
        status = "uncertain"
        risk_type = "insufficient_evidence"
        strength = "low"
        needs_review = True
    issues = list(dict.fromkeys(issues))
    normalized = {
        "agent": "final_cross_domain_adjudicator",
        "status": status,
        "risk_type": risk_type,
        "evidence_strength": strength,
        "evidence": as_list(obj.get("evidence")),
        "conflicts_resolved": as_list(obj.get("conflicts_resolved")),
        "conflicts_remaining": conflicts_remaining,
        "summary": str(obj.get("summary", "最终证据不足。")),
        "action": str(obj.get("action", "人工复核原始数据和设备状态。")),
        "needs_human_review": needs_review,
        "unsupported_claims": unsupported,
        "domain_violations": violations,
        "memory_candidate": memory_candidate,
    }
    review_issue_list = review_issues("water_second_pass", water, water_validation)
    review_issue_list += review_issues("physiological_second_pass", physiological, physiological_validation)
    review_issue_list = list(dict.fromkeys(review_issue_list))
    agent_bundle = dict(first_bundle)
    agent_bundle.update({
        "water_second_pass": water,
        "physiological_second_pass": physiological,
        "review_validation": {
            "water": water_validation,
            "physiological": physiological_validation,
        },
        "review_normalization": {
            "issues": review_issue_list,
            "issue_count": len(review_issue_list),
        },
    })
    validation = {
        "parser_schema": "final_adjudicator",
        "parse_ok": parse_ok,
        "issues": issues,
        "issue_count": len(issues),
        "unsupported_claims_count": len(unsupported),
        "domain_violations_count": len(violations),
    }
    return {
        "agent_json": json.dumps(normalized, ensure_ascii=False, sort_keys=True),
        "validation_json": json.dumps(validation, ensure_ascii=False, sort_keys=True),
        "agent_bundle_json": json.dumps(agent_bundle, ensure_ascii=False, sort_keys=True),
        "parse_ok": parse_ok,
        "issue_count": len(issues),
        "issues_json": json.dumps(issues, ensure_ascii=False),
        "unsupported_claims_count": len(unsupported),
        "domain_violations_count": len(violations),
        "status": status,
        "risk_type": risk_type,
        "evidence_strength": strength,
        "review_issue_count": len(review_issue_list),
    }
'''


PARSER_OUTPUTS = {
    "agent_json": "string",
    "validation_json": "string",
    "parse_ok": "boolean",
    "issue_count": "number",
    "issues_json": "string",
    "unsupported_claims_count": "number",
    "domain_violations_count": "number",
    "status": "string",
    "pattern": "string",
    "evidence_strength": "string",
    "block_ecological_interpretation": "boolean",
}

FIRST_PARSER_OUTPUTS = {
    "agent_json": "string",
    "validation_json": "string",
    "parse_ok": "boolean",
    "issue_count": "number",
    "issues_json": "string",
    "unsupported_claims_count": "number",
    "domain_violations_count": "number",
    "status": "string",
    "risk_type": "string",
    "adjudication_status": "string",
    "evidence_count": "number",
    "needs_human_review": "boolean",
}

FINAL_PARSER_OUTPUTS = {
    "agent_json": "string",
    "validation_json": "string",
    "agent_bundle_json": "string",
    "parse_ok": "boolean",
    "issue_count": "number",
    "issues_json": "string",
    "unsupported_claims_count": "number",
    "domain_violations_count": "number",
    "status": "string",
    "risk_type": "string",
    "evidence_strength": "string",
    "review_issue_count": "number",
}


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
    IDS["rag_organizer"]: "code",
    IDS["water_agent"]: "llm",
    IDS["physio_agent"]: "llm",
    IDS["sensor_agent"]: "llm",
    IDS["water_parser"]: "code",
    IDS["physio_parser"]: "code",
    IDS["sensor_parser"]: "code",
    IDS["first_adjudicator"]: "llm",
    IDS["first_parser"]: "code",
    IDS["second_trigger"]: "code",
    IDS["second_branch"]: "if-else",
    IDS["first_finalizer"]: "code",
    IDS["first_end"]: "end",
    IDS["water_reviewer"]: "llm",
    IDS["physio_reviewer"]: "llm",
    IDS["water_review_parser"]: "code",
    IDS["physio_review_parser"]: "code",
    IDS["final_adjudicator"]: "llm",
    IDS["final_parser"]: "code",
    IDS["second_finalizer"]: "code",
    IDS["second_end"]: "end",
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


def _build_gate_code() -> str:
    code = base._build_gate_code()
    helper = r'''


def build_memory_rag_query(payload, decision):
    if not isinstance(payload, dict):
        return "已审核牡蛎连续监测病例；输入结构无效"
    parts = [
        "已审核牡蛎连续监测病例相似模式",
        f"route={decision.get('analysis_route', 'unknown')}",
    ]
    water_patterns = []
    water = payload.get("water_quality", {})
    for name in CORE_WATER_FIELDS:
        statistic = water.get(name, {}) if isinstance(water, dict) else {}
        change = str(statistic.get("change_flag", "unknown"))
        robust_z = statistic.get("baseline_robust_z")
        if change != "stable" or (robust_z is not None and abs(float(robust_z)) >= 2.0):
            water_patterns.append(f"{name}:{change}")
    parts.append("water=" + (",".join(water_patterns) if water_patterns else "stable"))

    heart = payload.get("heart_rate", {})
    if isinstance(heart, dict):
        parts.append(f"heart_direction={heart.get('group_direction', 'unknown')}")
        parts.append(f"heart_abnormal_ratio={heart.get('abnormal_ratio', 0)}")

    quality = payload.get("data_quality", {})
    flags = quality.get("flags", []) if isinstance(quality, dict) else []
    parts.append("quality_flags=" + (",".join(str(item) for item in flags) if isinstance(flags, list) and flags else "none"))

    event = payload.get("event_context", {})
    if isinstance(event, dict) and bool(event.get("present")) and bool(event.get("visible_to_agents")):
        parts.append(f"visible_event={event.get('event_type', 'other')}")
    return "；".join(parts)
'''
    marker = "\ndef main(window_payload):"
    if marker not in code:
        raise ValueError("无法在入口门控代码中定位main函数。")
    code = code.replace(marker, helper + marker, 1)
    query_line = '        "adjudication_rag_query": rag_queries.get("adjudication", ""),\n'
    if query_line not in code:
        raise ValueError("无法在入口门控代码中定位RAG查询输出。")
    return code.replace(
        query_line,
        query_line + '        "memory_rag_query": build_memory_rag_query(payload, decision),\n',
        1,
    )


def _gate_outputs() -> dict[str, str]:
    return {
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
        "memory_rag_query": "string",
        "data_source": "string",
        "force_full_analysis": "boolean",
        "result_json": "string",
    }


def _rag_outputs() -> dict[str, str]:
    outputs = {
        "water_rag_context": "string",
        "physiological_rag_context": "string",
        "sensor_rag_context": "string",
        "adjudication_rag_context": "string",
        "memory_rag_context": "string",
        "water_doc_ids_json": "string",
        "physiological_doc_ids_json": "string",
        "sensor_doc_ids_json": "string",
        "adjudication_doc_ids_json": "string",
        "memory_doc_ids_json": "string",
        "rag_trace_json": "string",
    }
    for name in ("water", "physiological", "sensor", "adjudication", "memory"):
        outputs[f"{name}_hit_count"] = "number"
    return outputs


def _build_nodes() -> list[dict[str, Any]]:
    start = base._start_node()
    start["id"] = IDS["start"]
    start["position"] = {"x": 0, "y": 420}
    start["positionAbsolute"] = {"x": 0, "y": 420}

    nodes = [
        start,
        base._code_node(
            IDS["gate"],
            "DI-MAS入口门控",
            _build_gate_code(),
            [_variable(IDS["start"], "window_payload", "window_payload")],
            _gate_outputs(),
            320,
            420,
        ),
        base._if_node(IDS["full_branch"], "是否进入完整分析", IDS["gate"], "full_analysis_required", 650, 420),
        base._end_node(IDS["quick_end"], "快速路径输出", IDS["gate"], 980, 980),
        _retrieval_node(IDS["water_rag"], "水质知识检索", base.DATASET_IDS["water"], "water_rag_query", 980, 0),
        _retrieval_node(IDS["physio_rag"], "生理知识检索", base.DATASET_IDS["physiological"], "physiological_rag_query", 980, 180),
        _retrieval_node(IDS["sensor_rag"], "传感器知识检索", base.DATASET_IDS["sensor"], "sensor_rag_query", 980, 360),
        _retrieval_node(IDS["adjudication_rag"], "仲裁规则检索", base.DATASET_IDS["adjudication"], "adjudication_rag_query", 980, 540, 6),
        _retrieval_node(IDS["memory_rag"], "已审核病例检索", base.DATASET_IDS["verified_memory"], "memory_rag_query", 980, 720, 3),
        base._code_node(
            IDS["rag_organizer"],
            "RAG上下文整理器",
            RAG_ORGANIZER_CODE,
            [
                _variable(IDS["water_rag"], "result", "water_retrieval", "array[object]"),
                _variable(IDS["physio_rag"], "result", "physiological_retrieval", "array[object]"),
                _variable(IDS["sensor_rag"], "result", "sensor_retrieval", "array[object]"),
                _variable(IDS["adjudication_rag"], "result", "adjudication_retrieval", "array[object]"),
                _variable(IDS["memory_rag"], "result", "memory_retrieval", "array[object]"),
            ],
            _rag_outputs(),
            1320,
            360,
        ),
        base._llm_node(
            IDS["water_agent"],
            "水质背景智能体",
            base.WATER_AGENT_PROMPT,
            f"[水质窗口上下文]\n{{{{#{IDS['gate']}.water_context#}}}}\n\n[整理后的水质专家知识]\n{{{{#{IDS['rag_organizer']}.water_rag_context#}}}}\n\n只依据以上内容完成水质初审。",
            1660,
            40,
        ),
        base._llm_node(
            IDS["physio_agent"],
            "生理证据智能体",
            base.PHYSIO_AGENT_PROMPT,
            f"[生理窗口上下文]\n{{{{#{IDS['gate']}.physiological_context#}}}}\n\n[整理后的生理专家知识]\n{{{{#{IDS['rag_organizer']}.physiological_rag_context#}}}}\n\n只依据以上内容完成生理初审。",
            1660,
            340,
        ),
        base._llm_node(
            IDS["sensor_agent"],
            "传感器可信性智能体",
            base.SENSOR_AGENT_PROMPT,
            f"[传感器质量上下文]\n{{{{#{IDS['gate']}.sensor_context#}}}}\n\n[整理后的传感器专家知识]\n{{{{#{IDS['rag_organizer']}.sensor_rag_context#}}}}\n\n只依据以上内容完成可信性初审。",
            1660,
            640,
        ),
        base._code_node(
            IDS["water_parser"],
            "解析水质背景JSON",
            _build_parser_code("water"),
            [_variable(IDS["water_agent"], "text", "llm_output")],
            PARSER_OUTPUTS,
            2000,
            40,
        ),
        base._code_node(
            IDS["physio_parser"],
            "解析生理证据JSON",
            _build_parser_code("physiological"),
            [_variable(IDS["physio_agent"], "text", "llm_output")],
            PARSER_OUTPUTS,
            2000,
            340,
        ),
        base._code_node(
            IDS["sensor_parser"],
            "解析传感器可信性JSON",
            _build_parser_code("sensor"),
            [_variable(IDS["sensor_agent"], "text", "llm_output")],
            PARSER_OUTPUTS,
            2000,
            640,
        ),
        base._llm_node(
            IDS["first_adjudicator"],
            "首轮跨域仲裁智能体",
            v11.FIRST_ADJUDICATOR_PROMPT,
            f"[确定性入口与事件可见性]\n{{{{#{IDS['gate']}.adjudication_context#}}}}\n\n[水质初审结构化结果]\n{{{{#{IDS['water_parser']}.agent_json#}}}}\n\n[生理初审结构化结果]\n{{{{#{IDS['physio_parser']}.agent_json#}}}}\n\n[传感器初审结构化结果]\n{{{{#{IDS['sensor_parser']}.agent_json#}}}}\n\n[整理后的仲裁规则知识]\n{{{{#{IDS['rag_organizer']}.adjudication_rag_context#}}}}\n\n[整理后的冻结病例]\n{{{{#{IDS['rag_organizer']}.memory_rag_context#}}}}\n\n完成首轮跨域仲裁。",
            2350,
            340,
            2300,
        ),
        base._code_node(
            IDS["first_parser"],
            "解析首轮仲裁JSON",
            FIRST_ADJUDICATOR_PARSER_CODE,
            [_variable(IDS["first_adjudicator"], "text", "llm_output")],
            FIRST_PARSER_OUTPUTS,
            2690,
            340,
        ),
        base._code_node(
            IDS["second_trigger"],
            "二审触发判定",
            SECOND_TRIGGER_CODE,
            [
                _variable(IDS["first_parser"], "agent_json", "first_json"),
                _variable(IDS["first_parser"], "validation_json", "first_validation_json"),
                _variable(IDS["water_parser"], "agent_json", "water_json"),
                _variable(IDS["water_parser"], "validation_json", "water_validation_json"),
                _variable(IDS["physio_parser"], "agent_json", "physiological_json"),
                _variable(IDS["physio_parser"], "validation_json", "physiological_validation_json"),
                _variable(IDS["sensor_parser"], "agent_json", "sensor_json"),
                _variable(IDS["sensor_parser"], "validation_json", "sensor_validation_json"),
                _variable(IDS["rag_organizer"], "rag_trace_json", "rag_trace_json"),
            ],
            {
                "should_second_pass": "boolean",
                "second_pass_reasons_json": "string",
                "first_agent_bundle_json": "string",
                "water_review_brief_json": "string",
                "physiological_review_brief_json": "string",
            },
            3030,
            340,
        ),
        base._if_node(IDS["second_branch"], "是否进入双领域二审", IDS["second_trigger"], "should_second_pass", 3370, 340),
        base._code_node(
            IDS["first_finalizer"],
            "首轮终审输出",
            base._build_finalizer_code("FIRST_PASS_FINAL", 4),
            _finalizer_variables(IDS["second_trigger"], "first_agent_bundle_json", IDS["first_parser"], "agent_json"),
            {name: "string" for name in base.VISIBLE_OUTPUTS},
            3710,
            40,
        ),
        base._end_node(IDS["first_end"], "首轮结果输出", IDS["first_finalizer"], 4390, 20),
        base._llm_node(
            IDS["water_reviewer"],
            "水质二审智能体",
            v11.WATER_REVIEW_PROMPT,
            f"[水质窗口上下文]\n{{{{#{IDS['gate']}.water_context#}}}}\n\n[水质二审受限简报]\n{{{{#{IDS['second_trigger']}.water_review_brief_json#}}}}\n\n[整理后的水质专家知识]\n{{{{#{IDS['rag_organizer']}.water_rag_context#}}}}\n\n独立完成水质二审。",
            3710,
            390,
            1900,
        ),
        base._llm_node(
            IDS["physio_reviewer"],
            "生理二审智能体",
            v11.PHYSIO_REVIEW_PROMPT,
            f"[生理窗口上下文]\n{{{{#{IDS['gate']}.physiological_context#}}}}\n\n[生理二审受限简报]\n{{{{#{IDS['second_trigger']}.physiological_review_brief_json#}}}}\n\n[整理后的生理专家知识]\n{{{{#{IDS['rag_organizer']}.physiological_rag_context#}}}}\n\n独立完成生理二审。",
            3710,
            720,
            1900,
        ),
        base._code_node(
            IDS["water_review_parser"],
            "解析水质二审JSON",
            _build_parser_code("water_review"),
            [_variable(IDS["water_reviewer"], "text", "llm_output")],
            PARSER_OUTPUTS,
            4050,
            390,
        ),
        base._code_node(
            IDS["physio_review_parser"],
            "解析生理二审JSON",
            _build_parser_code("physiological_review"),
            [_variable(IDS["physio_reviewer"], "text", "llm_output")],
            PARSER_OUTPUTS,
            4050,
            720,
        ),
        base._llm_node(
            IDS["final_adjudicator"],
            "最终仲裁智能体",
            v11.FINAL_ADJUDICATOR_PROMPT,
            f"[确定性入口与事件可见性]\n{{{{#{IDS['gate']}.adjudication_context#}}}}\n\n[首轮仲裁结构化结果]\n{{{{#{IDS['first_parser']}.agent_json#}}}}\n\n[传感器可信性结构化结果]\n{{{{#{IDS['sensor_parser']}.agent_json#}}}}\n\n[水质二审结构化结果]\n{{{{#{IDS['water_review_parser']}.agent_json#}}}}\n\n[生理二审结构化结果]\n{{{{#{IDS['physio_review_parser']}.agent_json#}}}}\n\n[整理后的仲裁规则知识]\n{{{{#{IDS['rag_organizer']}.adjudication_rag_context#}}}}\n\n[整理后的冻结病例]\n{{{{#{IDS['rag_organizer']}.memory_rag_context#}}}}\n\n完成最终跨域仲裁。",
            4390,
            550,
            2300,
        ),
        base._code_node(
            IDS["final_parser"],
            "解析最终仲裁JSON",
            FINAL_ADJUDICATOR_PARSER_CODE,
            [
                _variable(IDS["final_adjudicator"], "text", "llm_output"),
                _variable(IDS["second_trigger"], "first_agent_bundle_json", "first_agent_bundle_json"),
                _variable(IDS["water_review_parser"], "agent_json", "water_review_json"),
                _variable(IDS["water_review_parser"], "validation_json", "water_validation_json"),
                _variable(IDS["physio_review_parser"], "agent_json", "physiological_review_json"),
                _variable(IDS["physio_review_parser"], "validation_json", "physiological_validation_json"),
            ],
            FINAL_PARSER_OUTPUTS,
            4730,
            550,
        ),
        base._code_node(
            IDS["second_finalizer"],
            "二审终审输出",
            v11._build_second_finalizer_code(),
            _finalizer_variables(IDS["final_parser"], "agent_bundle_json", IDS["final_parser"], "agent_json"),
            {name: "string" for name in base.VISIBLE_OUTPUTS},
            5070,
            550,
        ),
        base._end_node(IDS["second_end"], "二审结果输出", IDS["second_finalizer"], 5410, 500),
    ]
    return nodes


def _build_edges() -> list[dict[str, Any]]:
    edges = [
        _edge(IDS["start"], IDS["gate"]),
        _edge(IDS["gate"], IDS["full_branch"]),
        _edge(IDS["full_branch"], IDS["quick_end"], "false"),
    ]
    for key in ("water_rag", "physio_rag", "sensor_rag", "adjudication_rag", "memory_rag"):
        edges.append(_edge(IDS["full_branch"], IDS[key], "true"))
        edges.append(_edge(IDS[key], IDS["rag_organizer"]))
    edges.extend(
        [
            _edge(IDS["rag_organizer"], IDS["water_agent"]),
            _edge(IDS["rag_organizer"], IDS["physio_agent"]),
            _edge(IDS["rag_organizer"], IDS["sensor_agent"]),
            _edge(IDS["water_agent"], IDS["water_parser"]),
            _edge(IDS["physio_agent"], IDS["physio_parser"]),
            _edge(IDS["sensor_agent"], IDS["sensor_parser"]),
            _edge(IDS["water_parser"], IDS["first_adjudicator"]),
            _edge(IDS["physio_parser"], IDS["first_adjudicator"]),
            _edge(IDS["sensor_parser"], IDS["first_adjudicator"]),
            _edge(IDS["first_adjudicator"], IDS["first_parser"]),
            _edge(IDS["first_parser"], IDS["second_trigger"]),
            _edge(IDS["second_trigger"], IDS["second_branch"]),
            _edge(IDS["second_branch"], IDS["first_finalizer"], "false"),
            _edge(IDS["first_finalizer"], IDS["first_end"]),
            _edge(IDS["second_branch"], IDS["water_reviewer"], "true"),
            _edge(IDS["second_branch"], IDS["physio_reviewer"], "true"),
            _edge(IDS["water_reviewer"], IDS["water_review_parser"]),
            _edge(IDS["physio_reviewer"], IDS["physio_review_parser"]),
            _edge(IDS["water_review_parser"], IDS["final_adjudicator"]),
            _edge(IDS["physio_review_parser"], IDS["final_adjudicator"]),
            _edge(IDS["final_adjudicator"], IDS["final_parser"]),
            _edge(IDS["final_parser"], IDS["second_finalizer"]),
            _edge(IDS["second_finalizer"], IDS["second_end"]),
        ]
    )
    return edges


def build_workflow() -> dict[str, Any]:
    workflow = base.build_workflow()
    workflow["app"]["name"] = "DI-MAS-B6-v1.2-audited-full-chain"
    workflow["app"]["description"] = "单缸含DO与8只个体心率的连续监测工作流，保留RAG整理、七个独立JSON解析节点和双领域二审。"
    workflow["workflow"]["graph"] = {
        "edges": _build_edges(),
        "nodes": _build_nodes(),
        "viewport": {"x": -40, "y": 60, "zoom": 0.48},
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
