from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import yaml

try:
    from tools import build_b6_v1_5 as v15
    from tools import build_b6_v1_5_1 as v151
except ModuleNotFoundError:
    import build_b6_v1_5 as v15
    import build_b6_v1_5_1 as v151


ROOT = Path(__file__).resolve().parents[1]
CONTRACT_SOURCE = ROOT / "tools" / "dimas_contract_v2.py"
DEFAULT_DESTINATION = (
    ROOT
    / "基线模型和消融模型"
    / "最终版"
    / "DI-MAS-B6-v1.6-temporal-context.yml"
)
IDS = v15.IDS

TEMPORAL_PROMPT_RULES = {
    "水质背景智能体": (
        "时间证据规则：输入同时包含当前十分钟水质窗口及其之前的前60分钟水质摘要。"
        "你可以区分稳定、渐进变化、持续偏移和波动，但不得读取或推断心率历史。"
        "history_60m不包含当前窗口；必须优先读取current_vs_previous。若relation_to_history为"
        "reverses_history，必须明确写出当前已回升或回落，不得把历史方向说成持续至当前。"
        "当history_ready=true时，必须至少输出一条evidence_source为history_60m的历史观察，"
        "即使前60分钟稳定也不得省略。时间先后不等于因果。"
    ),
    "生理证据智能体": (
        "时间证据规则：输入同时包含当前十分钟个体心率及其之前的前60分钟心率摘要。"
        "你可以描述个体或群体持续升高、持续降低、混合和恢复，但不得读取或推断水质历史。"
        "history_60m不包含当前窗口；必须优先读取current_vs_previous。若current_direction为"
        "recovering，必须明确写出异常比例或异常只数较上一窗口下降，不得只写群体持续异常。"
        "持续时长只能采用supported_persistent_duration_minutes，不得把60分钟历史窗口直接写成持续60分钟。"
        "当history_ready=true时，必须至少输出一条evidence_source为history_60m的历史观察，"
        "即使前60分钟稳定也不得省略。时间先后不等于因果。"
    ),
    "传感器可信性智能体": (
        "时间证据规则：输入包含前60分钟的窗口有效性、缺失和通道有效数摘要。"
        "这些历史信息只能用于判断时间连续性、反复缺失和质量可信性，不得据此作生态解释。"
        "当history_ready=true时，必须至少输出一条evidence_source为history_60m的历史观察，"
        "即使历史质量稳定也不得省略。时间先后不等于因果。"
    ),
    "首轮跨域仲裁智能体": (
        "时间证据规则：确定性上下文提供当前窗口之前的前60分钟水质与心率时间模式。"
        "可描述同步、先后、持续、恢复或响应时差，但时间先后不等于因果；"
        "history_60m不包含当前窗口，必须服从current_vs_previous的确定性转折；"
        "不得因为两个序列先后出现就断言水质造成生理变化。"
    ),
    "水质二审智能体": (
        "时间证据规则：独立复核当前十分钟及其之前的前60分钟水质摘要，"
        "判断初审是否把单次波动误写成持续变化；若current_vs_previous显示反转，必须纠正初审。"
        "不得读取心率历史。时间先后不等于因果。"
    ),
    "生理二审智能体": (
        "时间证据规则：独立复核当前十分钟及其之前的前60分钟个体与群体心率摘要，"
        "判断持续偏离、混合或恢复是否有足够有效个体支持；持续时长只能采用"
        "current_vs_previous中的supported_persistent_duration_minutes，若其中current_direction"
        "为recovering必须纠正初审。"
        "不得读取水质历史。时间先后不等于因果。"
    ),
    "最终仲裁智能体": (
        "时间证据规则：综合二审时可使用确定性提供的前60分钟时间模式，"
        "但只能形成同步、先后、持续或恢复层面的证据陈述。时间先后不等于因果，"
        "history_60m不包含当前窗口，最终表述必须服从current_vs_previous；"
        "不得将短期相关关系写成生物学因果证明。"
    ),
}


