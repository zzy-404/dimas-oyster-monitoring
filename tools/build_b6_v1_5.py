from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import yaml

try:
    from tools import build_b6_v1 as base
    from tools import build_b6_v1_2 as v12
    from tools import build_b6_v1_4 as v14
except ModuleNotFoundError:
    import build_b6_v1 as base
    import build_b6_v1_2 as v12
    import build_b6_v1_4 as v14


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESTINATION = (
    ROOT
    / "基线模型和消融模型"
    / "最终版"
    / "DI-MAS-B6-v1.5-dynamic-adjudication-rag.yml"
)

# 当前 Dify 工作区中已重构知识库的真实 UUID。旧版导出令牌在 Dify 1.16
# 中无法恢复，会残留为不可见的失效知识库并迫使召回设置退回 Rerank 模式。
DATASET_IDS = {
    "water": "16f0f991-7772-47c7-ade7-aefa7f4b44bd",
    "physiological": "31a5bf6b-ac35-4e67-913c-abe2aef5eabd",
    "sensor": "ca137754-38c6-4ad0-bf37-a7dad013d2fd",
    "adjudication": "5f208d0c-1167-4519-bf04-b4aeda0a8320",
    "verified_memory": "2a7077d0-ab72-440d-bb3c-541ddcfda546",
    "pending_memory": "2526c12f-ae87-4a14-92b0-4c65972a932c",
}

LANGUAGE_REQUIREMENT = (
    "所有自由文本字段必须使用简体中文；字段名、枚举值、单位和必要的技术缩写除外。"
)

SINGLE_DOMAIN_CONFLICT_RULE = (
    "重要仲裁规则：水质领域可靠异常而生理领域正常，或生理领域可靠异常而水质领域正常，"
    "属于可独立成立的单领域异常，不构成water_physio冲突。不得仅因另一领域没有同步响应或"
    "当前已测变量不能解释该异常而触发二审或人工复核；只能保留原因未定，不得建立跨域因果。"
)

IDS = dict(v14.IDS)
IDS.update(
    {
        "first_adjudication_query_builder": "2500000000001",
        "first_adjudication_rag_organizer": "2500000000002",
        "second_adjudication_query_builder": "2500000000003",
        "second_adjudication_rag": "2500000000004",
        "second_adjudication_rag_organizer": "2500000000005",
    }
)

NODE_TYPES = dict(v14.NODE_TYPES)
NODE_TYPES.update(
    {
        IDS["first_adjudication_query_builder"]: "code",
        IDS["first_adjudication_rag_organizer"]: "code",
        IDS["second_adjudication_query_builder"]: "code",
        IDS["second_adjudication_rag"]: "knowledge-retrieval",
        IDS["second_adjudication_rag_organizer"]: "code",
    }
)


FIRST_ADJUDICATION_QUERY_CODE = r'''
import json


MAX_QUERY_LENGTH = 200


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


def add_component(components, value):
    value = str(value or "").strip(" ；")
    if value and value not in components:
        components.append(value)


def fit_components(components):
    fitted = []
    used = 0
    for component in components:
        separator = 1 if fitted else 0
        available = MAX_QUERY_LENGTH - used - separator
        if available <= 0:
            break
        candidate = component[:available]
        if candidate and candidate not in fitted:
            fitted.append(candidate)
            used += separator + len(candidate)
        if len(candidate) < len(component):
            break
    return fitted


def add_reason_terms(components, reasons):
    for raw in reasons:
        reason = str(raw).lower()
        if reason.startswith("temperature_c:"):
            add_component(components, "水温变化")
        elif reason.startswith("salinity_ppt:"):
            add_component(components, "盐度变化")
        elif reason.startswith("ph:"):
            add_component(components, "pH变化")
        elif reason.startswith("dissolved_oxygen_mg_l:"):
            add_component(components, "溶解氧变化")
        elif reason.startswith("heart_rate:abnormal_ratio"):
            add_component(components, "心率群体异常")
        elif "valid_oysters_below_minimum" in reason or "low_quality_channels" in reason:
            add_component(components, "心率有效个体与信号质量")
        elif "spike" in reason:
            add_component(components, "传感器突跳")
        elif "stuck" in reason:
            add_component(components, "传感器卡死")
        elif "gross_range" in reason:
            add_component(components, "物理范围异常")
        elif reason.startswith("data_quality:"):
            add_component(components, "数据质量异常")
        elif reason == "context:visible_event":
            add_component(components, "可见事件与观测一致性")
        elif reason == "control:force_full_analysis":
            add_component(components, "强制全链分析的证据充分性")


def add_pattern_terms(components, water, physiological, sensor):
    water_map = {
        "temperature_shift": "水温变化",
        "salinity_shift": "盐度变化",
        "ph_shift": "pH变化",
        "do_shift": "溶解氧变化",
        "compound": "复合水质变化",
        "unknown": "水质证据不足",
    }
    physio_map = {
        "group_elevated": "群体心率升高",
        "group_depressed": "群体心率降低",
        "mixed": "心率群体响应不一致",
        "insufficient_valid_individuals": "心率有效个体不足",
        "unknown": "生理证据不足",
    }
    sensor_map = {
        "missing": "数据缺失",
        "spike": "传感器突跳",
        "stuck": "传感器卡死",
        "drift": "传感器漂移",
        "gross_range": "物理范围异常",
        "cross_sensor_inconsistency": "跨传感器一致性冲突",
        "heart_rate_signal_quality": "心率信号质量不足",
        "multiple": "多通道质量异常",
        "unknown": "传感器证据不足",
    }
    if str(water.get("status", "normal")) != "normal":
        add_component(components, water_map.get(str(water.get("pattern", "unknown")), "水质证据复核"))
    if str(physiological.get("status", "normal")) != "normal":
        add_component(components, physio_map.get(str(physiological.get("pattern", "unknown")), "生理证据复核"))
    if str(sensor.get("status", "reliable")) != "reliable":
        add_component(components, sensor_map.get(str(sensor.get("pattern", "unknown")), "传感器可信性复核"))


def add_quality_terms(components, sensor_context):
    data_quality = sensor_context.get("data_quality", {})
    flags = data_quality.get("flags", []) if isinstance(data_quality, dict) else []
    for raw in flags if isinstance(flags, list) else []:
        flag = str(raw).lower()
        if "clock" in flag or "late" in flag:
            add_component(components, "时间戳对齐与迟到记录")
        elif "duplicate" in flag:
            add_component(components, "重复记录")
        elif "missing" in flag:
            add_component(components, "数据缺失")
        elif "drift" in flag:
            add_component(components, "传感器漂移")
        else:
            add_component(components, "数据质量异常")


def add_visible_event(components, adjudication_context):
    if not bool(adjudication_context.get("event_context_used", False)):
        return
    add_component(components, "可见事件与观测一致性")
    event = adjudication_context.get("registered_event_context", {})
    event_type = str(event.get("event_type", "other")) if isinstance(event, dict) else "other"
    event_map = {
        "freshwater_addition": "模拟暴雨或淡水加入事件",
        "water_exchange": "换水事件",
        "feeding": "投喂事件",
        "equipment_adjustment": "设备调节事件",
        "maintenance": "维护事件",
    }
    add_component(components, event_map.get(event_type, "已登记可见事件"))


def main(
    analysis_route,
    trigger_reasons_json,
    adjudication_context,
    sensor_context,
    water_json,
    physiological_json,
    sensor_json,
):
    water = parse_object(water_json)
    physiological = parse_object(physiological_json)
    sensor = parse_object(sensor_json)
    adjudication = parse_object(adjudication_context)
    sensor_input = parse_object(sensor_context)
    reasons = parse_list(trigger_reasons_json)

    components = []
    add_component(components, "牡蛎连续监测仲裁规则")
    add_component(components, "领域隔离与证据优先级")
    route_map = {
        "FULL_ANALYSIS_WATER": "水质异常证据分级",
        "FULL_ANALYSIS_PHYSIO": "生理偏离证据分级",
        "FULL_ANALYSIS_SENSOR": "传感器质量门控",
        "FULL_ANALYSIS_COMBINED": "水质与心率跨域一致性",
        "FULL_ANALYSIS_EVENT": "可见事件与观测一致性",
        "FULL_ANALYSIS_FORCED": "强制全链分析的证据充分性",
    }
    add_component(components, route_map.get(str(analysis_route), "证据不足与保守裁决"))
    add_reason_terms(components, reasons)
    add_pattern_terms(components, water, physiological, sensor)
    add_quality_terms(components, sensor_input)
    if bool(sensor.get("block_ecological_interpretation", False)):
        add_component(components, "传感器质量门控")
        add_component(components, "生态解释阻断")
        add_component(components, "人工复核升级")
    add_visible_event(components, adjudication)

    components = fit_components(components)
    query = "；".join(components)
    return {
        "query": query,
        "query_components_json": json.dumps(components, ensure_ascii=False),
        "query_length": len(query),
    }
'''


