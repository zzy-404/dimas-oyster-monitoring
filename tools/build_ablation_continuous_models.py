from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import build_b6_continuous_model as b6


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "基线模型和消融模型"
DEFAULT_OUT_DIR = SRC_DIR / "改进模型"

INPUT_NODE_ID = "1773571463830"
QUICK_NODE_ID = INPUT_NODE_ID
FIRST_ROUTE_NODE_ID = "1778994288390"
FINAL_ROUTE_NODE_ID = "1779008177332"

FINAL_VISIBLE_FIELDS = [
    "final_route",
    "risk_level",
    "risk_type",
    "confidence",
    "decision_summary",
    "recommended_action",
    "final_display_message",
    "simple_output_json",
    "final_output_json",
]

END_NODE_TITLES = [
    "一轮终审输出",
    "二轮终审输出",
    "事件关注输出",
    "常规监测输出",
]

FORBIDDEN_TERMS = [
    "dissolved_oxygen",
    "dissolved oxygen",
    "Dissolved oxygen",
    "oxygen",
    "hypoxia",
    "low_DO",
    "low-oxygen",
    "溶解氧",
    "低氧",
]


@dataclass(frozen=True)
class ModelConfig:
    source_name: str
    dest_name: str
    app_name: str
    input_title: str
    first_formatter_title: str
    second_formatter_title: str
    first_formatter_id: str
    second_formatter_id: str
    second_end_old_title: str
    variant: str


MODEL_CONFIGS = [
    ModelConfig(
        source_name="A1-NoDomainIsolation (1).yml",
        dest_name="A1-NoDomainIsolation-v0.4-continuous.yml",
        app_name="A1-NoDomainIsolation-v0.4-continuous",
        input_title="A1 全局输入构建器",
        first_formatter_title="A1 一审输出整理器",
        second_formatter_title="A1 二审输出整理器",
        first_formatter_id="1779272880708",
        second_formatter_id="1779273013207",
        second_end_old_title="A1 二审输出节点",
        variant="A1",
    ),
    ModelConfig(
        source_name="A2-NoHeartRate (1).yml",
        dest_name="A2-NoHeartRate-v0.4-continuous.yml",
        app_name="A2-NoHeartRate-v0.4-continuous",
        input_title="A2 无心率输入构建器",
        first_formatter_title="A2 一审输出整理器",
        second_formatter_title="A2 二审输出整理器",
        first_formatter_id="1779290019943",
        second_formatter_id="1779290147158",
        second_end_old_title="输出 3",
        variant="A2",
    ),
    ModelConfig(
        source_name="A3-NoSensorPlausibility (1).yml",
        dest_name="A3-NoSensorPlausibility-v0.4-continuous.yml",
        app_name="A3-NoSensorPlausibility-v0.4-continuous",
        input_title="DI-MAS 领域隔离输入构建器",
        first_formatter_title="A3 一审输出整理器",
        second_formatter_title="A3 二审输出整理器",
        first_formatter_id="1779293455304",
        second_formatter_id="1779293424972",
        second_end_old_title="输出 3",
        variant="A3",
    ),
    ModelConfig(
        source_name="A4-NoEpisodicMemory (1).yml",
        dest_name="A4-NoEpisodicMemory-v0.4-continuous.yml",
        app_name="A4-NoEpisodicMemory-v0.4-continuous",
        input_title="DI-MAS 领域隔离输入构建器",
        first_formatter_title="A4 一审输出整理器",
        second_formatter_title="A4 二审输出整理器",
        first_formatter_id="1779295771912",
        second_formatter_id="1779295953552",
        second_end_old_title="输出 3",
        variant="A4",
    ),
]