MEMORY_QUERY_HELPER = r'''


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

    history = payload.get("history_60m", {})
    if isinstance(history, dict):
        parts.append(f"history_ready={bool(history.get('history_ready', False))}")
        history_water = history.get("water_quality", {})
        temporal_water = []
        if isinstance(history_water, dict):
            for name in CORE_WATER_FIELDS:
                statistic = history_water.get(name, {})
                pattern = str(statistic.get("temporal_pattern", "insufficient_history")) if isinstance(statistic, dict) else "insufficient_history"
                if pattern not in {"stable", "insufficient_history"}:
                    temporal_water.append(f"{name}:{pattern}")
        parts.append("history_water=" + (",".join(temporal_water) if temporal_water else "stable_or_insufficient"))
        history_heart = history.get("heart_rate", {})
        if isinstance(history_heart, dict):
            parts.append(f"history_heart={history_heart.get('temporal_pattern', 'insufficient_history')}")

    quality = payload.get("data_quality", {})
    flags = quality.get("flags", []) if isinstance(quality, dict) else []
    parts.append("quality_flags=" + (",".join(str(item) for item in flags) if isinstance(flags, list) and flags else "none"))

    event = payload.get("event_context", {})
    if isinstance(event, dict) and bool(event.get("present")) and bool(event.get("visible_to_agents")):
        parts.append(f"visible_event={event.get('event_type', 'other')}")
    return "；".join(parts)
'''


GATE_MAIN = r'''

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
        "memory_rag_query": build_memory_rag_query(payload, decision),
        "data_source": data_source,
        "force_full_analysis": force_full_analysis,
        "result_json": json.dumps(quick_result, ensure_ascii=False),
    }
'''


def _build_gate_code() -> str:
    source = CONTRACT_SOURCE.read_text(encoding="utf-8")
    prefix = source.split("\ndef main(window_payload:", maxsplit=1)[0]
    prefix = prefix.replace("from pathlib import Path\n", "")
    return prefix + MEMORY_QUERY_HELPER + GATE_MAIN


def _with_temporal_query_rules(code: str) -> str:
    helper_marker = "def add_reason_terms(components, reasons):\n"
    helper = r'''
def add_temporal_reason(components, reason):
    parts = reason.split(":")
    if len(parts) != 3 or parts[0] != "history_60m":
        return
    variable, pattern = parts[1], parts[2]
    variable_names = {
        "temperature_c": "水温",
        "salinity_ppt": "盐度",
        "ph": "pH",
        "dissolved_oxygen_mg_l": "溶解氧",
        "heart_rate": "群体心率",
    }
    pattern_names = {
        "progressive_rise": "渐进升高",
        "progressive_fall": "渐进下降",
        "persistent_shift": "持续偏移",
        "persistent_elevated": "持续升高",
        "persistent_depressed": "持续降低",
        "recovering": "恢复",
        "variable": "波动",
        "mixed": "响应不一致",
    }
    if variable in variable_names and pattern in pattern_names:
        add_component(components, "前一小时" + variable_names[variable] + pattern_names[pattern])


'''
    if helper_marker not in code:
        raise ValueError("无法定位首轮仲裁查询的触发原因函数。")
    code = code.replace(helper_marker, helper + helper_marker, 1)
    loop_marker = "        reason = str(raw).lower()\n"
    branch = (
        "        if reason.startswith(\"history_60m:\"):\n"
        "            add_temporal_reason(components, reason)\n"
        "            continue\n"
    )
    if loop_marker not in code:
        raise ValueError("无法定位首轮仲裁查询的原因循环。")
    code = code.replace(loop_marker, loop_marker + branch, 1)
    physio_marker = '        "mixed": "心率群体响应不一致",\n'
    if physio_marker not in code:
        raise ValueError("无法定位仲裁查询的生理模式映射。")
    return code.replace(
        physio_marker,
        physio_marker + '        "recovering": "群体心率恢复",\n',
        1,
    )


def _append_temporal_rule(node: dict[str, Any], rule: str) -> None:
    prompt_template = node["data"].get("prompt_template", [])
    system_prompt = next(
        (item for item in prompt_template if item.get("role") == "system"),
        None,
    )
    if system_prompt is None:
        raise ValueError(f"大模型节点缺少系统提示词：{node['data'].get('title', node['id'])}")
    text = str(system_prompt.get("text", ""))
    text = text.replace(
        '"window|rag|event_context"',
        '"window|history_60m|rag|event_context"',
    )
    text = text.replace(
        '"individual_baseline|group_summary|rag"',
        '"individual_baseline|group_summary|history_60m|rag"',
    )
    text = text.replace(
        '"quality_flag|cross_sensor|rag"',
        '"quality_flag|cross_sensor|history_60m|rag"',
    )
    system_prompt["text"] = text.rstrip() + "\n\n" + rule