SECOND_ADJUDICATION_QUERY_CODE = r'''
import json


MAX_QUERY_LENGTH = 200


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


def add_component(components, value):
    value = str(value or "").strip(" ；")
    if value and value not in components:
        components.append(value)


def fit_components(components):
    fitted = []
    used = 0
    for component in components:
        separator = 1 if fitted else 0
        available = MAX_QUERY_LENGTH - used - separator
        if available <= 0:
            break
        candidate = component[:available]
        if candidate and candidate not in fitted:
            fitted.append(candidate)
            used += separator + len(candidate)
        if len(candidate) < len(component):
            break
    return fitted


def main(first_json, second_pass_reasons_json, sensor_json):
    first = parse_object(first_json)
    sensor = parse_object(sensor_json)
    reasons = parse_list(second_pass_reasons_json)
    conflicts = first.get("conflicts_detected", [])
    if not isinstance(conflicts, list):
        conflicts = []

    components = []
    add_component(components, "牡蛎连续监测二审仲裁规则")
    conflict_map = {
        "sensor_plausibility": "传感器可信性冲突",
        "water_physio": "水质与心率跨域冲突",
        "event_water": "可见事件与水质观测不一致",
        "knowledge_conflict": "专家知识与当前观测冲突",
        "memory_conflict": "已审核病例与当前证据冲突",
    }
    conflict_support = {
        "sensor_plausibility": ("传感器质量门控", "生态解释阻断"),
        "water_physio": ("响应延迟", "相关不等于因果"),
        "event_water": ("事件标签不能替代传感器证据",),
        "knowledge_conflict": ("当前观测证据优先",),
        "memory_conflict": ("当前窗口证据优先",),
    }
    for item in conflicts:
        if not isinstance(item, dict):
            continue
        conflict_type = str(item.get("conflict_type", "unknown"))
        add_component(components, conflict_map.get(conflict_type, "未分类冲突与保守裁决"))
        for term in conflict_support.get(conflict_type, ("人工复核升级",)):
            add_component(components, term)

    for raw in reasons:
        reason = str(raw).lower()
        if "parse_failed" in reason:
            add_component(components, "JSON解析失败与保守裁决")
        elif "unsupported_claim" in reason:
            add_component(components, "无依据结论")
        elif "domain_violation" in reason:
            add_component(components, "领域越界与领域隔离")
        elif "validation_issue" in reason:
            add_component(components, "结构校验失败与证据不足")
        elif "warning_without_structured_evidence" in reason:
            add_component(components, "预警缺少结构化证据")
        elif "sensor_block_conflicts" in reason:
            add_component(components, "传感器阻断与首轮结论冲突")
        elif "requests_review" in reason:
            add_component(components, "人工复核升级")
        elif "adjudication_status:uncertain" in reason:
            add_component(components, "不确定结论与证据不足")
        elif "adjudication_status:second_pass_required" in reason:
            add_component(components, "二审冲突消解")

    if bool(sensor.get("block_ecological_interpretation", False)):
        add_component(components, "传感器质量门控")
        add_component(components, "生态解释阻断")
    if len(components) == 1:
        add_component(components, "证据不足与保守裁决")
        add_component(components, "人工复核升级")

    components = fit_components(components)
    query = "；".join(components)
    return {
        "query": query,
        "query_components_json": json.dumps(components, ensure_ascii=False),
        "query_length": len(query),
    }
'''