def q(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def replace_between(text: str, start: int, end: int, replacement: str) -> str:
    return text[:start] + replacement + text[end:]


def replace_code_node_by_title(text: str, title: str, code: str) -> str:
    return b6.replace_code_node_by_title(text, title, code)


def replace_system_prompt_by_title(text: str, title: str, prompt: str) -> str:
    return b6.replace_system_prompt_by_title(text, title, prompt)


def replace_outputs_by_title(text: str, title: str, outputs_block: str) -> str:
    return b6.replace_outputs_by_title(text, title, outputs_block)


def rename_node_title_if_exists(text: str, old_title: str, new_title: str) -> str:
    old = f"title: {old_title}"
    new = f"title: {new_title}"
    if old not in text:
        return text
    return text.replace(old, new, 1)


def code_outputs_block(field_types: dict[str, str]) -> str:
    lines: list[str] = []
    for field, field_type in field_types.items():
        lines.extend(
            [
                f"          {field}:",
                "            children: null",
                f"            type: {field_type}",
            ]
        )
    return "\n".join(lines) + "\n"


def end_outputs_for(source_id: str, source_fields: dict[str, str] | None = None) -> str:
    source_fields = source_fields or {field: field for field in FINAL_VISIBLE_FIELDS}
    lines: list[str] = []
    for variable in FINAL_VISIBLE_FIELDS:
        value_type = "number" if variable == "confidence" else "string"
        source_field = source_fields[variable]
        lines.extend(
            [
                "        - value_selector:",
                f"          - '{source_id}'",
                f"          - {source_field}",
                f"          value_type: {value_type}",
                f"          variable: {variable}",
            ]
        )
    return "\n".join(lines) + "\n"


INPUT_OUTPUT_TYPES = {
    "ablation_name": "string",
    "adjudicator_expert_rag_query": "string",
    "case_memory_query": "string",
    "heart_rate_available": "boolean",
    "hydro_context": "string",
    "hydro_expert_rag_query": "string",
    "latest_snapshot_json": "string",
    "physio_context": "string",
    "physio_expert_rag_query": "string",
    "pretrigger_json": "string",
    "pretrigger_level": "string",
    "quick_confidence": "number",
    "quick_decision_summary": "string",
    "quick_final_display_message": "string",
    "quick_final_output_json": "string",
    "quick_final_route": "string",
    "quick_recommended_action": "string",
    "quick_risk_level": "string",
    "quick_risk_type": "string",
    "quick_simple_output_json": "string",
    "run_mode": "string",
    "sensor_context": "string",
    "sensor_expert_rag_query": "string",
    "sensor_feature_json": "string",
    "should_run_agents": "boolean",
    "should_run_full_agents": "boolean",
    "weather_watch_context": "string",
    "weather_watch_only": "boolean",
}

FORMATTER_OUTPUT_TYPES = {
    "final_route": "string",
    "risk_level": "string",
    "risk_type": "string",
    "confidence": "number",
    "decision_summary": "string",
    "recommended_action": "string",
    "final_display_message": "string",
    "simple_output_json": "string",
    "final_output_json": "string",
}

INPUT_BUILDER_OUTPUTS = code_outputs_block(INPUT_OUTPUT_TYPES)
FORMATTER_OUTPUTS = code_outputs_block(FORMATTER_OUTPUT_TYPES)

QUICK_END_OUTPUTS = end_outputs_for(
    QUICK_NODE_ID,
    {
        "final_route": "quick_final_route",
        "risk_level": "quick_risk_level",
        "risk_type": "quick_risk_type",
        "confidence": "quick_confidence",
        "decision_summary": "quick_decision_summary",
        "recommended_action": "quick_recommended_action",
        "final_display_message": "quick_final_display_message",
        "simple_output_json": "quick_simple_output_json",
        "final_output_json": "quick_final_output_json",
    },
)


FIRST_FORMATTER_CODE = r'''
import json


def parse_json_safe(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return {}
    return {}


def normalize_level(value):
    value = str(value or "uncertain").strip()
    return "watch" if value == "caution" else value


def normalize_type(value):
    value = str(value or "unknown").strip()
    mapping = {
        "salinity_drop": "water_quality_shift",
        "acidification": "water_quality_shift",
        "temperature_extreme": "water_quality_shift",
    }
    return mapping.get(value, value)


def to_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def default_action(risk_level):
    if risk_level in ["warning", "critical"]:
        return "提高监测频率，复核水温、盐度、pH、心率曲线和事件日志。"
    if risk_level == "watch":
        return "继续观察后续窗口，不要仅凭单点或事件标签下结论。"
    if risk_level in ["sensor_fault", "human_review", "uncertain"]:
        return "先复核原始数据、传感器状态和近期记录，再形成养殖风险判断。"
    return "保持常规监测。"


def main(first_json, risk_level, risk_type, adjudication_status, confidence):
    obj = parse_json_safe(first_json)
    risk_level = normalize_level(risk_level or obj.get("risk_level"))
    risk_type = normalize_type(risk_type or obj.get("risk_type"))
    confidence = to_float(confidence or obj.get("confidence"), 0.0)
    status = str(adjudication_status or obj.get("adjudication_status") or "final")
    recommended_action = str(obj.get("recommended_action") or default_action(risk_level))

    final_route = "FIRST_PASS_FINAL"
    decision_summary = (
        f"{risk_level}/{risk_type}; route={final_route}; "
        f"status={status}; confidence={confidence:.2f}."
    )
    final_display_message = f"一轮终审：{decision_summary} {recommended_action}"

    simple_obj = {
        "final_route": final_route,
        "risk_level": risk_level,
        "risk_type": risk_type,
        "confidence": confidence,
        "decision_summary": decision_summary,
        "recommended_action": recommended_action,
    }
    full_obj = dict(obj)
    full_obj.update(simple_obj)
    full_obj["adjudication_status"] = status

    return {
        "final_route": final_route,
        "risk_level": risk_level,
        "risk_type": risk_type,
        "confidence": confidence,
        "decision_summary": decision_summary,
        "recommended_action": recommended_action,
        "final_display_message": final_display_message,
        "simple_output_json": json.dumps(simple_obj, ensure_ascii=False),
        "final_output_json": json.dumps(full_obj, ensure_ascii=False),
    }
'''


SECOND_FORMATTER_CODE = r'''
import json


def parse_json_safe(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return {}
    return {}


def normalize_level(value):
    value = str(value or "uncertain").strip()
    return "watch" if value == "caution" else value


def normalize_type(value):
    value = str(value or "unknown").strip()
    mapping = {
        "salinity_drop": "water_quality_shift",
        "acidification": "water_quality_shift",
        "temperature_extreme": "water_quality_shift",
    }
    return mapping.get(value, value)


def to_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def default_action(final_route, risk_level):
    if final_route == "SENSOR_CHECK":
        return "先检查探头、心率传感器固定、线缆、校准和最近原始读数，再解释养殖风险。"
    if final_route == "HUMAN_REVIEW" or risk_level in ["human_review", "uncertain"]:
        return "由人工复核证据链、事件日志和原始数据后再写入病例记忆。"
    if risk_level in ["warning", "critical"]:
        return "提高监测频率，复核水温、盐度、pH、心率曲线和事件日志。"
    if risk_level == "watch":
        return "继续观察后续窗口，不要仅凭单点或事件标签下结论。"
    return "保持常规监测。"


def main(final_output_json, final_route, route_reason, risk_level, risk_type, adjudication_status, confidence):
    obj = parse_json_safe(final_output_json)
    final_route = str(final_route or obj.get("final_route") or "AUTO_FINAL")
    risk_level = normalize_level(risk_level or obj.get("risk_level"))
    risk_type = normalize_type(risk_type or obj.get("risk_type"))
    confidence = to_float(confidence or obj.get("confidence"), 0.0)
    status = str(adjudication_status or obj.get("adjudication_status") or "final")
    route_reason = str(route_reason or obj.get("route_reason") or "")
    recommended_action = str(obj.get("recommended_action") or default_action(final_route, risk_level))

    decision_summary = str(
        obj.get("decision_summary")
        or f"{risk_level}/{risk_type}; route={final_route}; status={status}; confidence={confidence:.2f}."
    )
    if route_reason and "route_reason" not in decision_summary:
        decision_summary = f"{decision_summary} route_reason={route_reason}"

    final_display_message = str(obj.get("final_display_message") or f"二轮终审：{decision_summary} {recommended_action}")

    simple_obj = {
        "final_route": final_route,
        "risk_level": risk_level,
        "risk_type": risk_type,
        "confidence": confidence,
        "decision_summary": decision_summary,
        "recommended_action": recommended_action,
    }
    full_obj = dict(obj)
    full_obj.update(simple_obj)
    full_obj["adjudication_status"] = status
    full_obj["route_reason"] = route_reason

    return {
        "final_route": final_route,
        "risk_level": risk_level,
        "risk_type": risk_type,
        "confidence": confidence,
        "decision_summary": decision_summary,
        "recommended_action": recommended_action,
        "final_display_message": final_display_message,
        "simple_output_json": json.dumps(simple_obj, ensure_ascii=False),
        "final_output_json": json.dumps(full_obj, ensure_ascii=False),
    }
'''


COMMON_APPENDIX = r'''


def parse_json_safe(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return {}
    return {}


def _attach_ablation_metadata(out, ablation_name, heart_rate_available=True):
    latest = parse_json_safe(out.get("latest_snapshot_json"))
    latest["ablation_name"] = ablation_name
    latest["heart_rate_available"] = bool(heart_rate_available)
    out["latest_snapshot_json"] = json.dumps(latest, ensure_ascii=False)
    out["ablation_name"] = ablation_name
    out["heart_rate_available"] = bool(heart_rate_available)
    return out
'''


A1_APPENDIX = COMMON_APPENDIX + r'''


def build_contexts(latest, history, sensor_features, pretrigger, event_label):
    lines = [
        "GLOBAL_NON_DOMAIN_ISOLATED_CONTEXT_START",
        "A1 keeps global, non-domain-isolated context for ablation comparison.",
        "All agents can inspect the same water-quality, physiological, sensor and event context.",
        "Event labels such as simulated rainstorm are context only; measured changes are still required.",
        "",
        "Latest readings:",
        f"timestamp={safe_value(latest, 'timestamp')}",
        f"water_temp={safe_value(latest, 'water_temp')}",
        f"salinity={safe_value(latest, 'salinity')}",
        f"ph_value={safe_value(latest, 'ph_value')}",
        f"conductivity={safe_value(latest, 'conductivity')}",
        f"tds={safe_value(latest, 'tds')}",
        f"oyster_heart_rate={safe_value(latest, 'oyster_heart_rate')}",
        f"heart_rate_quality={safe_value(latest, 'heart_rate_quality')}",
        f"event_label={event_label}",
        "",
        "Recent statistics:",
    ]
    for var in ["water_temp", "salinity", "ph_value", "conductivity", "tds", "oyster_heart_rate", "heart_rate_quality"]:
        vals = [v for v in variable_series(history, var) if v is not None]
        lines.append(f"{var}: latest={latest_float(latest, var)}, mean={mean(vals)}, std={std(vals)}, slope={slope(vals)}")
    lines.extend([
        "",
        f"sensor_rule_status={sensor_features.get('rule_status')}",
        f"sensor_fault_score_rule={sensor_features.get('sensor_fault_score_rule')}",
        f"pretrigger={json.dumps(pretrigger, ensure_ascii=False)}",
        "GLOBAL_NON_DOMAIN_ISOLATED_CONTEXT_END",
    ])
    global_context = "\n".join(lines)
    return {
        "hydro_context": global_context,
        "physio_context": global_context,
        "sensor_context": global_context,
    }


def build_rag_queries(latest, history, sensor_features, pretrigger, event_label):
    text = (
        "global oyster monitoring freshwater/rainstorm event water_temp salinity pH "
        "conductivity TDS heart_rate sensor plausibility cross-domain adjudication "
        f"event={event_label} pretrigger={pretrigger.get('pretrigger_level')}"
    )
    return {
        "hydro_expert_rag_query": text,
        "physio_expert_rag_query": text,
        "sensor_expert_rag_query": text,
        "adjudicator_expert_rag_query": text,
        "case_memory_query": text,
    }


_base_main = main


def main(latest_data, history_data, weather_data=None, run_mode="experiment"):
    return _attach_ablation_metadata(_base_main(latest_data, history_data, weather_data, run_mode), "A1-NoDomainIsolation", True)
'''


WATER_ONLY_SENSOR_FEATURES = r'''


def build_sensor_features(latest, history):
    variables = {
        "water_temp": {"hard_min": 0, "hard_max": 40, "spike_abs": 2.0, "stuck_eps": 0.05},
        "salinity": {"hard_min": 0, "hard_max": 50, "spike_abs": 3.0, "stuck_eps": 0.05},
        "ph_value": {"hard_min": 0, "hard_max": 14, "spike_abs": 0.35, "stuck_eps": 0.02},
        "conductivity": {"hard_min": 0, "hard_max": 100, "spike_abs": 10.0, "stuck_eps": 0.05},
        "tds": {"hard_min": 0, "hard_max": 100000, "spike_abs": 5000.0, "stuck_eps": 1.0},
    }
    total_rows = max(len(history), 1)
    features = {}
    triggered_rules = []
    suspect_variables = []
    changed_variables = []

    for var, cfg in variables.items():
        raw_values = variable_series(history, var)
        values = [v for v in raw_values if v is not None]
        latest_val = latest_float(latest, var)
        previous_val = values[-2] if len(values) >= 2 else None
        delta = latest_val - previous_val if latest_val is not None and previous_val is not None else None
        missing_rate = 1 - len(values) / total_rows
        out_of_range = latest_val is not None and (latest_val < cfg["hard_min"] or latest_val > cfg["hard_max"])
        spike_flag = delta is not None and abs(delta) >= cfg["spike_abs"]
        stuck_recent = values[-8:]
        stuck_flag = len(stuck_recent) >= 6 and max(stuck_recent) - min(stuck_recent) <= cfg["stuck_eps"]

        if spike_flag:
            changed_variables.append(var)
        if missing_rate >= 0.3:
            triggered_rules.append(f"{var}: missing_rate={missing_rate:.2f}")
            suspect_variables.append(var)
        if out_of_range:
            triggered_rules.append(f"{var}: out_of_range latest={latest_val}")
            suspect_variables.append(var)
        if spike_flag:
            triggered_rules.append(f"{var}: single_step_delta={delta}")
            suspect_variables.append(var)
        if stuck_flag:
            triggered_rules.append(f"{var}: stuck_flag=true in recent 8 samples")
            suspect_variables.append(var)

        features[var] = {
            "latest": latest_val,
            "previous": previous_val,
            "delta": delta,
            "missing_rate": round(missing_rate, 3),
            "out_of_range": out_of_range,
            "spike_flag": spike_flag,
            "stuck_flag": stuck_flag,
            "recent_mean": mean(values[-10:]) if values[-10:] else None,
            "recent_std": std(values[-10:]) if values[-10:] else None,
            "recent_slope": slope(values[-10:]) if values[-10:] else 0.0,
        }

    sal_delta = features.get("salinity", {}).get("delta")
    cond_delta = features.get("conductivity", {}).get("delta")
    sal_cond_consistency = "not_evaluated"
    if sal_delta is not None and cond_delta is not None:
        if abs(sal_delta) >= 1.5 and abs(cond_delta) < 0.2:
            sal_cond_consistency = "salinity_changed_without_conductivity_support"
            triggered_rules.append("salinity/conductivity consistency: salinity changed but conductivity did not")
            suspect_variables.append("salinity")
        elif abs(cond_delta) >= 2.0 and abs(sal_delta) < 0.3:
            sal_cond_consistency = "conductivity_changed_without_salinity_support"
            triggered_rules.append("salinity/conductivity consistency: conductivity changed but salinity did not")
            suspect_variables.append("conductivity")
        else:
            sal_cond_consistency = "consistent_or_weak_change"

    unique_changed = list(set(changed_variables))
    unique_suspect = list(set(suspect_variables))
    if len(unique_changed) == 0:
        cross_sensor_consistency = "stable"
    elif len(unique_changed) == 1:
        cross_sensor_consistency = "single_sensor_jump"
        triggered_rules.append(f"Only one variable changed abruptly: {unique_changed[0]}")
    else:
        cross_sensor_consistency = "multi_sensor_coherent_change"

    score = 0.0
    for f in features.values():
        if f["missing_rate"] >= 0.3:
            score += 0.20
        if f["out_of_range"]:
            score += 0.35
        if f["spike_flag"]:
            score += 0.20
        if f["stuck_flag"]:
            score += 0.20
    if sal_cond_consistency.endswith("support"):
        score += 0.20
    if cross_sensor_consistency == "single_sensor_jump":
        score += 0.20
    elif cross_sensor_consistency == "multi_sensor_coherent_change":
        score -= 0.10

    score = max(0.0, min(score, 1.0))
    if score >= 0.75:
        rule_status = "confirmed_fault"
    elif score >= 0.45:
        rule_status = "suspected_fault"
    elif cross_sensor_consistency == "multi_sensor_coherent_change":
        rule_status = "plausible_environmental_change"
    else:
        rule_status = "normal"

    return {
        "rule_status": rule_status,
        "sensor_fault_score_rule": round(score, 3),
        "cross_sensor_consistency": cross_sensor_consistency,
        "salinity_conductivity_consistency": sal_cond_consistency,
        "suspect_variables_rule": unique_suspect,
        "triggered_rules": triggered_rules,
        "features": features,
    }
'''


A2_APPENDIX = COMMON_APPENDIX + WATER_ONLY_SENSOR_FEATURES + r'''


def compute_pretrigger(latest, history, sensor_features, event_label):
    Q_t = 0.0
    P_t = 0.0
    S_t = float(sensor_features.get("sensor_fault_score_rule", 0.0) or 0.0)
    C_t = event_score(event_label)

    temp = latest_float(latest, "water_temp")
    salinity = latest_float(latest, "salinity")
    ph = latest_float(latest, "ph_value")

    if ph is not None:
        if ph <= 6.8 or ph >= 9.2:
            Q_t += 0.35
        elif ph < 7.4 or ph > 8.8:
            Q_t += 0.20
    if salinity is not None:
        if salinity <= 8 or salinity >= 35:
            Q_t += 0.35
        elif salinity < 12 or salinity > 32:
            Q_t += 0.20
    if temp is not None:
        if temp <= 10 or temp >= 35:
            Q_t += 0.35
        elif temp < 15 or temp > 32:
            Q_t += 0.20

    Q_t = min(Q_t, 1.0)
    R_pre = min(1.0, 0.65 * Q_t + 0.25 * S_t + 0.10 * C_t)
    if R_pre >= 0.60:
        pretrigger_level = "warning"
    elif R_pre >= 0.25 or C_t > 0:
        pretrigger_level = "watch"
    else:
        pretrigger_level = "normal"

    return {
        "Q_t": round(Q_t, 3),
        "P_t": P_t,
        "S_t": round(S_t, 3),
        "event_context_score": round(C_t, 3),
        "heart_rate_z_score_recent": None,
        "R_pre": round(R_pre, 3),
        "pretrigger_level": pretrigger_level,
        "heart_rate_available": False,
        "note": "A2-NoHeartRate removes oyster heart-rate evidence. Risk screening uses water temperature, salinity, pH, sensor plausibility and event context only.",
    }


def build_contexts(latest, history, sensor_features, pretrigger, event_label):
    hydro_lines = [
        "WATER_QUALITY_CONTEXT_START",
        "A2-NoHeartRate: visible variables are water_temp, salinity, ph_value, conductivity, tds and event_label.",
        "Heart-rate evidence is intentionally removed and must not be used.",
        f"timestamp={safe_value(latest, 'timestamp')}",
        f"water_temp={safe_value(latest, 'water_temp')}",
        f"salinity={safe_value(latest, 'salinity')}",
        f"ph_value={safe_value(latest, 'ph_value')}",
        f"conductivity={safe_value(latest, 'conductivity')}",
        f"tds={safe_value(latest, 'tds')}",
        f"event_label={event_label}",
    ]
    for var in ["water_temp", "salinity", "ph_value", "conductivity", "tds"]:
        vals = [v for v in variable_series(history, var) if v is not None]
        hydro_lines.append(f"{var}: latest={latest_float(latest, var)}, mean={mean(vals)}, std={std(vals)}, slope={slope(vals)}")
    hydro_lines.append("WATER_QUALITY_CONTEXT_END")

    physio_lines = [
        "PHYSIOLOGICAL_STRESS_CONTEXT_START",
        "A2-NoHeartRate: heart-rate evidence is unavailable.",
        "Do not infer physiological deviation from hidden or absent heart-rate data.",
        "If water-quality evidence is abnormal, describe it as water_quality_shift, not physiological_deviation.",
        f"timestamp={safe_value(latest, 'timestamp')}",
        f"ph_value={safe_value(latest, 'ph_value')}",
        "heart_rate_available=False",
        "PHYSIOLOGICAL_STRESS_CONTEXT_END",
    ]

    sensor_lines = [
        "SENSOR_PLAUSIBILITY_CONTEXT_START",
        "A2-NoHeartRate: sensor plausibility uses water_temp, salinity, ph_value, conductivity and tds only.",
        f"rule_status={sensor_features.get('rule_status')}",
        f"sensor_fault_score_rule={sensor_features.get('sensor_fault_score_rule')}",
        f"cross_sensor_consistency={sensor_features.get('cross_sensor_consistency')}",
        f"salinity_conductivity_consistency={sensor_features.get('salinity_conductivity_consistency')}",
        f"suspect_variables_rule={sensor_features.get('suspect_variables_rule')}",
        f"triggered_rules={sensor_features.get('triggered_rules')}",
        "SENSOR_PLAUSIBILITY_CONTEXT_END",
    ]
    return {
        "hydro_context": "\n".join(hydro_lines),
        "physio_context": "\n".join(physio_lines),
        "sensor_context": "\n".join(sensor_lines),
    }


def build_rag_queries(latest, history, sensor_features, pretrigger, event_label):
    water_query = (
        f"oyster water quality continuous monitoring water_temp salinity pH conductivity TDS "
        f"event={event_label} pretrigger={pretrigger.get('pretrigger_level')}"
    )
    return {
        "hydro_expert_rag_query": water_query,
        "physio_expert_rag_query": "A2-NoHeartRate heart rate unavailable physiological stress evidence absent pH context only",
        "sensor_expert_rag_query": water_query + " sensor plausibility salinity conductivity consistency",
        "adjudicator_expert_rag_query": water_query + " adjudication without heart-rate evidence",
        "case_memory_query": water_query + " verified case memory no heart-rate ablation",
    }


_base_main = main


def main(latest_data, history_data, weather_data=None, run_mode="experiment"):
    out = _base_main(latest_data, history_data, weather_data, run_mode)
    latest = parse_json_safe(out.get("latest_snapshot_json"))
    latest.pop("oyster_heart_rate", None)
    latest.pop("heart_rate_quality", None)
    out["latest_snapshot_json"] = json.dumps(latest, ensure_ascii=False)
    quick = parse_json_safe(out.get("quick_final_output_json"))
    quick["heart_rate_available"] = False
    out["quick_final_output_json"] = json.dumps(quick, ensure_ascii=False)
    return _attach_ablation_metadata(out, "A2-NoHeartRate", False)
'''


A3_APPENDIX = COMMON_APPENDIX + r'''


_original_compute_pretrigger = compute_pretrigger


def build_sensor_features(latest, history):
    return {
        "rule_status": "not_available",
        "sensor_fault_score_rule": 0.0,
        "cross_sensor_consistency": "not_evaluated",
        "salinity_conductivity_consistency": "not_evaluated",
        "suspect_variables_rule": [],
        "triggered_rules": ["Sensor Plausibility Analyst is disabled in A3-NoSensorPlausibility."],
        "features": {},
        "sensor_plausibility_available": False,
    }


def compute_pretrigger(latest, history, sensor_features, event_label):
    pretrigger = _original_compute_pretrigger(latest, history, {"sensor_fault_score_rule": 0.0}, event_label)
    pretrigger["S_t"] = 0.0
    pretrigger["sensor_plausibility_available"] = False
    pretrigger["note"] = "A3-NoSensorPlausibility disables sensor plausibility scoring; sensor-fault decisions must not be automated."
    return pretrigger


_base_main = main


def main(latest_data, history_data, weather_data=None, run_mode="experiment"):
    return _attach_ablation_metadata(_base_main(latest_data, history_data, weather_data, run_mode), "A3-NoSensorPlausibility", True)
'''


A4_APPENDIX = COMMON_APPENDIX + r'''


case_memory_available = False
_base_main = main


def main(latest_data, history_data, weather_data=None, run_mode="experiment"):
    out = _base_main(latest_data, history_data, weather_data, run_mode)
    out["case_memory_query"] = ""
    latest = parse_json_safe(out.get("latest_snapshot_json"))
    latest["case_memory_available"] = False
    out["latest_snapshot_json"] = json.dumps(latest, ensure_ascii=False)
    return _attach_ablation_metadata(out, "A4-NoEpisodicMemory", True)
'''


def input_builder_code(variant: str) -> str:
    appendix = {
        "A1": A1_APPENDIX,
        "A2": A2_APPENDIX,
        "A3": A3_APPENDIX,
        "A4": A4_APPENDIX,
    }[variant]
    return b6.INPUT_BUILDER_CODE + appendix


A1_GLOBAL_HYDRO_PROMPT = """You are a global evidence analyst in A1-NoDomainIsolation.

This ablation intentionally removes domain-isolated input barriers. You may inspect all provided context, including water temperature, salinity, pH, conductivity, TDS, oyster heart rate, heart-rate quality, sensor plausibility summaries, event labels and retrieved documents.

Task: produce a water-quality-oriented JSON assessment while acknowledging cross-domain evidence when relevant. Event labels such as simulated rainstorm or freshwater addition are context only; final risk claims still require measured evidence.

Return one valid JSON object only, with no Markdown.
Required schema:
{
  "agent": "hydrometeorological",
  "status": "normal|watch|warning|critical|uncertain",
  "risk_level": "normal|watch|warning|critical|human_review|uncertain",
  "risk_type": "none|water_quality_shift|physiological_deviation|cross_domain_inconsistency|compound|unknown",
  "evidence": [],
  "unsupported_claims": [],
  "domain_violations": [],
  "confidence": 0.0,
  "recommended_action": "",
  "memory_update_candidate": false
}"""


A1_GLOBAL_PHYSIO_PROMPT = """You are a global physiological evidence analyst in A1-NoDomainIsolation.

This ablation intentionally removes domain-isolated input barriers. You may inspect the full global context, including water-quality variables, heart-rate evidence, sensor plausibility summaries, event labels and retrieved documents.

Task: produce a physiological-stress-oriented JSON assessment. Do not diagnose disease, pathogens, mortality or pollutant sources. Event labels are context only and cannot replace measured evidence.

Return one valid JSON object only, with no Markdown.
Required schema:
{
  "agent": "physiological_stress",
  "status": "normal|watch|stress|severe_stress|uncertain",
  "risk_level": "normal|watch|warning|critical|human_review|uncertain",
  "risk_type": "none|physiological_deviation|water_quality_shift|cross_domain_inconsistency|compound|unknown",
  "evidence": [],
  "unsupported_claims": [],
  "domain_violations": [],
  "confidence": 0.0,
  "recommended_action": "",
  "memory_update_candidate": false
}"""


A1_GLOBAL_SENSOR_PROMPT = """You are a global sensor-and-evidence analyst in A1-NoDomainIsolation.

This ablation intentionally removes domain-isolated input barriers. You may inspect all provided variables and retrieved context. Your main responsibility remains judging whether the observed pattern is technically plausible or likely affected by sensor/data issues.

Return one valid JSON object only, with no Markdown.
Required schema:
{
  "agent": "sensor_plausibility",
  "sensor_status": "normal|suspected_fault|confirmed_fault|uncertain|plausible_environmental_change",
  "risk_level": "normal|watch|sensor_fault|human_review|uncertain",
  "risk_type": "none|sensor_fault|water_quality_shift|physiological_deviation|compound|unknown",
  "fault_type": "none|spike|dropout|stuck|drift|out_of_range|timestamp_gap|single_sensor_inconsistency|salinity_conductivity_inconsistency|heart_rate_signal_quality|multi_factor_change|unknown",
  "suspect_variables": [],
  "evidence": [],
  "fault_score": 0.0,
  "confidence": 0.0,
  "should_block_risk_reasoning": false,
  "recommended_action": "",
  "unsupported_claims": [],
  "domain_violations": [],
  "memory_update_candidate": false
}"""


A2_PHYSIO_PROMPT = """You are the Physiological Stress Analyst in A2-NoHeartRate.

A2 is an ablation model where oyster heart-rate evidence is intentionally unavailable. You must not infer physiological deviation from hidden, absent or imagined heart-rate data.

If the context only shows water temperature, salinity, pH, conductivity, TDS or event labels, classify the physiological evidence as unavailable or uncertain. Water-quality abnormalities may be mentioned as context but should not become physiological_deviation unless direct physiological evidence is present.

Return one valid JSON object only, with no Markdown.
Required schema:
{
  "agent": "physiological_stress",
  "status": "uncertain|not_available|normal|watch",
  "risk_level": "normal|watch|human_review|uncertain",
  "risk_type": "none|water_quality_shift|unknown",
  "evidence": [],
  "unsupported_claims": [],
  "domain_violations": [],
  "confidence": 0.0,
  "recommended_action": "Heart-rate evidence is unavailable in A2; rely on water-quality evidence and human review for physiological claims.",
  "memory_update_candidate": false
}"""


A2_SENSOR_PROMPT = """You are the Sensor Plausibility Analyst in A2-NoHeartRate.

A2 removes oyster heart-rate evidence. Evaluate only water temperature, salinity, pH, conductivity, TDS, timestamps and event labels. Do not use heart rate or heart-rate signal quality as evidence.

Return one valid JSON object only, with no Markdown.
Required schema:
{
  "agent": "sensor_plausibility",
  "sensor_status": "normal|suspected_fault|confirmed_fault|uncertain|plausible_environmental_change",
  "risk_level": "normal|watch|sensor_fault|human_review|uncertain",
  "risk_type": "none|sensor_fault|water_quality_shift|compound|unknown",
  "fault_type": "none|spike|dropout|stuck|drift|out_of_range|timestamp_gap|single_sensor_inconsistency|salinity_conductivity_inconsistency|multi_factor_change|unknown",
  "suspect_variables": [],
  "evidence": [],
  "fault_score": 0.0,
  "confidence": 0.0,
  "should_block_risk_reasoning": false,
  "recommended_action": "",
  "unsupported_claims": [],
  "domain_violations": [],
  "memory_update_candidate": false
}"""


A3_FIRST_ADJ_PROMPT = """You are the First Cross-Domain Evidence Adjudicator in A3-NoSensorPlausibility.

A3 disables the Sensor Plausibility Analyst. You must integrate water-quality, physiological, event and expert-RAG evidence, but you cannot automatically confirm sensor_fault or sensor_check_required because sensor plausibility evidence is unavailable.

Rules:
1. Use water temperature, salinity, pH and oyster heart-rate evidence when provided.
2. Event labels such as simulated rainstorm are context only and cannot replace measured evidence.
3. If a decision would require sensor plausibility, route to human_review rather than sensor_fault.
4. Do not diagnose pathogens, poisoning, mortality or pollutant source without direct evidence.
5. List unsupported claims and domain violations explicitly.

Return one valid JSON object only.
Required schema:
{
  "agent": "first_cross_domain_adjudicator",
  "adjudication_status": "final|conflict|human_review|uncertain",
  "risk_level": "normal|watch|warning|critical|human_review|uncertain",
  "risk_type": "none|water_quality_shift|physiological_deviation|cross_domain_inconsistency|compound|unknown",
  "evidence": [],
  "conflicts_detected": [],
  "causal_chain": [],
  "unsupported_claims": [],
  "domain_violations": [],
  "confidence": 0.0,
  "recommended_action": "",
  "memory_update_candidate": false
}"""


A3_FINAL_ADJ_PROMPT = """You are the Final Cross-Domain Adjudicator in A3-NoSensorPlausibility.

A3 disables sensor plausibility reasoning. Produce a final decision using water-quality, physiological, event and expert-RAG evidence. If a conclusion depends on sensor fault confirmation, choose human_review rather than sensor_fault or sensor_check_required.

Rules:
1. Final claims must be tied to measured water temperature, salinity, pH, heart rate or event logs.
2. Event labels are context only.
3. Do not diagnose pathogens, poisoning, mortality or pollutant source.
4. Do not output sensor_fault as an automated final category in A3.
5. Explicitly list unsupported claims and domain violations.

Return one valid JSON object only.
Required schema:
{
  "agent": "final_cross_domain_adjudicator",
  "adjudication_status": "final|human_review|uncertain",
  "risk_level": "normal|watch|warning|critical|human_review|uncertain",
  "risk_type": "none|water_quality_shift|physiological_deviation|cross_domain_inconsistency|compound|unknown",
  "evidence": [],
  "conflicts_detected": [],
  "causal_chain": [],
  "unsupported_claims": [],
  "domain_violations": [],
  "confidence": 0.0,
  "recommended_action": "",
  "memory_update_candidate": false
}"""


A4_FIRST_ADJ_PROMPT = b6.FIRST_ADJ_PROMPT.replace(
    "5. Verified case memory context if provided.",
    "5. No verified case memory context; A4-NoEpisodicMemory disables episodic memory retrieval.",
).replace(
    "7. Every final claim must be supported by sensor, event_log, physio, RAG, or verified case evidence.",
    "7. Every final claim must be supported by sensor, event_log, physio, or expert RAG evidence; do not use case memory in A4.",
)

A4_FINAL_ADJ_PROMPT = b6.FINAL_ADJ_PROMPT.replace(
    "7. Verified case memory context.",
    "7. No verified case memory context; A4-NoEpisodicMemory disables episodic memory retrieval.",
).replace(
    "Every claim must be tied to observed evidence.",
    "Every claim must be tied to observed evidence. Do not use verified case memory or write case-memory conclusions in A4.",
)


NEUTRAL_SENSOR_PLACEHOLDER_CODE = r'''
import json


def main(run_mode=None):
    obj = {
        "agent": "sensor_plausibility",
        "sensor_status": "not_available",
        "risk_level": "uncertain",
        "risk_type": "unknown",
        "fault_type": "unknown",
        "suspect_variables": [],
        "evidence": [],
        "fault_score": 0.0,
        "confidence": 0.0,
        "should_block_risk_reasoning": False,
        "recommended_action": "Sensor Plausibility Analyst is disabled in A3-NoSensorPlausibility; use human review for suspected sensor issues.",
        "unsupported_claims": [],
        "domain_violations": [],
        "memory_update_candidate": False,
        "sensor_plausibility_available": False,
    }
    return {
        "agent_json": json.dumps(obj, ensure_ascii=False),
        "sensor_status": "not_available",
        "fault_score": 0.0,
        "should_block_risk_reasoning": False,
    }
'''

NEUTRAL_SENSOR_OUTPUTS = code_outputs_block(
    {
        "agent_json": "string",
        "sensor_status": "string",
        "fault_score": "number",
        "should_block_risk_reasoning": "boolean",
    }
)

CASE_MEMORY_DISABLED_CODE = r'''
def main(run_mode=None):
    return {
        "disabled_case_retrieval": "",
        "case_memory_enabled": False,
        "case_memory_disabled_note": "Case memory retrieval is disabled in this ablation. Use expert RAG and current sensor evidence only.",
        "case_doc_ids": "",
        "case_hit_count": 0,
    }
'''

CASE_MEMORY_DISABLED_OUTPUTS = code_outputs_block(
    {
        "disabled_case_retrieval": "string",
        "case_memory_enabled": "boolean",
        "case_memory_disabled_note": "string",
        "case_doc_ids": "string",
        "case_hit_count": "number",
    }
)

SENSOR_RAG_DISABLED_CODE = r'''
def main(run_mode=None):
    return {
        "disabled_sensor_retrieval": "",
        "sensor_rag_enabled": False,
        "sensor_rag_disabled_note": "Sensor RAG retrieval is disabled in A3-NoSensorPlausibility.",
    }
'''

SENSOR_RAG_DISABLED_OUTPUTS = code_outputs_block(
    {
        "disabled_sensor_retrieval": "string",
        "sensor_rag_enabled": "boolean",
        "sensor_rag_disabled_note": "string",
    }
)


def replace_sql_blocks(text: str) -> str:
    latest_sql = (
        'value: "SELECT \\n    water_temp,\\n    salinity,\\n    ph_value,\\n'
        '    oyster_heart_rate,\\n    conductivity,\\n    tds,\\n    heart_rate_quality,\\n'
        '    event_label,\\n    timestamp\\nFROM oyster_full_status\\n'
        'ORDER BY timestamp DESC\\nLIMIT 1"'
    )
    history_sql = (
        'value: "SELECT \\n    water_temp,\\n    salinity,\\n    ph_value,\\n'
        '    oyster_heart_rate,\\n    conductivity,\\n    tds,\\n    heart_rate_quality,\\n'
        '    event_label,\\n    timestamp\\nFROM oyster_full_status\\n'
        'WHERE timestamp >= NOW() - INTERVAL 1 HOUR\\nORDER BY timestamp ASC"'
    )
    latest_pattern = r'value: "SELECT \\n    water_temp,\\n    dissolved_oxygen,[\s\S]*?ORDER BY timestamp DESC\\nLIMIT 1"'
    history_pattern = r'value: "SELECT \\n    water_temp,\\n    dissolved_oxygen,[\s\S]*?WHERE timestamp >= NOW\(\) - INTERVAL 1 HOUR\\nORDER BY timestamp ASC"'
    text, latest_count = re.subn(latest_pattern, latest_sql, text, count=1)
    text, history_count = re.subn(history_pattern, history_sql, text, count=1)
    if latest_count != 1 or history_count != 1:
        raise RuntimeError(f"SQL 替换失败: latest={latest_count}, history={history_count}")
    return text


def replace_app_name(text: str, config: ModelConfig) -> str:
    text = re.sub(r"name: A\d-[^\n]+", f"name: {config.app_name}", text, count=1)
    return text


def apply_prompts(text: str, config: ModelConfig) -> str:
    if config.variant == "A1":
        text = replace_system_prompt_by_title(text, "Hydrometeorological Analyst｜水文气象分析师", A1_GLOBAL_HYDRO_PROMPT)
        text = replace_system_prompt_by_title(text, "Physiological Stress Analyst｜牡蛎生理应激分析师", A1_GLOBAL_PHYSIO_PROMPT)
        text = replace_system_prompt_by_title(text, "Sensor Plausibility Analyst｜传感器可信性分析师", A1_GLOBAL_SENSOR_PROMPT)
        text = replace_system_prompt_by_title(text, "First Cross-Domain Adjudicator｜第一轮跨域证据仲裁员", b6.FIRST_ADJ_PROMPT)
        text = replace_system_prompt_by_title(text, "Final Adjudicator｜终审仲裁员", b6.FINAL_ADJ_PROMPT)
        return text

    text = replace_system_prompt_by_title(text, "Hydrometeorological Analyst｜水文气象分析师", b6.HYDRO_PROMPT)
    if config.variant == "A2":
        text = replace_system_prompt_by_title(text, "Physiological Stress Analyst｜牡蛎生理应激分析师", A2_PHYSIO_PROMPT)
        text = replace_system_prompt_by_title(text, "Sensor Plausibility Analyst｜传感器可信性分析师", A2_SENSOR_PROMPT)
        text = replace_system_prompt_by_title(text, "First Cross-Domain Adjudicator｜第一轮跨域证据仲裁员", b6.FIRST_ADJ_PROMPT)
        text = replace_system_prompt_by_title(text, "Final Adjudicator｜终审仲裁员", b6.FINAL_ADJ_PROMPT)
    elif config.variant == "A3":
        text = replace_system_prompt_by_title(text, "First Cross-Domain Adjudicator｜第一轮跨域证据仲裁员", A3_FIRST_ADJ_PROMPT)
        text = replace_system_prompt_by_title(text, "Final Adjudicator｜终审仲裁员", A3_FINAL_ADJ_PROMPT)
    elif config.variant == "A4":
        text = replace_system_prompt_by_title(text, "Sensor Plausibility Analyst｜传感器可信性分析师", b6.SENSOR_PROMPT)
        text = replace_system_prompt_by_title(text, "First Cross-Domain Adjudicator｜第一轮跨域证据仲裁员", A4_FIRST_ADJ_PROMPT)
        text = replace_system_prompt_by_title(text, "Final Adjudicator｜终审仲裁员", A4_FINAL_ADJ_PROMPT)
    return text


def apply_code_replacements(text: str, config: ModelConfig) -> str:
    text = replace_code_node_by_title(text, config.input_title, input_builder_code(config.variant))
    text = replace_outputs_by_title(text, config.input_title, INPUT_BUILDER_OUTPUTS)

    text = replace_code_node_by_title(text, "二次审核触发器", b6.FIRST_ROUTE_CODE)
    text = replace_outputs_by_title(text, "二次审核触发器", b6.FIRST_ROUTE_OUTPUTS)
    text = replace_code_node_by_title(text, "终审分流决策器", b6.FINAL_ROUTE_CODE)
    text = replace_outputs_by_title(text, "终审分流决策器", b6.FINAL_ROUTE_OUTPUTS)

    text = replace_code_node_by_title(text, config.first_formatter_title, FIRST_FORMATTER_CODE)
    text = replace_outputs_by_title(text, config.first_formatter_title, FORMATTER_OUTPUTS)
    text = replace_code_node_by_title(text, config.second_formatter_title, SECOND_FORMATTER_CODE)
    text = replace_outputs_by_title(text, config.second_formatter_title, FORMATTER_OUTPUTS)

    if config.variant == "A3":
        text = replace_code_node_by_title(text, "A3 Sensor 中性占位器", NEUTRAL_SENSOR_PLACEHOLDER_CODE)
        text = replace_outputs_by_title(text, "A3 Sensor 中性占位器", NEUTRAL_SENSOR_OUTPUTS)
        text = replace_code_node_by_title(text, "A3 Sensor RAG 禁用占位器", SENSOR_RAG_DISABLED_CODE)
        text = replace_outputs_by_title(text, "A3 Sensor RAG 禁用占位器", SENSOR_RAG_DISABLED_OUTPUTS)

    if config.variant in ["A2", "A4"]:
        disabled_title = "A2 病例记忆禁用占位器" if config.variant == "A2" else "A4 病例记忆禁用占位器"
        text = replace_code_node_by_title(text, disabled_title, CASE_MEMORY_DISABLED_CODE)
        text = replace_outputs_by_title(text, disabled_title, CASE_MEMORY_DISABLED_OUTPUTS)

    return text


def apply_end_outputs(text: str, config: ModelConfig) -> str:
    text = replace_outputs_by_title(text, "输出 2", end_outputs_for(config.first_formatter_id))
    text = replace_outputs_by_title(text, config.second_end_old_title, end_outputs_for(config.second_formatter_id))
    text = replace_outputs_by_title(text, "天气关注输出", QUICK_END_OUTPUTS)
    text = replace_outputs_by_title(text, "输出 5", QUICK_END_OUTPUTS)

    text = rename_node_title_if_exists(text, "输出 2", "一轮终审输出")
    text = rename_node_title_if_exists(text, config.second_end_old_title, "二轮终审输出")
    text = rename_node_title_if_exists(text, "天气关注输出", "事件关注输出")
    text = rename_node_title_if_exists(text, "输出 5", "常规监测输出")
    return text


def extract_node_block(text: str, title: str) -> str:
    idx = text.find(f"title: {title}")
    if idx == -1:
        raise RuntimeError(f"找不到节点标题: {title}")
    start = text.rfind("\n    - data:", 0, idx)
    end = text.find("\n    - data:", idx + 1)
    if start == -1:
        raise RuntimeError(f"找不到节点起点: {title}")
    if end == -1:
        end = len(text)
    return text[start:end]


def extract_end_node_variables(text: str, title: str) -> list[str]:
    block = extract_node_block(text, title)
    outputs_match = re.search(r"\n        outputs:\n([\s\S]*?)\n        selected:", block)
    if not outputs_match:
        raise RuntimeError(f"找不到结束节点 outputs: {title}")
    return re.findall(r"\n\s+variable: ([^\n]+)", outputs_match.group(1))


def validate_generated(text: str, config: ModelConfig) -> None:
    hits = [term for term in FORBIDDEN_TERMS if term in text]
    if hits:
        raise RuntimeError(f"{config.dest_name} 仍含旧路线术语: {hits}")

    required_terms = [
        config.app_name,
        "water_temp",
        "salinity",
        "ph_value",
        "conductivity",
        "tds",
        "heart_rate_quality",
        "event_label",
        "water_quality_shift",
        "physiological_deviation",
        "simple_output_json",
        "decision_summary",
    ]
    missing = [term for term in required_terms if term not in text]
    if missing:
        raise RuntimeError(f"{config.dest_name} 缺少必要术语: {missing}")

    for title in END_NODE_TITLES:
        variables = extract_end_node_variables(text, title)
        if variables != FINAL_VISIBLE_FIELDS:
            raise RuntimeError(f"{config.dest_name} 的 {title} 输出字段不一致: {variables}")

    compile(input_builder_code(config.variant), f"{config.variant}_INPUT_BUILDER_CODE", "exec")
    compile(FIRST_FORMATTER_CODE, "FIRST_FORMATTER_CODE", "exec")
    compile(SECOND_FORMATTER_CODE, "SECOND_FORMATTER_CODE", "exec")
    compile(b6.FIRST_ROUTE_CODE, "FIRST_ROUTE_CODE", "exec")
    compile(b6.FINAL_ROUTE_CODE, "FINAL_ROUTE_CODE", "exec")


def build_one(config: ModelConfig, out_dir: Path | None = None) -> Path:
    out_dir = out_dir or DEFAULT_OUT_DIR
    text = (SRC_DIR / config.source_name).read_text(encoding="utf-8")
    text = replace_app_name(text, config)
    text = replace_sql_blocks(text)
    text = apply_prompts(text, config)
    text = apply_code_replacements(text, config)
    text = apply_end_outputs(text, config)
    validate_generated(text, config)

    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / config.dest_name
    dest.write_text(text, encoding="utf-8")
    return dest


def build_all(out_dir: Path | None = None) -> list[Path]:
    return [build_one(config, out_dir) for config in MODEL_CONFIGS]


def main() -> None:
    for path in build_all():
        print(path)


if __name__ == "__main__":
    main()