def _allow_recovering_in_prompt(node: dict[str, Any]) -> None:
    prompt_template = node["data"].get("prompt_template", [])
    system_prompt = next(
        (item for item in prompt_template if item.get("role") == "system"),
        None,
    )
    if system_prompt is None:
        raise ValueError(f"大模型节点缺少系统提示词：{node['data'].get('title', node['id'])}")
    text = str(system_prompt.get("text", ""))
    replacements = (
        (
            "stable|group_elevated|group_depressed|mixed|insufficient_valid_individuals|unknown",
            "stable|group_elevated|group_depressed|mixed|recovering|insufficient_valid_individuals|unknown",
        ),
        (
            "stable|group_elevated|group_depressed|mixed|sensor_artifact_possible|insufficient_valid_individuals|unknown",
            "stable|group_elevated|group_depressed|mixed|recovering|sensor_artifact_possible|insufficient_valid_individuals|unknown",
        ),
    )
    replaced = False
    for old, new in replacements:
        if old in text:
            text = text.replace(old, new, 1)
            replaced = True
            break
    if not replaced:
        raise ValueError(f"无法定位恢复模式枚举：{node['data'].get('title', node['id'])}")
    system_prompt["text"] = text


def _allow_recovering_in_parser(code: str) -> str:
    markers = (
        '"patterns": {"stable", "group_elevated", "group_depressed", "mixed", "insufficient_valid_individuals", "unknown"}',
        '"patterns": {"stable", "group_elevated", "group_depressed", "mixed", "sensor_artifact_possible", "insufficient_valid_individuals", "unknown"}',
    )
    replacements = (
        '"patterns": {"stable", "group_elevated", "group_depressed", "mixed", "recovering", "insufficient_valid_individuals", "unknown"}',
        '"patterns": {"stable", "group_elevated", "group_depressed", "mixed", "recovering", "sensor_artifact_possible", "insufficient_valid_individuals", "unknown"}',
    )
    for marker, replacement in zip(markers, replacements):
        if marker not in code:
            raise ValueError("无法定位生理恢复模式解析枚举。")
        code = code.replace(marker, replacement, 1)
    return code


HISTORY_OBSERVATION_HELPERS = r'''


TEMPORAL_PATTERN_NAMES = {
    "stable": "稳定",
    "progressive_rise": "渐进升高",
    "progressive_fall": "渐进下降",
    "persistent_shift": "持续偏移",
    "persistent_elevated": "持续升高",
    "persistent_depressed": "持续降低",
    "recovering": "恢复",
    "variable": "波动",
    "mixed": "响应不一致",
    "insufficient_history": "历史不足",
}
WATER_VARIABLE_NAMES = {
    "temperature_c": "水温",
    "salinity_ppt": "盐度",
    "ph": "pH",
    "dissolved_oxygen_mg_l": "溶解氧",
}


def ensure_history_observation(normalized, domain_context):
    context, context_ok = parse_object(domain_context)
    if not context_ok:
        return normalized
    history = context.get("history_60m", {})
    if not isinstance(history, dict) or history.get("history_ready") is not True:
        return normalized
    observations = normalized.get("observations", [])
    observations = list(observations) if isinstance(observations, list) else []
    canonical_observations = []
    allowed_sources = {"window", "history_60m", "rag", "event_context"}
    for item in observations:
        if not isinstance(item, dict):
            canonical_observations.append(item)
            continue
        clean = dict(item)
        source = str(clean.get("evidence_source", "")).strip()
        if source not in allowed_sources:
            source_parts = {part.strip() for part in source.split("|") if part.strip()}
            for candidate in ("history_60m", "window", "rag", "event_context"):
                if candidate in source_parts:
                    clean["evidence_source"] = candidate
                    break
        canonical_observations.append(clean)
    observations = canonical_observations
    if any(
        isinstance(item, dict) and item.get("evidence_source") == "history_60m"
        for item in observations
    ):
        normalized = dict(normalized)
        normalized["observations"] = observations
        return normalized

    if PARSER_SCHEMA == "water":
        water = history.get("water_quality", {})
        patterns = []
        if isinstance(water, dict):
            for name, label in WATER_VARIABLE_NAMES.items():
                statistic = water.get(name, {})
                pattern = str(statistic.get("temporal_pattern", "stable")) if isinstance(statistic, dict) else "stable"
                if pattern not in {"stable", "insufficient_history"}:
                    patterns.append(label + TEMPORAL_PATTERN_NAMES.get(pattern, "模式待复核"))
        observation = "前60分钟核心水质窗口总体稳定"
        if patterns:
            observation = "前60分钟" + "、".join(patterns)
        history_item = {
            "variable": "core_water_quality",
            "observation": observation,
            "evidence_source": "history_60m",
        }
    elif PARSER_SCHEMA == "physiological":
        heart = history.get("heart_rate", {})
        pattern = str(heart.get("temporal_pattern", "stable")) if isinstance(heart, dict) else "stable"
        individuals = heart.get("individuals", []) if isinstance(heart, dict) else []
        oyster_ids = [
            str(item.get("oyster_id"))
            for item in individuals
            if isinstance(item, dict) and item.get("oyster_id")
        ]
        history_item = {
            "oyster_ids": oyster_ids,
            "observation": "前60分钟群体心率模式为" + TEMPORAL_PATTERN_NAMES.get(pattern, "待复核"),
            "evidence_source": "history_60m",
        }
    else:
        coverage = history.get("coverage_ratio")
        try:
            coverage_text = f"{float(coverage) * 100:.0f}%"
        except Exception:
            coverage_text = "待复核"
        history_item = {
            "variable": "all",
            "observation": "前60分钟历史窗口覆盖率为" + coverage_text + "，已纳入连续性判断",
            "evidence_source": "history_60m",
        }

    normalized = dict(normalized)
    observations.append(history_item)
    normalized["observations"] = observations
    return normalized
'''