RAG_HELPERS_CODE = r'''
import json
import re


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


def pick_segment_id(item, content):
    for pattern in (
        r"\[SEGMENT_ID\]\s*:\s*([^\n\r]+)",
        r"SEGMENT_ID\s*:\s*([^\n\r]+)",
    ):
        match = re.search(pattern, content)
        if match:
            return match.group(1).strip()
    if item.get("segment_id") not in (None, ""):
        return str(item.get("segment_id"))
    segment = item.get("segment")
    if isinstance(segment, dict):
        for key in ("segment_id", "id"):
            if segment.get(key) not in (None, ""):
                return str(segment.get(key))
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        for key in ("segment_id", "segmentId"):
            if metadata.get(key) not in (None, ""):
                return str(metadata.get(key))
    return ""


def pick_document_id(item):
    for key in ("document_id", "doc_id", "source_id"):
        if item.get(key) not in (None, ""):
            return str(item.get(key))
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        for key in ("document_id", "doc_id", "source_id"):
            if metadata.get(key) not in (None, ""):
                return str(metadata.get(key))
    return ""


def pick_score(item):
    for container in (item, item.get("metadata", {})):
        if not isinstance(container, dict):
            continue
        for key in ("score", "relevance_score", "similarity", "rerank_score"):
            value = container.get(key)
            if value is not None:
                try:
                    return float(value)
                except Exception:
                    return str(value)
    return None


def parse_components(value, query):
    if isinstance(value, list):
        return [str(item) for item in value]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [str(item) for item in parsed]
        except Exception:
            pass
    return [part for part in str(query or "").split("；") if part]


def organize(value, title, stage, query, query_components_json, max_items, max_chars, include_case_header=False):
    items = parse_retrieval(value)
    blocks = []
    segment_ids = []
    document_ids = []
    scores = []
    unresolved_segment_count = 0
    for index, item in enumerate(items[:max_items]):
        content = pick_content(item)[:max_chars]
        segment_id = pick_segment_id(item, content)
        document_id = pick_document_id(item)
        score = pick_score(item)
        if segment_id:
            segment_ids.append(segment_id)
        else:
            unresolved_segment_count += 1
        if document_id:
            document_ids.append(document_id)
        scores.append(score)
        lines = [
            f"[{stage}_{index}]",
            f"segment_id={segment_id or 'UNAVAILABLE'}",
            f"document_id={document_id or 'UNAVAILABLE'}",
            f"score={score if score is not None else ''}",
        ]
        if include_case_header:
            case_fields = {}
            for key in ("CASE_ID", "RUN_ID", "SCENARIO_ID", "ADJUDICATION_ROUND", "RISK_LEVEL", "RISK_TYPE", "SENSOR_STATUS", "MEMORY_STATUS"):
                match = re.search(rf"{key}:\s*([^\n\r]+)", content)
                if match:
                    case_fields[key] = match.group(1).strip()
            if case_fields:
                lines.append("case_header=" + json.dumps(case_fields, ensure_ascii=False, sort_keys=True))
        lines.append("content=" + content)
        blocks.append("\n".join(lines))
    if not blocks:
        blocks.append("NO_RETRIEVAL_RESULT")
    context = f"{title}_START\n\n" + "\n\n".join(blocks) + f"\n\n{title}_END"
    trace = {
        "stage": stage,
        "query": str(query or ""),
        "query_components": parse_components(query_components_json, query),
        "hit_count": len(items),
        "included_count": min(len(items), max_items),
        "segment_ids": segment_ids,
        "document_ids": document_ids,
        "scores": scores,
        "unresolved_segment_count": unresolved_segment_count,
    }
    return context, segment_ids, trace
'''


DOMAIN_RAG_ORGANIZER_CODE = RAG_HELPERS_CODE + r'''


def main(
    water_retrieval,
    physiological_retrieval,
    sensor_retrieval,
    memory_retrieval,
    water_query,
    physiological_query,
    sensor_query,
    memory_query,
):
    source_config = {
        "water": (water_retrieval, "WATER_RAG_CONTEXT", water_query, 5, 1200, False),
        "physiological": (physiological_retrieval, "PHYSIOLOGICAL_RAG_CONTEXT", physiological_query, 4, 1200, False),
        "sensor": (sensor_retrieval, "SENSOR_RAG_CONTEXT", sensor_query, 4, 1200, False),
        "verified_memory": (memory_retrieval, "VERIFIED_MEMORY_RAG_CONTEXT", memory_query, 3, 1500, True),
    }
    contexts = {}
    segment_ids = {}
    trace = {}
    for stage, (retrieval, title, query, max_items, max_chars, include_case_header) in source_config.items():
        contexts[stage], segment_ids[stage], trace[stage] = organize(
            retrieval,
            title,
            stage,
            query,
            json.dumps([part for part in str(query or "").split("；") if part], ensure_ascii=False),
            max_items,
            max_chars,
            include_case_header,
        )
    return {
        "water_rag_context": contexts["water"],
        "physiological_rag_context": contexts["physiological"],
        "sensor_rag_context": contexts["sensor"],
        "memory_rag_context": contexts["verified_memory"],
        "water_segment_ids_json": json.dumps(segment_ids["water"], ensure_ascii=False),
        "physiological_segment_ids_json": json.dumps(segment_ids["physiological"], ensure_ascii=False),
        "sensor_segment_ids_json": json.dumps(segment_ids["sensor"], ensure_ascii=False),
        "memory_segment_ids_json": json.dumps(segment_ids["verified_memory"], ensure_ascii=False),
        "water_hit_count": trace["water"]["hit_count"],
        "physiological_hit_count": trace["physiological"]["hit_count"],
        "sensor_hit_count": trace["sensor"]["hit_count"],
        "memory_hit_count": trace["verified_memory"]["hit_count"],
        "rag_trace_json": json.dumps(trace, ensure_ascii=False, sort_keys=True),
    }
'''