ADJUDICATION_TEXT_HELPERS = r'''


TEMPORAL_OBSERVATION_NAMES = {
    "stable": "前一小时总体稳定",
    "progressive_rise": "前一小时呈渐进升高",
    "progressive_fall": "前一小时呈渐进下降",
    "persistent_shift": "前一小时呈持续偏移",
    "persistent_elevated": "前一小时群体心率持续升高",
    "persistent_depressed": "前一小时群体心率持续降低",
    "recovering": "前一小时呈恢复模式",
    "variable": "前一小时呈波动模式",
    "mixed": "前一小时响应不一致",
    "insufficient_history": "前一小时历史覆盖不足",
}


def normalize_free_text(value, fallback):
    text = "" if value is None else str(value).strip()
    if not text or text.lower() in {"none", "null"}:
        return fallback
    return text


def normalize_adjudication_evidence(value):
    normalized = []
    for item in as_list(value):
        if not isinstance(item, dict):
            continue
        clean = dict(item)
        observation = "" if clean.get("observation") is None else str(clean.get("observation")).strip()
        clean["observation"] = TEMPORAL_OBSERVATION_NAMES.get(
            observation,
            observation or "未提供有效观察。",
        )
        normalized.append(clean)
    return normalized
'''


def _with_history_observation_fallback(code: str) -> str:
    main_marker = "\ndef main(llm_output):\n"
    if main_marker not in code:
        raise ValueError("无法定位领域解析器main函数。")
    code = code.replace(
        main_marker,
        HISTORY_OBSERVATION_HELPERS + "\n\ndef main(llm_output, domain_context):\n",
        1,
    )
    normalization_marker = "        normalized, block = normalize_initial(obj, parse_ok, issues)\n"
    if normalization_marker not in code:
        raise ValueError("无法定位领域解析器标准化步骤。")
    return code.replace(
        normalization_marker,
        normalization_marker
        + "        normalized = ensure_history_observation(normalized, domain_context)\n",
        1,
    )


def _harden_adjudicator_parser(
    code: str,
    *,
    summary_fallback: str,
    action_fallback: str,
) -> str:
    enum_marker = "\ndef enum_value(obj, field, allowed, fallback, issues):\n"
    if enum_marker not in code:
        raise ValueError("无法定位仲裁解析器枚举函数。")
    code = code.replace(
        enum_marker,
        ADJUDICATION_TEXT_HELPERS + enum_marker,
        1,
    )
    code = code.replace(
        '    evidence = as_list(obj.get("evidence"))\n',
        '    evidence = normalize_adjudication_evidence(obj.get("evidence"))\n',
        1,
    )
    code = code.replace(
        '        "evidence": as_list(obj.get("evidence")),\n',
        '        "evidence": normalize_adjudication_evidence(obj.get("evidence")),\n',
        1,
    )
    summary_candidates = (
        '        "summary": str(obj.get("summary", "首轮证据不足。")),\n',
        '        "summary": str(obj.get("summary", "最终证据不足。")),\n',
    )
    action_candidates = (
        '        "action": str(obj.get("action", "继续复核当前窗口。")),\n',
        '        "action": str(obj.get("action", "人工复核原始数据和设备状态。")),\n',
    )
    summary_replaced = False
    action_replaced = False
    for marker in summary_candidates:
        if marker in code:
            code = code.replace(
                marker,
                f'        "summary": normalize_free_text(obj.get("summary"), {json.dumps(summary_fallback, ensure_ascii=False)}),\n',
                1,
            )
            summary_replaced = True
            break
    for marker in action_candidates:
        if marker in code:
            code = code.replace(
                marker,
                f'        "action": normalize_free_text(obj.get("action"), {json.dumps(action_fallback, ensure_ascii=False)}),\n',
                1,
            )
            action_replaced = True
            break
    if not summary_replaced or not action_replaced:
        raise ValueError("无法定位仲裁解析器摘要或动作标准化字段。")
    return code


def _cap_history_only_severity(code: str) -> str:
    marker = "    result = {\n"
    if marker not in code:
        raise ValueError("无法定位终审输出结果构造。")
    rule = '''    history_only_triggered = bool(trigger_reasons) and all(
        str(reason).startswith("history_60m:") for reason in trigger_reasons
    )
    if (
        history_only_triggered
        and status == "warning"
        and risk_type in {"water_quality_shift", "physiological_deviation", "combined_anomaly"}
    ):
        status = "watch"

'''
    return code.replace(marker, rule + marker, 1)


TEMPORAL_TRANSITION_GUARD = r'''


WATER_TRANSITION_LABELS = {
    "temperature_c": ("水温", "°C"),
    "salinity_ppt": ("盐度", " ppt"),
    "ph": ("pH", ""),
    "dissolved_oxygen_mg_l": ("溶解氧", " mg/L"),
}
WATER_HISTORY_LABELS = {
    "progressive_rise": "渐进升高",
    "progressive_fall": "渐进下降",
    "persistent_shift": "持续偏移",
}


def format_transition_number(value):
    try:
        number = float(value)
    except Exception:
        return "未知"
    rendered = f"{number:.3f}".rstrip("0").rstrip(".")
    return rendered or "0"


def apply_temporal_transition_guard(adjudication_context, summary, action):
    context, context_ok = parse_object(adjudication_context)
    transitions = context.get("current_vs_previous", {}) if context_ok else {}
    fragments = []
    water = transitions.get("water_quality", {}) if isinstance(transitions, dict) else {}
    if isinstance(water, dict):
        for name in ("temperature_c", "salinity_ppt", "ph", "dissolved_oxygen_mg_l"):
            item = water.get(name, {})
            if not isinstance(item, dict) or item.get("relation_to_history") != "reverses_history":
                continue
            label, unit = WATER_TRANSITION_LABELS[name]
            direction = str(item.get("current_direction", ""))
            transition_word = "回升" if direction == "rise" else "回落"
            history_label = WATER_HISTORY_LABELS.get(str(item.get("history_pattern", "")), "既有趋势")
            fragments.append(
                f"{label}由上一窗口{format_transition_number(item.get('previous_mean'))}{unit}"
                f"{transition_word}至当前{format_transition_number(item.get('current_mean'))}{unit}，"
                f"与前60分钟{history_label}方向相反"
            )

    heart = transitions.get("heart_rate", {}) if isinstance(transitions, dict) else {}
    if (
        isinstance(heart, dict)
        and heart.get("relation_to_history") == "reverses_history"
        and heart.get("current_direction") == "recovering"
    ):
        previous_ratio = float(heart.get("previous_abnormal_ratio", 0) or 0)
        current_ratio = float(heart.get("current_abnormal_ratio", 0) or 0)
        current_count = int(heart.get("current_abnormal_count", 0) or 0)
        valid_count = int(heart.get("current_valid_oyster_count", 0) or 0)
        fragments.append(
            f"群体心率异常比例由上一窗口{previous_ratio * 100:.1f}%降至当前{current_ratio * 100:.1f}%"
            f"（{current_count}/{valid_count}只），显示群体偏离正在缓解"
        )

    guard = {
        "applied": bool(fragments),
        "fragments": fragments,
    }
    if not fragments:
        return summary, action, guard
    corrected_summary = (
        "；".join(fragments)
        + "。历史异常仍在滚动窗口内，本窗口继续观察；当前证据不用于确认具体原因。"
    )
    corrected_action = "继续监测后续窗口，确认恢复是否持续，并保留原始数据供复核。"
    return corrected_summary, corrected_action, guard
'''