def _single_rag_organizer_code(stage: str, title: str) -> str:
    return RAG_HELPERS_CODE + f'''


def main(retrieval, query, query_components_json):
    context, segment_ids, trace = organize(
        retrieval,
        {json.dumps(title, ensure_ascii=False)},
        {json.dumps(stage, ensure_ascii=False)},
        query,
        query_components_json,
        6,
        1400,
        False,
    )
    return {{
        "rag_context": context,
        "segment_ids_json": json.dumps(segment_ids, ensure_ascii=False),
        "hit_count": trace["hit_count"],
        "included_count": trace["included_count"],
        "rag_trace_json": json.dumps(trace, ensure_ascii=False, sort_keys=True),
    }}
'''


FIRST_ADJUDICATION_RAG_ORGANIZER_CODE = _single_rag_organizer_code(
    "first_adjudication", "FIRST_ADJUDICATION_RAG_CONTEXT"
)
SECOND_ADJUDICATION_RAG_ORGANIZER_CODE = _single_rag_organizer_code(
    "second_adjudication", "SECOND_ADJUDICATION_RAG_CONTEXT"
)


LEGACY_PARSE_OBJECT_CODE = '''def parse_object(value):
    if isinstance(value, dict):
        return value, True
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return (parsed, True) if isinstance(parsed, dict) else ({}, False)
        except Exception:
            return {}, False
    return {}, False
'''


ROBUST_PARSE_OBJECT_CODE = '''def parse_object(value):
    if isinstance(value, dict):
        return value, True
    if isinstance(value, str):
        text = value.strip().lstrip("\\ufeff")
        decoder = json.JSONDecoder()
        for start, character in enumerate(text):
            if character != "{":
                continue
            try:
                parsed, _ = decoder.raw_decode(text[start:])
            except Exception:
                continue
            if isinstance(parsed, dict):
                return parsed, True
    return {}, False
'''


def _with_robust_json_parser(code: str) -> str:
    if LEGACY_PARSE_OBJECT_CODE not in code:
        raise ValueError("无法定位旧版JSON对象解析函数。")
    return code.replace(LEGACY_PARSE_OBJECT_CODE, ROBUST_PARSE_OBJECT_CODE, 1)


def _allow_water_quality_robust_z(code: str) -> str:
    old = '"forbidden": ["heart_rate", "bpm", "robust_z", '
    if old not in code:
        raise ValueError("无法定位水质解析器的领域隔离规则。")
    return code.replace(old, '"forbidden": ["heart_rate", "bpm", ')


def _build_second_trigger_code() -> str:
    code = v12.SECOND_TRIGGER_CODE
    signature = "    rag_trace_json,\n):"
    if signature not in code:
        raise ValueError("无法定位二审触发代码的RAG参数。")
    code = code.replace(
        signature,
        "    domain_rag_trace_json,\n"
        "    first_adjudication_rag_trace_json,\n"
        "):",
        1,
    )
    marker = "    first_bundle = {\n"
    if marker not in code:
        raise ValueError("无法定位二审触发代码的首轮证据包。")
    merge = (
        "    domain_rag_trace = parse_object(domain_rag_trace_json)\n"
        "    first_adjudication_trace = parse_object(first_adjudication_rag_trace_json)\n"
        "    merged_rag_trace = dict(domain_rag_trace)\n"
        "    merged_rag_trace[\"first_adjudication\"] = first_adjudication_trace\n\n"
    )
    code = code.replace(marker, merge + marker, 1)
    code = code.replace(
        '        "rag_trace": parse_object(rag_trace_json),',
        '        "rag_trace": merged_rag_trace,',
        1,
    )
    old_conflict_block = '''    conflicts = first.get("conflicts_detected", [])
    if isinstance(conflicts, list) and conflicts:
        reasons.append("first_conflict_present")
'''
    new_conflict_block = '''    conflicts = first.get("conflicts_detected", [])
    if not isinstance(conflicts, list):
        conflicts = []
    water_status = str(water.get("status", "uncertain"))
    physiological_status = str(physiological.get("status", "uncertain"))
    sensor_blocks_for_conflict = bool(sensor.get("block_ecological_interpretation", True))
    clean_single_domain_nonresponse = (
        not sensor_blocks_for_conflict
        and (
            (water_status in {"watch", "warning"} and physiological_status == "normal")
            or (physiological_status in {"watch", "warning"} and water_status == "normal")
        )
    )
    material_conflicts = []
    for item in conflicts:
        if not isinstance(item, dict):
            continue
        if (
            str(item.get("conflict_type", "unknown")) == "water_physio"
            and clean_single_domain_nonresponse
        ):
            continue
        material_conflicts.append(item)
    conflicts = material_conflicts
    if conflicts:
        reasons.append("first_conflict_present")
    all_validations_clean = all(
        not validation_reasons(prefix, validation)
        for prefix, validation in validations.items()
    )
    if clean_single_domain_nonresponse and not conflicts and all_validations_clean:
        reasons = [
            reason
            for reason in reasons
            if reason
            not in {
                "adjudication_status:second_pass_required",
                "adjudication_status:uncertain",
                "first_adjudicator_requests_review",
            }
        ]
'''
    if old_conflict_block not in code:
        raise ValueError("无法定位二审触发器的冲突判定代码。")
    code = code.replace(old_conflict_block, new_conflict_block, 1)
    return code


def _harden_finalizer_code(code: str) -> str:
    old_text_normalization = '''    summary = str(final_source.get("summary", "当前证据不足，无法形成稳定结论。"))
    action = str(final_source.get("action", "人工复核原始数据和设备状态。"))
'''
    new_text_normalization = '''    summary = str(final_source.get("summary", "")).strip()
    if not summary:
        summary = "当前窗口已完成分析，但模型未提供有效摘要。"
    action = str(final_source.get("action", "")).strip()
    if not action:
        action_defaults = {
            "normal": "保持常规监测。",
            "watch": "继续监测后续窗口，并核对相关传感器与个体趋势。",
            "warning": "复核当前窗口原始数据，并加强后续连续监测。",
            "sensor_check": "优先检查对应探头或心率通道，再解释养殖风险。",
            "uncertain": "人工复核原始数据、设备状态和相关事件记录。",
        }
        action = action_defaults.get(status, "人工复核原始数据和设备状态。")
'''
    if old_text_normalization not in code:
        raise ValueError("无法定位终审输出的摘要与动作标准化代码。")
    code = code.replace(old_text_normalization, new_text_normalization, 1)

    trigger_marker = '''    trigger_reasons = parse_list(trigger_reasons_json)
'''
    safety_floor = '''    sensor_trigger_tokens = (
        "data_quality:",
        ":quality_poor",
        ":quality_missing",
        ":spike",
        ":stuck",
        ":gross_range",
        "heart_rate:valid_oysters_below_minimum",
        "heart_rate:multiple_low_quality_channels",
    )
    sensor_gate_triggered = any(
        any(token in str(reason) for token in sensor_trigger_tokens)
        for reason in trigger_reasons
    )
    if sensor_gate_triggered:
        needs_review = True
        status = "sensor_check"
        risk_type = "sensor_anomaly"
        strength = "high"
        summary = "确定性规则检测到数据质量或物理范围异常，当前窗口不得作正常生态解释。"
        action = "优先检查对应探头、数据链路或心率通道，再解释养殖风险。"

    physiological = agent_bundle.get("physiological", {}) if isinstance(agent_bundle, dict) else {}
    sensor = agent_bundle.get("sensor", {}) if isinstance(agent_bundle, dict) else {}
    validations = agent_bundle.get("validation", {}) if isinstance(agent_bundle, dict) else {}
    physiological_validation = validations.get("physiological", {}) if isinstance(validations, dict) else {}
    sensor_validation = validations.get("sensor", {}) if isinstance(validations, dict) else {}
    review_normalization = agent_bundle.get("review_normalization", {}) if isinstance(agent_bundle, dict) else {}

    def validation_is_clean(value):
        return (
            isinstance(value, dict)
            and bool(value.get("parse_ok", False))
            and int(value.get("issue_count", 0) or 0) == 0
            and int(value.get("unsupported_claims_count", 0) or 0) == 0
            and int(value.get("domain_violations_count", 0) or 0) == 0
        )

    physiological_status = str(physiological.get("status", "uncertain"))
    standalone_physio_ready = (
        entry_route == "FULL_ANALYSIS_PHYSIO"
        and "heart_rate:abnormal_ratio" in trigger_reasons
        and not sensor_gate_triggered
        and not bool(sensor.get("block_ecological_interpretation", True))
        and physiological_status in {"watch", "warning"}
        and validation_is_clean(physiological_validation)
        and validation_is_clean(sensor_validation)
        and int(review_normalization.get("issue_count", 0) or 0) == 0
        and parse_ok
        and not unsupported
        and not violations
    )
    if standalone_physio_ready and (
        status in {"normal", "uncertain"} or risk_type == "insufficient_evidence"
    ):
        status = physiological_status
        risk_type = "physiological_deviation"
        physiological_strength = str(physiological.get("evidence_strength", "moderate"))
        strength = physiological_strength if physiological_strength in ALLOWED_STRENGTH else "moderate"
        needs_review = False
        physiological_summary = str(physiological.get("summary", "")).strip()
        summary = (
            (physiological_summary + " ") if physiological_summary else ""
        ) + "当前已测水质未见同步异常，本窗口不推断该生理偏离的具体原因。"
        action = "继续跟踪后续心率窗口，并复核个体信号质量与可能的响应时差。"
'''
    if trigger_marker not in code:
        raise ValueError("无法定位终审输出的确定性触发原因。")
    return code.replace(trigger_marker, trigger_marker + safety_floor, 1)


def _harden_llm_node(node: dict[str, Any]) -> None:
    data = node["data"]
    completion_params = data.get("model", {}).get("completion_params", {})
    completion_params["temperature"] = 0.0
    prompt_template = data.get("prompt_template", [])
    if not prompt_template:
        raise ValueError(f"大模型节点缺少提示词：{data.get('title', node['id'])}")
    system_prompt = prompt_template[0]
    system_prompt["text"] = (
        str(system_prompt.get("text", "")).rstrip()
        + "\n\n输出语言要求："
        + LANGUAGE_REQUIREMENT
    )


def _build_final_parser_code() -> str:
    code = v12.FINAL_ADJUDICATOR_PARSER_CODE
    signature = "    physiological_validation_json,\n):"
    if signature not in code:
        raise ValueError("无法定位最终仲裁解析代码的参数。")
    code = code.replace(
        signature,
        "    physiological_validation_json,\n"
        "    second_adjudication_rag_trace_json,\n"
        "):",
        1,
    )
    parse_marker = "    physiological_validation, _ = parse_object(physiological_validation_json)\n"
    if parse_marker not in code:
        raise ValueError("无法定位最终仲裁解析代码的二审校验解析。")
    code = code.replace(
        parse_marker,
        parse_marker
        + "    second_adjudication_trace, _ = parse_object(second_adjudication_rag_trace_json)\n",
        1,
    )
    bundle_marker = "    agent_bundle = dict(first_bundle)\n"
    if bundle_marker not in code:
        raise ValueError("无法定位最终仲裁解析代码的证据包。")
    merge = (
        "    merged_rag_trace = first_bundle.get(\"rag_trace\", {}) if isinstance(first_bundle, dict) else {}\n"
        "    merged_rag_trace = dict(merged_rag_trace) if isinstance(merged_rag_trace, dict) else {}\n"
        "    merged_rag_trace[\"second_adjudication\"] = second_adjudication_trace\n"
        "    first_bundle[\"rag_trace\"] = merged_rag_trace\n"
    )
    return code.replace(bundle_marker, merge + bundle_marker, 1)


SECOND_TRIGGER_WITH_RAG_CODE = _build_second_trigger_code()
FINAL_PARSER_WITH_RAG_CODE = _build_final_parser_code()