def _with_temporal_transition_guard(code: str) -> str:
    main_marker = (
        "def main(window_id, entry_route, data_source, force_full_analysis, event_context_used, "
        "eligible_for_detection_metric, trigger_reasons_json, agent_bundle_json, final_source_json):"
    )
    if main_marker not in code:
        raise ValueError("无法定位终审输出main函数。")
    code = code.replace(
        main_marker,
        TEMPORAL_TRANSITION_GUARD
        + "\n\n"
        + main_marker[:-2]
        + ", adjudication_context=\"\"):",
        1,
    )
    result_marker = "    result = {\n"
    if result_marker not in code:
        raise ValueError("无法定位终审输出结果构造。")
    code = code.replace(
        result_marker,
        "    summary, action, temporal_transition_guard = apply_temporal_transition_guard(\n"
        "        adjudication_context, summary, action\n"
        "    )\n\n"
        + result_marker,
        1,
    )
    final_source_marker = '            "final_source": final_source,\n'
    if final_source_marker not in code:
        raise ValueError("无法定位终审输出智能体来源字段。")
    return code.replace(
        final_source_marker,
        final_source_marker
        + '            "temporal_transition_guard": temporal_transition_guard,\n',
        1,
    )


def build_workflow() -> dict[str, Any]:
    workflow = copy.deepcopy(v151.build_workflow())
    workflow["app"]["name"] = "DI-MAS-B6-v1.6-temporal-context"
    workflow["app"]["description"] = (
        "B6 v1.6短期时间上下文版：在v1.5.1完整领域隔离、动态RAG、双领域二审、"
        "待审病例与人工升级拓扑上，新增当前窗口之前六个十分钟窗口的水质、"
        "八只牡蛎心率和数据质量摘要，并保持服务器统一聚合与Dify无数据库访问。"
    )
    nodes = workflow["workflow"]["graph"]["nodes"]
    by_title = {node["data"].get("title", ""): node for node in nodes}

    gate = by_title["DI-MAS入口门控"]
    gate["data"]["code"] = _build_gate_code().strip() + "\n"

    start = by_title["开始"]["data"]
    start["desc"] = "接收服务器生成的dimas.window.v2当前十分钟窗口与历史60分钟摘要JSON字符串。"
    start["variables"][0]["hint"] = "由Jetson/服务器提交的dimas.window.v2完整窗口JSON，含前一小时六窗口摘要"

    query_builder = by_title["首轮仲裁查询构造器"]
    query_builder["data"]["code"] = _with_temporal_query_rules(
        query_builder["data"]["code"]
    )

    parser_contexts = {
        "解析水质背景JSON": "water_context",
        "解析生理证据JSON": "physiological_context",
        "解析传感器可信性JSON": "sensor_context",
    }
    for title, context_output in parser_contexts.items():
        parser_data = by_title[title]["data"]
        parser_data["code"] = _with_history_observation_fallback(parser_data["code"])
        parser_data["variables"].append(
            {
                "value_selector": [IDS["gate"], context_output],
                "value_type": "string",
                "variable": "domain_context",
            }
        )

    for title in ("解析生理证据JSON", "解析生理二审JSON"):
        parser_data = by_title[title]["data"]
        parser_data["code"] = _allow_recovering_in_parser(parser_data["code"])

    first_parser = by_title["解析首轮仲裁JSON"]["data"]
    first_parser["code"] = _harden_adjudicator_parser(
        first_parser["code"],
        summary_fallback="首轮证据不足。",
        action_fallback="继续复核当前窗口。",
    )
    final_parser = by_title["解析最终仲裁JSON"]["data"]
    final_parser["code"] = _harden_adjudicator_parser(
        final_parser["code"],
        summary_fallback="最终证据不足。",
        action_fallback="人工复核原始数据和设备状态。",
    )
    for title in ("首轮终审输出", "二审终审输出"):
        finalizer = by_title[title]["data"]
        finalizer["code"] = _cap_history_only_severity(finalizer["code"])
        finalizer["code"] = _with_temporal_transition_guard(finalizer["code"])
        finalizer["variables"].append(
            {
                "value_selector": [IDS["gate"], "adjudication_context"],
                "value_type": "string",
                "variable": "adjudication_context",
            }
        )

    for title, rule in TEMPORAL_PROMPT_RULES.items():
        _append_temporal_rule(by_title[title], rule)
    for title in ("生理证据智能体", "生理二审智能体"):
        _allow_recovering_in_prompt(by_title[title])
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