QUERY_OUTPUTS = {
    "query": "string",
    "query_components_json": "string",
    "query_length": "number",
}

SINGLE_RAG_OUTPUTS = {
    "rag_context": "string",
    "segment_ids_json": "string",
    "hit_count": "number",
    "included_count": "number",
    "rag_trace_json": "string",
}

DOMAIN_RAG_OUTPUTS = {
    "water_rag_context": "string",
    "physiological_rag_context": "string",
    "sensor_rag_context": "string",
    "memory_rag_context": "string",
    "water_segment_ids_json": "string",
    "physiological_segment_ids_json": "string",
    "sensor_segment_ids_json": "string",
    "memory_segment_ids_json": "string",
    "water_hit_count": "number",
    "physiological_hit_count": "number",
    "sensor_hit_count": "number",
    "memory_hit_count": "number",
    "rag_trace_json": "string",
}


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


def _weighted_retrieval_node(
    node_id: str,
    title: str,
    dataset_id: str,
    query_source: str,
    query_output: str,
    top_k: int,
    x: float,
    y: float,
) -> dict[str, Any]:
    data = {
        "dataset_ids": [dataset_id],
        "multiple_retrieval_config": {
            "reranking_enable": True,
            "reranking_mode": "weighted_score",
            "weights": {
                "vector_setting": {
                    "vector_weight": 0.7,
                    "embedding_provider_name": "langgenius/tongyi/tongyi",
                    "embedding_model_name": "text-embedding-v4",
                },
                "keyword_setting": {"keyword_weight": 0.3},
            },
            "score_threshold": 0.35,
            "top_k": top_k,
        },
        "query_attachment_selector": [],
        "query_variable_selector": [query_source, query_output],
        "retrieval_mode": "multiple",
        "selected": False,
        "title": title,
        "type": "knowledge-retrieval",
    }
    return base._node(node_id, data, x, y, 90)


def _replace_node(nodes: list[dict[str, Any]], replacement: dict[str, Any]) -> None:
    for index, node in enumerate(nodes):
        if node["id"] == replacement["id"]:
            nodes[index] = replacement
            return
    raise KeyError(f"找不到待替换节点：{replacement['id']}")


def _set_position(node: dict[str, Any], x: float, y: float) -> None:
    node["position"] = {"x": x, "y": y}
    node["positionAbsolute"] = {"x": x, "y": y}


def _set_user_prompt(node: dict[str, Any], text: str) -> None:
    for item in node["data"].get("prompt_template", []):
        if item.get("role") == "user":
            item["text"] = text.strip()
            return
    raise ValueError(f"节点{node['id']}缺少用户提示词。")


def _build_added_nodes() -> list[dict[str, Any]]:
    return [
        base._code_node(
            IDS["first_adjudication_query_builder"],
            "首轮仲裁查询构造器",
            FIRST_ADJUDICATION_QUERY_CODE,
            [
                _variable(IDS["gate"], "analysis_route", "analysis_route"),
                _variable(IDS["gate"], "trigger_reasons_json", "trigger_reasons_json"),
                _variable(IDS["gate"], "adjudication_context", "adjudication_context"),
                _variable(IDS["gate"], "sensor_context", "sensor_context"),
                _variable(IDS["water_parser"], "agent_json", "water_json"),
                _variable(IDS["physio_parser"], "agent_json", "physiological_json"),
                _variable(IDS["sensor_parser"], "agent_json", "sensor_json"),
            ],
            QUERY_OUTPUTS,
            2340,
            340,
        ),
        base._code_node(
            IDS["first_adjudication_rag_organizer"],
            "首轮仲裁规则整理器",
            FIRST_ADJUDICATION_RAG_ORGANIZER_CODE,
            [
                _variable(IDS["adjudication_rag"], "result", "retrieval", "array[object]"),
                _variable(IDS["first_adjudication_query_builder"], "query", "query"),
                _variable(
                    IDS["first_adjudication_query_builder"],
                    "query_components_json",
                    "query_components_json",
                ),
            ],
            SINGLE_RAG_OUTPUTS,
            3020,
            340,
        ),
        base._code_node(
            IDS["second_adjudication_query_builder"],
            "二审仲裁查询构造器",
            SECOND_ADJUDICATION_QUERY_CODE,
            [
                _variable(IDS["first_parser"], "agent_json", "first_json"),
                _variable(
                    IDS["second_trigger"],
                    "second_pass_reasons_json",
                    "second_pass_reasons_json",
                ),
                _variable(IDS["sensor_parser"], "agent_json", "sensor_json"),
            ],
            QUERY_OUTPUTS,
            4720,
            1020,
        ),
        _weighted_retrieval_node(
            IDS["second_adjudication_rag"],
            "二审专项仲裁规则检索",
            DATASET_IDS["adjudication"],
            IDS["second_adjudication_query_builder"],
            "query",
            6,
            5060,
            1020,
        ),
        base._code_node(
            IDS["second_adjudication_rag_organizer"],
            "二审仲裁规则整理器",
            SECOND_ADJUDICATION_RAG_ORGANIZER_CODE,
            [
                _variable(
                    IDS["second_adjudication_rag"],
                    "result",
                    "retrieval",
                    "array[object]",
                ),
                _variable(IDS["second_adjudication_query_builder"], "query", "query"),
                _variable(
                    IDS["second_adjudication_query_builder"],
                    "query_components_json",
                    "query_components_json",
                ),
            ],
            SINGLE_RAG_OUTPUTS,
            5400,
            1020,
        ),
    ]


def _domain_organizer_node() -> dict[str, Any]:
    return base._code_node(
        IDS["rag_organizer"],
        "领域与病例RAG整理器",
        DOMAIN_RAG_ORGANIZER_CODE,
        [
            _variable(IDS["water_rag"], "result", "water_retrieval", "array[object]"),
            _variable(
                IDS["physio_rag"], "result", "physiological_retrieval", "array[object]"
            ),
            _variable(IDS["sensor_rag"], "result", "sensor_retrieval", "array[object]"),
            _variable(IDS["memory_rag"], "result", "memory_retrieval", "array[object]"),
            _variable(IDS["gate"], "water_rag_query", "water_query"),
            _variable(IDS["gate"], "physiological_rag_query", "physiological_query"),
            _variable(IDS["gate"], "sensor_rag_query", "sensor_query"),
            _variable(IDS["gate"], "memory_rag_query", "memory_query"),
        ],
        DOMAIN_RAG_OUTPUTS,
        1320,
        300,
    )


def _second_trigger_node() -> dict[str, Any]:
    return base._code_node(
        IDS["second_trigger"],
        "二审触发判定",
        SECOND_TRIGGER_WITH_RAG_CODE,
        [
            _variable(IDS["first_parser"], "agent_json", "first_json"),
            _variable(IDS["first_parser"], "validation_json", "first_validation_json"),
            _variable(IDS["water_parser"], "agent_json", "water_json"),
            _variable(IDS["water_parser"], "validation_json", "water_validation_json"),
            _variable(IDS["physio_parser"], "agent_json", "physiological_json"),
            _variable(
                IDS["physio_parser"], "validation_json", "physiological_validation_json"
            ),
            _variable(IDS["sensor_parser"], "agent_json", "sensor_json"),
            _variable(IDS["sensor_parser"], "validation_json", "sensor_validation_json"),
            _variable(IDS["rag_organizer"], "rag_trace_json", "domain_rag_trace_json"),
            _variable(
                IDS["first_adjudication_rag_organizer"],
                "rag_trace_json",
                "first_adjudication_rag_trace_json",
            ),
        ],
        {
            "should_second_pass": "boolean",
            "second_pass_reasons_json": "string",
            "first_agent_bundle_json": "string",
            "water_review_brief_json": "string",
            "physiological_review_brief_json": "string",
        },
        4040,
        340,
    )


def _final_parser_node() -> dict[str, Any]:
    return base._code_node(
        IDS["final_parser"],
        "解析最终仲裁JSON",
        FINAL_PARSER_WITH_RAG_CODE,
        [
            _variable(IDS["final_adjudicator"], "text", "llm_output"),
            _variable(
                IDS["second_trigger"],
                "first_agent_bundle_json",
                "first_agent_bundle_json",
            ),
            _variable(IDS["water_review_parser"], "agent_json", "water_review_json"),
            _variable(
                IDS["water_review_parser"], "validation_json", "water_validation_json"
            ),
            _variable(
                IDS["physio_review_parser"],
                "agent_json",
                "physiological_review_json",
            ),
            _variable(
                IDS["physio_review_parser"],
                "validation_json",
                "physiological_validation_json",
            ),
            _variable(
                IDS["second_adjudication_rag_organizer"],
                "rag_trace_json",
                "second_adjudication_rag_trace_json",
            ),
        ],
        v12.FINAL_PARSER_OUTPUTS,
        6080,
        550,
    )


def _rewire_edges(edges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    initial_retrievals = {
        IDS["water_rag"],
        IDS["physio_rag"],
        IDS["sensor_rag"],
        IDS["adjudication_rag"],
        IDS["memory_rag"],
    }
    initial_parsers = {
        IDS["water_parser"],
        IDS["physio_parser"],
        IDS["sensor_parser"],
    }
    kept = []
    for edge in edges:
        if edge["source"] == IDS["full_branch"] and edge["target"] in initial_retrievals:
            continue
        if edge["source"] in initial_retrievals and edge["target"] == IDS["rag_organizer"]:
            continue
        if edge["source"] == IDS["rag_organizer"] and edge["target"] in {
            IDS["water_agent"], IDS["physio_agent"], IDS["sensor_agent"]
        }:
            continue
        if edge["source"] in initial_parsers and edge["target"] == IDS["first_adjudicator"]:
            continue
        kept.append(edge)

    for retrieval in (
        IDS["water_rag"],
        IDS["physio_rag"],
        IDS["sensor_rag"],
        IDS["memory_rag"],
    ):
        kept.append(_edge(IDS["full_branch"], retrieval, "true"))
        kept.append(_edge(retrieval, IDS["rag_organizer"]))
    for agent in (IDS["water_agent"], IDS["physio_agent"], IDS["sensor_agent"]):
        kept.append(_edge(IDS["rag_organizer"], agent))
    for parser in (IDS["water_parser"], IDS["physio_parser"], IDS["sensor_parser"]):
        kept.append(_edge(parser, IDS["first_adjudication_query_builder"]))
    kept.extend(
        [
            _edge(IDS["first_adjudication_query_builder"], IDS["adjudication_rag"]),
            _edge(IDS["adjudication_rag"], IDS["first_adjudication_rag_organizer"]),
            _edge(IDS["first_adjudication_rag_organizer"], IDS["first_adjudicator"]),
            _edge(IDS["second_branch"], IDS["second_adjudication_query_builder"], "true"),
            _edge(IDS["second_adjudication_query_builder"], IDS["second_adjudication_rag"]),
            _edge(IDS["second_adjudication_rag"], IDS["second_adjudication_rag_organizer"]),
            _edge(IDS["second_adjudication_rag_organizer"], IDS["final_adjudicator"]),
        ]
    )
    return kept


def _apply_layout(nodes: list[dict[str, Any]]) -> None:
    positions = {
        "start": (0, 420),
        "gate": (320, 420),
        "full_branch": (650, 420),
        "water_rag": (980, 0),
        "physio_rag": (980, 180),
        "sensor_rag": (980, 360),
        "memory_rag": (980, 540),
        "rag_organizer": (1320, 300),
        "water_agent": (1660, 40),
        "physio_agent": (1660, 340),
        "sensor_agent": (1660, 640),
        "water_parser": (2000, 40),
        "physio_parser": (2000, 340),
        "sensor_parser": (2000, 640),
        "adjudication_rag": (2680, 340),
        "first_adjudicator": (3360, 340),
        "first_parser": (3700, 340),
        "second_trigger": (4040, 340),
        "second_branch": (4380, 340),
        "first_finalizer": (4720, 40),
        "water_reviewer": (4720, 390),
        "physio_reviewer": (4720, 720),
        "water_review_parser": (5060, 390),
        "physio_review_parser": (5060, 720),
        "final_adjudicator": (5740, 550),
        "final_parser": (6080, 550),
        "second_finalizer": (6420, 550),
        "first_case_builder": (5060, 40),
        "first_memory_branch": (5400, 40),
        "first_memory_http": (5740, -120),
        "first_write_result": (6080, -120),
        "second_case_builder": (6760, 550),
        "second_memory_branch": (7100, 550),
        "second_memory_http": (7440, 430),
        "second_write_result": (7780, 430),
        "second_human_branch": (8120, 430),
        "terminal_aggregator": (8800, 1020),
        "unified_end": (9140, 1080),
    }
    for key, position in positions.items():
        node = next((item for item in nodes if item["id"] == IDS[key]), None)
        if node is not None:
            _set_position(node, *position)


def build_workflow() -> dict[str, Any]:
    workflow = copy.deepcopy(v14.build_workflow())
    workflow["app"]["name"] = "DI-MAS-B6-v1.5-dynamic-adjudication-rag"
    workflow["app"]["description"] = (
        "单缸含DO与8只个体心率的连续监测多智能体工作流；采用领域与病例检索、"
        "首轮动态仲裁检索和二审专项仲裁检索，保留双领域二审、待审病例草稿、"
        "人工升级及Dify 1.16单一输出协议。"
    )
    graph = workflow["workflow"]["graph"]
    nodes = graph["nodes"]

    retrieval_specs = {
        "water_rag": ("水质知识检索", DATASET_IDS["water"], IDS["gate"], "water_rag_query", 5, 980, 0),
        "physio_rag": ("生理知识检索", DATASET_IDS["physiological"], IDS["gate"], "physiological_rag_query", 4, 980, 180),
        "sensor_rag": ("传感器知识检索", DATASET_IDS["sensor"], IDS["gate"], "sensor_rag_query", 4, 980, 360),
        "memory_rag": ("已审核病例检索", DATASET_IDS["verified_memory"], IDS["gate"], "memory_rag_query", 3, 980, 540),
        "adjudication_rag": (
            "首轮仲裁规则检索",
            DATASET_IDS["adjudication"],
            IDS["first_adjudication_query_builder"],
            "query",
            6,
            2680,
            340,
        ),
    }
    for key, spec in retrieval_specs.items():
        _replace_node(nodes, _weighted_retrieval_node(IDS[key], *spec))

    _replace_node(nodes, _domain_organizer_node())
    _replace_node(nodes, _second_trigger_node())
    _replace_node(nodes, _final_parser_node())
    nodes.extend(_build_added_nodes())

    by_id = {node["id"]: node for node in nodes}
    for key in (
        "water_parser",
        "physio_parser",
        "sensor_parser",
        "first_parser",
        "water_review_parser",
        "physio_review_parser",
        "final_parser",
    ):
        parser = by_id[IDS[key]]["data"]
        parser["code"] = _with_robust_json_parser(parser["code"])
        if key in {"water_parser", "water_review_parser"}:
            parser["code"] = _allow_water_quality_robust_z(parser["code"])

    for key in ("first_finalizer", "second_finalizer"):
        finalizer = by_id[IDS[key]]["data"]
        finalizer["code"] = _harden_finalizer_code(finalizer["code"])

    for key in (
        "water_agent",
        "physio_agent",
        "sensor_agent",
        "first_adjudicator",
        "water_reviewer",
        "physio_reviewer",
        "final_adjudicator",
    ):
        _harden_llm_node(by_id[IDS[key]])

    for key in ("first_adjudicator", "final_adjudicator"):
        prompt = by_id[IDS[key]]["data"]["prompt_template"][0]
        prompt["text"] = str(prompt.get("text", "")).rstrip() + "\n\n" + SINGLE_DOMAIN_CONFLICT_RULE

    _set_user_prompt(
        by_id[IDS["first_adjudicator"]],
        f"""[确定性入口与事件可见性]
{{{{#{IDS['gate']}.adjudication_context#}}}}

[水质初审结构化结果]
{{{{#{IDS['water_parser']}.agent_json#}}}}

[生理初审结构化结果]
{{{{#{IDS['physio_parser']}.agent_json#}}}}

[传感器初审结构化结果]
{{{{#{IDS['sensor_parser']}.agent_json#}}}}

[本窗口动态检索的仲裁规则]
{{{{#{IDS['first_adjudication_rag_organizer']}.rag_context#}}}}

[整理后的冻结病例]
{{{{#{IDS['rag_organizer']}.memory_rag_context#}}}}

完成首轮跨域仲裁。仅引用本次实际召回的规则，不得补造规则或分段编号。""",
    )
    _set_user_prompt(
        by_id[IDS["final_adjudicator"]],
        f"""[确定性入口与事件可见性]
{{{{#{IDS['gate']}.adjudication_context#}}}}

[首轮仲裁结构化结果]
{{{{#{IDS['first_parser']}.agent_json#}}}}

[传感器可信性结构化结果]
{{{{#{IDS['sensor_parser']}.agent_json#}}}}

[水质二审结构化结果]
{{{{#{IDS['water_review_parser']}.agent_json#}}}}

[生理二审结构化结果]
{{{{#{IDS['physio_review_parser']}.agent_json#}}}}

[首轮实际召回的仲裁规则]
{{{{#{IDS['first_adjudication_rag_organizer']}.rag_context#}}}}

[本次冲突专项召回的仲裁规则]
{{{{#{IDS['second_adjudication_rag_organizer']}.rag_context#}}}}

[整理后的冻结病例]
{{{{#{IDS['rag_organizer']}.memory_rag_context#}}}}

完成最终跨域仲裁。若专项检索无结果或冲突仍未解决，保持保守结论并转人工复核。""",
    )

    graph["edges"] = _rewire_edges(graph["edges"])
    _apply_layout(nodes)
    graph["viewport"] = {"x": -70, "y": 75, "zoom": 0.28}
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
