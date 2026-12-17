from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "基线模型和消融模型" / "DI-MAS-B6-v0.2 (3).yml"
OUT_DIR = ROOT / "基线模型和消融模型" / "改进模型"
DEST = OUT_DIR / "DI-MAS-B6-v0.4-audited-unified-outputs.yml"


def q(value: str) -> str:
    """把普通 Python 字符串转成 YAML 双引号可接受的单行字符串。"""
    return json.dumps(value, ensure_ascii=False)


def replace_between(text: str, start: int, end: int, replacement: str) -> str:
    return text[:start] + replacement + text[end:]


def replace_code_node_by_title(text: str, title: str, code: str) -> str:
    title_idx = text.find(f"title: {title}")
    if title_idx == -1:
        raise RuntimeError(f"找不到代码节点标题: {title}")

    code_key = "\n        code: "
    code_idx = text.rfind(code_key, 0, title_idx)
    if code_idx == -1:
        raise RuntimeError(f"在标题前找不到 code 字段: {title}")

    value_start = code_idx + len(code_key)
    code_lang_idx = text.find("\n        code_language:", value_start)
    if code_lang_idx == -1 or code_lang_idx > title_idx:
        raise RuntimeError(f"找不到 code_language 边界: {title}")

    return replace_between(text, value_start, code_lang_idx, q(code))


def replace_system_prompt_by_title(text: str, title: str, prompt: str) -> str:
    title_idx = text.find(f"title: {title}")
    if title_idx == -1:
        raise RuntimeError(f"找不到 LLM 节点标题: {title}")

    role_idx = text.rfind("\n          role: system", 0, title_idx)
    if role_idx == -1:
        raise RuntimeError(f"在标题前找不到 system prompt: {title}")

    text_key = "\n          text: "
    text_idx = text.find(text_key, role_idx, title_idx)
    if text_idx == -1:
        raise RuntimeError(f"找不到 system prompt text 字段: {title}")

    value_start = text_idx + len(text_key)
    next_prompt_idx = text.find("\n        - id:", value_start)
    if next_prompt_idx == -1 or next_prompt_idx > title_idx:
        raise RuntimeError(f"找不到 system prompt 结束边界: {title}")

    return replace_between(text, value_start, next_prompt_idx, q(prompt))


def replace_outputs_by_title(text: str, title: str, outputs_block: str) -> str:
    title_idx = text.find(f"title: {title}")
    if title_idx == -1:
        raise RuntimeError(f"找不到输出节点标题: {title}")

    outputs_idx = text.rfind("\n        outputs:\n", 0, title_idx)
    if outputs_idx == -1:
        raise RuntimeError(f"在标题前找不到 outputs 字段: {title}")

    selected_idx = text.find("\n        selected:", outputs_idx, title_idx)
    if selected_idx == -1:
        raise RuntimeError(f"找不到 outputs 结束边界: {title}")

    return replace_between(text, outputs_idx, selected_idx, "\n        outputs:\n" + outputs_block)


def rename_node_title(text: str, old_title: str, new_title: str) -> str:
    old = f"title: {old_title}"
    new = f"title: {new_title}"
    if old not in text:
        raise RuntimeError(f"找不到需要重命名的节点标题: {old_title}")
    return text.replace(old, new, 1)


INPUT_BUILDER_CODE = r'''
import json
from datetime import datetime


def parse_any(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        if "result" in value:
            return parse_any(value.get("result"))
        if "data" in value:
            return parse_any(value.get("data"))
        return [value]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parse_any(parsed)
        except Exception:
            return []
    return []


def parse_timestamp(value):
    if not value:
        return datetime.min
    text = str(value).replace("T", " ").replace("Z", "")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(text[:19], fmt)
        except Exception:
            pass
    return datetime.min


def to_float(value):
    try:
        if value is None or value == "":
            return None
        return float(value)
    except Exception:
        return None


def safe_value(row, key, default=None):
    if not isinstance(row, dict):
        return default
    return row.get(key, default)


def latest_float(row, key):
    return to_float(safe_value(row, key))


def variable_series(history, key):
    values = []
    for row in history:
        if isinstance(row, dict):
            values.append(to_float(row.get(key)))
    return values


def mean(values):
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None


def std(values):
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return 0.0
    m = sum(vals) / len(vals)
    return (sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5


def slope(values):
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return 0.0
    return vals[-1] - vals[0]


def first_existing(row, keys, default=None):
    if not isinstance(row, dict):
        return default
    for key in keys:
        if key in row and row.get(key) not in [None, ""]:
            return row.get(key)
    return default


def event_text(latest, weather_data=None):
    labels = []
    for key in ["event_label", "event_type", "event_note", "experiment_event", "scenario_label"]:
        val = first_existing(latest, [key])
        if val:
            labels.append(str(val))
    if weather_data:
        labels.append("optional_weather_context_available")
    return "; ".join(labels) if labels else "none"


def event_score(event_label):
    text = str(event_label or "").lower()
    keywords = [
        "rainstorm", "heavy_rain", "freshwater", "simulated_rain",
        "暴雨", "大雨", "淡水", "模拟降雨", "换水", "加水"
    ]
    return 0.30 if any(k in text for k in keywords) else 0.0


def build_sensor_features(latest, history):
    variables = {
        "water_temp": {"unit": "C", "hard_min": 0, "hard_max": 40, "spike_abs": 2.0, "stuck_eps": 0.05},
        "salinity": {"unit": "ppt", "hard_min": 0, "hard_max": 50, "spike_abs": 3.0, "stuck_eps": 0.05},
        "ph_value": {"unit": "", "hard_min": 0, "hard_max": 14, "spike_abs": 0.35, "stuck_eps": 0.02},
        "oyster_heart_rate": {"unit": "bpm", "hard_min": 0, "hard_max": 180, "spike_abs": 35.0, "stuck_eps": 0.5},
        "conductivity": {"unit": "mS/cm", "hard_min": 0, "hard_max": 100, "spike_abs": 10.0, "stuck_eps": 0.05},
        "tds": {"unit": "mg/L", "hard_min": 0, "hard_max": 100000, "spike_abs": 5000.0, "stuck_eps": 1.0},
        "heart_rate_quality": {"unit": "score", "hard_min": 0, "hard_max": 1, "spike_abs": 0.6, "stuck_eps": 0.0},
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

        missing_rate = 1 - len(values) / total_rows
        previous_val = values[-2] if len(values) >= 2 else None
        delta = latest_val - previous_val if latest_val is not None and previous_val is not None else None

        out_of_range = False
        if latest_val is not None:
            out_of_range = latest_val < cfg["hard_min"] or latest_val > cfg["hard_max"]

        spike_flag = delta is not None and abs(delta) >= cfg["spike_abs"]
        if spike_flag:
            changed_variables.append(var)

        recent_values = values[-8:]
        stuck_flag = len(recent_values) >= 6 and max(recent_values) - min(recent_values) <= cfg["stuck_eps"]

        zero_suspicious = latest_val == 0 and var in ["water_temp", "salinity", "ph_value", "oyster_heart_rate"]
        low_hr_quality = var == "heart_rate_quality" and latest_val is not None and latest_val < 0.5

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
        if zero_suspicious:
            triggered_rules.append(f"{var}: zero_suspicious=true")
            suspect_variables.append(var)
        if low_hr_quality:
            triggered_rules.append(f"{var}: low heart-rate signal quality")
            suspect_variables.append("oyster_heart_rate")

        features[var] = {
            "latest": latest_val,
            "previous": previous_val,
            "delta": delta,
            "missing_rate": round(missing_rate, 3),
            "out_of_range": out_of_range,
            "spike_flag": spike_flag,
            "stuck_flag": stuck_flag,
            "zero_suspicious": zero_suspicious,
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
        if f["zero_suspicious"]:
            score += 0.25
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


def compute_pretrigger(latest, history, sensor_features, event_label):
    Q_t = 0.0
    P_t = 0.0
    S_t = float(sensor_features.get("sensor_fault_score_rule", 0.0) or 0.0)
    C_t = event_score(event_label)

    temp = latest_float(latest, "water_temp")
    salinity = latest_float(latest, "salinity")
    ph = latest_float(latest, "ph_value")
    hr = latest_float(latest, "oyster_heart_rate")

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

    hr_values = [v for v in variable_series(history, "oyster_heart_rate") if v is not None]
    hr_z = None
    if hr is not None and len(hr_values) >= 6:
        m = mean(hr_values)
        s = std(hr_values)
        if s and s > 1e-6:
            hr_z = (hr - m) / s
            if abs(hr_z) >= 3:
                P_t = 0.70
            elif abs(hr_z) >= 2:
                P_t = 0.40

    R_pre = min(1.0, 0.40 * Q_t + 0.35 * P_t + 0.20 * S_t + 0.05 * C_t)
    if R_pre >= 0.60:
        pretrigger_level = "warning"
    elif R_pre >= 0.25 or C_t > 0:
        pretrigger_level = "watch"
    else:
        pretrigger_level = "normal"

    return {
        "Q_t": round(Q_t, 3),
        "P_t": round(P_t, 3),
        "S_t": round(S_t, 3),
        "event_context_score": round(C_t, 3),
        "heart_rate_z_score_recent": hr_z,
        "R_pre": round(R_pre, 3),
        "pretrigger_level": pretrigger_level,
        "note": "R_pre is a heuristic trigger score. Event labels provide context only and cannot replace sensor evidence.",
    }


def label_ph(value):
    if value is None:
        return "unknown"
    if value <= 6.8:
        return "strong_pH_shift"
    if value < 7.4:
        return "low_pH_shift"
    if value >= 9.2:
        return "strong_high_pH_shift"
    if value > 8.8:
        return "high_pH_shift"
    return "stable"


def label_salinity(latest, history):
    current = latest_float(latest, "salinity")
    values = [v for v in variable_series(history, "salinity") if v is not None]
    delta = current - values[0] if current is not None and len(values) >= 2 else None
    if current is None:
        return "unknown"
    if current <= 8:
        return "very_low"
    if current < 12:
        return "low"
    if current >= 35:
        return "very_high"
    if current > 32:
        return "high"
    if delta is not None and delta <= -3:
        return "abnormal_drop"
    if delta is not None and delta >= 3:
        return "abnormal_rise"
    return "stable"


def label_temp(value):
    if value is None:
        return "unknown"
    if value <= 10:
        return "very_low"
    if value < 15:
        return "low"
    if value >= 35:
        return "very_high"
    if value > 32:
        return "high"
    return "stable"


def label_heart_rate(pretrigger):
    z = pretrigger.get("heart_rate_z_score_recent")
    if z is None:
        return "unknown"
    try:
        z = float(z)
    except Exception:
        return "unknown"
    if z >= 3:
        return "strongly_elevated"
    if z >= 2:
        return "elevated"
    if z <= -3:
        return "strongly_depressed"
    if z <= -2:
        return "depressed"
    return "normal"


def label_event_water_consistency(latest, event_label):
    if event_score(event_label) == 0:
        return "not_applicable"
    sal = label_salinity(latest, [])
    ph = label_ph(latest_float(latest, "ph_value"))
    if sal in ["very_low", "low", "abnormal_drop"] or ph in ["strong_pH_shift", "low_pH_shift"]:
        return "event_water_consistent"
    return "event_context_without_sensor_response"


def build_contexts(latest, history, sensor_features, pretrigger, event_label):
    hydro_lines = [
        "WATER_QUALITY_CONTEXT_START",
        "Visible variables: water_temp, salinity, ph_value, conductivity, tds, experiment event label, recent water-quality trends.",
        "Forbidden variables: oyster_heart_rate, non-approved water-quality variables, physiological stress interpretation, disease diagnosis, pathogen diagnosis, final risk labels.",
        "Important: event_label may describe a simulated context such as rainstorm or freshwater addition. Treat it as context only; do not classify risk without sensor evidence.",
        "",
        "Latest water-quality readings:",
        f"timestamp={safe_value(latest, 'timestamp')}",
        f"water_temp={safe_value(latest, 'water_temp')}",
        f"salinity={safe_value(latest, 'salinity')}",
        f"ph_value={safe_value(latest, 'ph_value')}",
        f"conductivity={safe_value(latest, 'conductivity')}",
        f"tds={safe_value(latest, 'tds')}",
        f"event_label={event_label}",
        "",
        "Recent water-quality statistics:",
    ]
    for var in ["water_temp", "salinity", "ph_value", "conductivity", "tds"]:
        vals = [v for v in variable_series(history, var) if v is not None]
        hydro_lines.append(f"{var}: latest={latest_float(latest, var)}, mean={mean(vals)}, std={std(vals)}, slope={slope(vals)}")
    hydro_lines.append("WATER_QUALITY_CONTEXT_END")

    physio_lines = [
        "PHYSIOLOGICAL_STRESS_CONTEXT_START",
        "Visible variables: oyster_heart_rate, heart-rate trend, recent baseline approximation, ph_value, heart_rate_quality.",
        "Forbidden variables: full water-quality variables other than pH, weather causality, disease diagnosis, pathogen diagnosis.",
        "",
        "Latest physiological/pH readings:",
        f"timestamp={safe_value(latest, 'timestamp')}",
        f"oyster_heart_rate={safe_value(latest, 'oyster_heart_rate')}",
        f"heart_rate_quality={safe_value(latest, 'heart_rate_quality')}",
        f"ph_value={safe_value(latest, 'ph_value')}",
        "",
        "Recent physiological/pH statistics:",
    ]
    for var in ["oyster_heart_rate", "ph_value", "heart_rate_quality"]:
        vals = [v for v in variable_series(history, var) if v is not None]
        physio_lines.append(f"{var}: latest={latest_float(latest, var)}, mean={mean(vals)}, std={std(vals)}, slope={slope(vals)}")
    physio_lines.extend([
        "",
        f"recent_heart_rate_z_score={pretrigger.get('heart_rate_z_score_recent')}",
        "PHYSIOLOGICAL_STRESS_CONTEXT_END",
    ])

    sensor_lines = [
        "SENSOR_PLAUSIBILITY_CONTEXT_START",
        "Visible variables: raw sensor readings, conductivity/salinity/TDS consistency, heart-rate quality, missing rate, spike, stuck, out-of-range, cross-sensor consistency.",
        "Forbidden variables: disease labels, final risk labels, hydrometeorological causal conclusions, physiological diagnoses.",
        "",
        f"rule_status={sensor_features.get('rule_status')}",
        f"sensor_fault_score_rule={sensor_features.get('sensor_fault_score_rule')}",
        f"cross_sensor_consistency={sensor_features.get('cross_sensor_consistency')}",
        f"salinity_conductivity_consistency={sensor_features.get('salinity_conductivity_consistency')}",
        f"suspect_variables_rule={sensor_features.get('suspect_variables_rule')}",
        "",
        "Triggered sensor plausibility rules:",
    ]
    if sensor_features.get("triggered_rules"):
        for item in sensor_features["triggered_rules"]:
            sensor_lines.append(f"- {item}")
    else:
        sensor_lines.append("- none")
    sensor_lines.append("SENSOR_PLAUSIBILITY_CONTEXT_END")

    return {
        "hydro_context": "\n".join(hydro_lines),
        "physio_context": "\n".join(physio_lines),
        "sensor_context": "\n".join(sensor_lines),
    }


def build_rag_queries(latest, history, sensor_features, pretrigger, event_label):
    temp_pattern = label_temp(latest_float(latest, "water_temp"))
    salinity_pattern = label_salinity(latest, history)
    ph_pattern = label_ph(latest_float(latest, "ph_value"))
    hr_pattern = label_heart_rate(pretrigger)
    event_water_consistency = label_event_water_consistency(latest, event_label)
    sensor_status = sensor_features.get("rule_status", "unknown")
    cross_sensor_consistency = sensor_features.get("cross_sensor_consistency", "unknown")

    hydro_expert_rag_query = (
        "water-quality context expert knowledge retrieval; "
        f"water_temp_pattern={temp_pattern}; salinity_pattern={salinity_pattern}; "
        f"pH_pattern={ph_pattern}; event_label={event_label}; "
        f"event_water_consistency={event_water_consistency}; "
        f"pretrigger_level={pretrigger.get('pretrigger_level')}; "
        "tags: temperature_shift salinity_shift pH_shift water_quality_shift "
        "simulated_rainstorm freshwater_addition event_context event_water_inconsistency"
    )
    physio_expert_rag_query = (
        "physiological stress expert knowledge retrieval; oyster_heart_rate; "
        f"heart_rate_pattern={hr_pattern}; recent_heart_rate_z_score={pretrigger.get('heart_rate_z_score_recent')}; "
        f"ph_value={latest_float(latest, 'ph_value')}; pH_pattern={ph_pattern}; "
        "tags: heart_rate_elevation heart_rate_depression unstable_heart_rate "
        "baseline_deviation pH_associated_stress handling_recovery infrared_heart_rate CNY70"
    )
    sensor_expert_rag_query = (
        "sensor plausibility expert knowledge retrieval; data quality control; marine sensor QC; "
        f"sensor_rule_status={sensor_status}; sensor_fault_score_rule={sensor_features.get('sensor_fault_score_rule')}; "
        f"cross_sensor_consistency={cross_sensor_consistency}; "
        f"salinity_conductivity_consistency={sensor_features.get('salinity_conductivity_consistency')}; "
        f"suspect_variables={sensor_features.get('suspect_variables_rule')}; "
        "tags: missing_rate out_of_range spike_flag stuck_flag zero_suspicious timestamp_gap "
        "single_sensor_jump multi_sensor_coherent_change sensor_fault conductivity salinity TDS CNY70 heart_rate_quality"
    )
    adjudicator_expert_rag_query = (
        "cross-domain adjudication expert knowledge retrieval; evidence hierarchy; unsupported claims; "
        "domain violations; sensor-first blocking rule; human review routing; verified case interpretation; "
        f"temperature_pattern={temp_pattern}; salinity_pattern={salinity_pattern}; pH_pattern={ph_pattern}; "
        f"heart_rate_pattern={hr_pattern}; event_water_consistency={event_water_consistency}; "
        f"sensor_plausibility={sensor_status}; cross_sensor_consistency={cross_sensor_consistency}; "
        f"pretrigger_level={pretrigger.get('pretrigger_level')}; "
        "tags: hydro_physio_conflict event_water_inconsistency sensor_check_required human_review "
        "AUTO_FINAL unsupported_claims domain_violations memory_update_candidate"
    )
    case_memory_query = (
        "oyster aquaculture verified case retrieval; "
        f"temperature_pattern={temp_pattern}; salinity_pattern={salinity_pattern}; pH_pattern={ph_pattern}; "
        f"heart_rate_pattern={hr_pattern}; event_label={event_label}; "
        f"event_water_consistency={event_water_consistency}; sensor_plausibility={sensor_status}; "
        f"cross_sensor_consistency={cross_sensor_consistency}; pretrigger_level={pretrigger.get('pretrigger_level')}"
    )
    return {
        "hydro_expert_rag_query": hydro_expert_rag_query,
        "physio_expert_rag_query": physio_expert_rag_query,
        "sensor_expert_rag_query": sensor_expert_rag_query,
        "adjudicator_expert_rag_query": adjudicator_expert_rag_query,
        "case_memory_query": case_memory_query,
    }


def build_weather_watch_context(latest, event_label, pretrigger):
    return (
        "EVENT_CONTEXT_WATCH\n"
        "Current sensor readings did not trigger a warning, but an experiment event label is present.\n"
        f"event_label={event_label}\n"
        f"pretrigger_level={pretrigger.get('pretrigger_level')}\n"
        "Recommended action: keep monitoring and do not classify this as a confirmed aquaculture risk unless sensor changes appear."
    )


def build_quick_output(latest_snapshot, pretrigger, sensor_features, event_label, run_mode, weather_watch_only, should_run_full_agents):
    if weather_watch_only:
        final_route = "EVENT_WATCH"
        risk_level = "watch"
        risk_type = "none"
        confidence = 0.70
        decision_summary = (
            "事件标签提示可能存在降雨或淡水输入情境，但当前传感器证据不足以判定为养殖风险；"
            "应继续观察盐度、pH、水温和心率的后续变化。"
        )
        recommended_action = "记录事件标签和加水/换水时间，继续监测后续窗口，不要仅凭天气标签下结论。"
        final_display_message = "当前为事件关注状态：有事件背景，但尚无足够传感器证据支持风险判定。"
    elif should_run_full_agents:
        final_route = "FULL_AGENT_PENDING"
        risk_level = pretrigger.get("pretrigger_level", "watch")
        risk_type = "unknown"
        confidence = 0.50
        decision_summary = "预触发规则建议进入完整多智能体分析，本快速输出仅作为兜底记录。"
        recommended_action = "等待水质、生理、传感器可信性和仲裁智能体完成分析。"
        final_display_message = "完整多智能体分析正在进行或应当进行。"
    else:
        final_route = "ROUTINE_MONITORING"
        risk_level = "normal"
        risk_type = "none"
        confidence = 0.75
        decision_summary = "当前预触发评分未达到多智能体分析阈值，维持常规连续监测。"
        recommended_action = "保持常规监测，并在盐度、pH、水温或心率出现连续异常时重新触发分析。"
        final_display_message = "当前未触发风险分析，系统保持常规监测。"

    simple_output = {
        "final_route": final_route,
        "risk_level": risk_level,
        "risk_type": risk_type,
        "confidence": confidence,
        "decision_summary": decision_summary,
        "recommended_action": recommended_action,
    }
    final_output = {
        **simple_output,
        "final_display_message": final_display_message,
        "run_mode": run_mode,
        "event_label": event_label,
        "latest_snapshot": latest_snapshot,
        "pretrigger": pretrigger,
        "sensor_rule_status": sensor_features.get("rule_status"),
        "sensor_fault_score_rule": sensor_features.get("sensor_fault_score_rule"),
        "note": "This is a quick-path output. Event labels are context only and do not replace sensor evidence.",
    }
    return {
        "quick_final_route": final_route,
        "quick_risk_level": risk_level,
        "quick_risk_type": risk_type,
        "quick_confidence": confidence,
        "quick_decision_summary": decision_summary,
        "quick_recommended_action": recommended_action,
        "quick_final_display_message": final_display_message,
        "quick_simple_output_json": json.dumps(simple_output, ensure_ascii=False),
        "quick_final_output_json": json.dumps(final_output, ensure_ascii=False),
    }


def main(latest_data, history_data, weather_data=None, run_mode="experiment"):
    run_mode = str(run_mode or "experiment").strip().lower()
    if run_mode not in ["experiment", "production"]:
        run_mode = "experiment"

    latest_records = parse_any(latest_data)
    history_records = parse_any(history_data)
    history_records = sorted(history_records, key=lambda r: parse_timestamp(r.get("timestamp")) if isinstance(r, dict) else datetime.min)

    if latest_records:
        latest = latest_records[0]
    elif history_records:
        latest = history_records[-1]
    else:
        latest = {}

    event_label = event_text(latest, weather_data)
    sensor_features = build_sensor_features(latest, history_records)
    pretrigger = compute_pretrigger(latest, history_records, sensor_features, event_label)

    contexts = build_contexts(latest, history_records, sensor_features, pretrigger, event_label)
    queries = build_rag_queries(latest, history_records, sensor_features, pretrigger, event_label)

    base_should_run_agents = (
        pretrigger.get("pretrigger_level") != "normal"
        or sensor_features.get("rule_status") in ["suspected_fault", "confirmed_fault", "plausible_environmental_change"]
    )

    weather_watch_only = False
    if run_mode == "production" and not base_should_run_agents and event_score(event_label) > 0:
        weather_watch_only = True

    should_run_full_agents = True if run_mode == "experiment" else base_should_run_agents
    weather_watch_context = build_weather_watch_context(latest, event_label, pretrigger) if weather_watch_only else ""

    latest_snapshot = {
        "timestamp": safe_value(latest, "timestamp"),
        "water_temp": safe_value(latest, "water_temp"),
        "salinity": safe_value(latest, "salinity"),
        "ph_value": safe_value(latest, "ph_value"),
        "conductivity": safe_value(latest, "conductivity"),
        "tds": safe_value(latest, "tds"),
        "oyster_heart_rate": safe_value(latest, "oyster_heart_rate"),
        "heart_rate_quality": safe_value(latest, "heart_rate_quality"),
        "event_label": event_label,
        "history_count": len(history_records),
    }
    quick_output = build_quick_output(
        latest_snapshot,
        pretrigger,
        sensor_features,
        event_label,
        run_mode,
        weather_watch_only,
        should_run_full_agents,
    )

    return {
        "hydro_context": contexts["hydro_context"],
        "physio_context": contexts["physio_context"],
        "sensor_context": contexts["sensor_context"],
        "sensor_feature_json": json.dumps(sensor_features, ensure_ascii=False),
        "hydro_expert_rag_query": queries["hydro_expert_rag_query"],
        "physio_expert_rag_query": queries["physio_expert_rag_query"],
        "sensor_expert_rag_query": queries["sensor_expert_rag_query"],
        "adjudicator_expert_rag_query": queries["adjudicator_expert_rag_query"],
        "case_memory_query": queries["case_memory_query"],
        "latest_snapshot_json": json.dumps(latest_snapshot, ensure_ascii=False),
        "pretrigger_json": json.dumps(pretrigger, ensure_ascii=False),
        "pretrigger_level": pretrigger.get("pretrigger_level", "normal"),
        "run_mode": run_mode,
        "should_run_full_agents": should_run_full_agents,
        "should_run_agents": should_run_full_agents,
        "weather_watch_only": weather_watch_only,
        "weather_watch_context": weather_watch_context,
        **quick_output,
    }
'''


FINAL_ROUTE_CODE = r'''
import json

CONFIDENCE_THRESHOLD = 0.60


def parse_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ["true", "1", "yes", "y"]
    return bool(value)


def parse_json_safe(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return {}
    return {}


def to_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def to_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def normalize_level(value):
    value = str(value or "uncertain").strip()
    if value == "caution":
        return "watch"
    return value


def normalize_type(value):
    value = str(value or "unknown").strip()
    mapping = {
        "salinity_drop": "water_quality_shift",
        "acidification": "water_quality_shift",
        "temperature_extreme": "water_quality_shift",
    }
    return mapping.get(value, value)


def first_nonempty(*values):
    for value in values:
        if value not in [None, ""]:
            return value
    return ""


def main(
    final_json,
    parse_ok,
    risk_level,
    risk_type,
    adjudication_status,
    confidence,
    unsupported_claims_count,
    domain_violations_count,
    memory_update_candidate
):
    obj = parse_json_safe(final_json)
    parse_ok = parse_bool(parse_ok)

    risk_level = normalize_level(first_nonempty(risk_level, obj.get("risk_level"), "uncertain"))
    risk_type = normalize_type(first_nonempty(risk_type, obj.get("risk_type"), "unknown"))
    adjudication_status = str(first_nonempty(adjudication_status, obj.get("adjudication_status"), "uncertain")).strip()
    confidence = to_float(first_nonempty(confidence, obj.get("confidence"), 0.0), 0.0)
    unsupported_count = to_int(unsupported_claims_count, 0)
    domain_violation_count = to_int(domain_violations_count, 0)
    memory_update_candidate = parse_bool(first_nonempty(memory_update_candidate, obj.get("memory_update_candidate"), False))

    reasons = []

    if not parse_ok:
        final_route = "SYSTEM_ERROR"
        reasons.append("Final adjudicator output could not be parsed as valid JSON.")
    elif risk_level == "sensor_fault" or adjudication_status == "sensor_check_required":
        final_route = "SENSOR_CHECK"
        reasons.append(f"Sensor-related final decision: risk_level={risk_level}, adjudication_status={adjudication_status}.")
    elif (
        adjudication_status in ["human_review", "uncertain"]
        or risk_level == "human_review"
        or confidence < CONFIDENCE_THRESHOLD
        or unsupported_count > 0
        or domain_violation_count > 0
    ):
        final_route = "HUMAN_REVIEW"
        if adjudication_status in ["human_review", "uncertain"]:
            reasons.append(f"adjudication_status={adjudication_status}")
        if risk_level == "human_review":
            reasons.append("risk_level=human_review")
        if confidence < CONFIDENCE_THRESHOLD:
            reasons.append(f"confidence={confidence:.3f} < {CONFIDENCE_THRESHOLD}")
        if unsupported_count > 0:
            reasons.append(f"unsupported_claims_count={unsupported_count}")
        if domain_violation_count > 0:
            reasons.append(f"domain_violations_count={domain_violation_count}")
    else:
        final_route = "AUTO_FINAL"
        reasons.append("Final adjudication is parseable, sufficiently confident, and contains no unsupported claims or domain violations.")

    if final_route == "SYSTEM_ERROR":
        should_write_pending_memory = False
    elif final_route in ["SENSOR_CHECK", "HUMAN_REVIEW"]:
        should_write_pending_memory = True
    elif final_route == "AUTO_FINAL":
        should_write_pending_memory = memory_update_candidate and risk_level not in ["normal", "none"]
    else:
        should_write_pending_memory = False

    recommended_action = str(obj.get("recommended_action") or "")
    if not recommended_action:
        if final_route == "SENSOR_CHECK":
            recommended_action = "检查探头、心率传感器固定、线缆、校准和最近原始读数。"
        elif final_route == "HUMAN_REVIEW":
            recommended_action = "人工复核事件日志、传感器原始曲线和必要的水样复测。"
        elif risk_level == "warning":
            recommended_action = "提高监测频率，检查换水、加水、打氧、过滤和心率信号质量。"
        elif risk_level == "watch":
            recommended_action = "继续观察后续窗口，不要仅凭单点或事件标签下结论。"
        else:
            recommended_action = "保持常规监测。"

    decision_summary = (
        f"{risk_level}/{risk_type}; route={final_route}; confidence={confidence:.2f}. "
        f"Reason: {'; '.join(reasons)}"
    )

    if final_route == "AUTO_FINAL":
        final_display_message = "终审完成，可自动输出。"
    elif final_route == "SENSOR_CHECK":
        final_display_message = "终审认为传感器可信性问题优先，需要先检查设备。"
    elif final_route == "HUMAN_REVIEW":
        final_display_message = "证据仍有冲突或不确定性，需要人工复核。"
    else:
        final_display_message = "终审输出格式异常，需要手动检查本次运行。"

    simple_output = {
        "final_route": final_route,
        "risk_level": risk_level,
        "risk_type": risk_type,
        "confidence": confidence,
        "decision_summary": decision_summary,
        "recommended_action": recommended_action,
    }

    final_output = {
        **simple_output,
        "route_reason": reasons,
        "adjudication_status": adjudication_status,
        "should_write_pending_memory": should_write_pending_memory,
        "unsupported_claims_count": unsupported_count,
        "domain_violations_count": domain_violation_count,
        "memory_update_candidate": memory_update_candidate,
        "final_display_message": final_display_message,
        "final_prediction": obj,
    }

    return {
        "final_route": final_route,
        "risk_level": risk_level,
        "risk_type": risk_type,
        "confidence": confidence,
        "decision_summary": decision_summary,
        "recommended_action": recommended_action,
        "route_reason": "; ".join(reasons),
        "should_write_pending_memory": should_write_pending_memory,
        "simple_output_json": json.dumps(simple_output, ensure_ascii=False),
        "final_output_json": json.dumps(final_output, ensure_ascii=False),
        "final_display_message": final_display_message,
    }
'''


FIRST_ROUTE_CODE = r'''
import json

TAU_U = 0
TAU_D = 0
TAU_S = 0.45
TAU_CONF = 0.60


def parse_json_safe(x):
    if isinstance(x, dict):
        return x
    if isinstance(x, str):
        try:
            return json.loads(x)
        except Exception:
            return {}
    return {}


def to_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def to_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def normalize_level(value):
    value = str(value or "uncertain").strip()
    if value == "caution":
        return "watch"
    return value


def normalize_type(value):
    value = str(value or "unknown").strip()
    mapping = {
        "salinity_drop": "water_quality_shift",
        "acidification": "water_quality_shift",
        "temperature_extreme": "water_quality_shift",
    }
    return mapping.get(value, value)


def default_action(final_route, risk_level):
    if final_route == "SENSOR_CHECK":
        return "先检查探头、心率传感器固定、线缆、校准和最近原始读数，再解释养殖风险。"
    if risk_level in ["warning", "critical"]:
        return "提高监测频率，复核盐度、pH、水温、心率曲线和事件日志。"
    if risk_level == "watch":
        return "继续观察后续窗口，不要仅凭单点或事件标签下结论。"
    return "保持常规监测。"


def main(
    first_json,
    sensor_json,
    first_confidence,
    first_unsupported_count,
    first_domain_violation_count,
    sensor_status,
    sensor_fault_score
):
    first = parse_json_safe(first_json)
    sensor = parse_json_safe(sensor_json)

    adjudication_status = str(first.get("adjudication_status", "uncertain"))
    confidence = to_float(first_confidence or first.get("confidence", 0.0), 0.0)
    U_t = to_int(first_unsupported_count, 0)
    D_t = to_int(first_domain_violation_count, 0)
    S_fault = to_float(sensor_fault_score or sensor.get("fault_score", 0.0), 0.0)
    sensor_status = str(sensor_status or sensor.get("sensor_status", "uncertain"))

    reasons = []

    if adjudication_status in ["conflict", "human_review", "uncertain", "sensor_check_required"]:
        reasons.append(f"adjudication_status={adjudication_status}")

    if U_t > TAU_U:
        reasons.append(f"unsupported_claims_count={U_t} > {TAU_U}")

    if D_t > TAU_D:
        reasons.append(f"domain_violations_count={D_t} > {TAU_D}")

    if S_fault > TAU_S:
        reasons.append(f"sensor_fault_score={S_fault} > {TAU_S}")

    if sensor_status in ["suspected_fault", "confirmed_fault"]:
        reasons.append(f"sensor_status={sensor_status}")

    if confidence < TAU_CONF:
        reasons.append(f"confidence={confidence} < {TAU_CONF}")

    should_second_pass = len(reasons) > 0

    risk_level = normalize_level(first.get("risk_level", "uncertain"))
    risk_type = normalize_type(first.get("risk_type", "unknown"))

    if should_second_pass:
        early_final_route = "SECOND_PASS_REQUIRED"
        final_display_message = "一轮仲裁发现冲突或证据不足，需要进入二次复核。"
    elif risk_level == "sensor_fault" or adjudication_status == "sensor_check_required":
        early_final_route = "SENSOR_CHECK"
        final_display_message = "一轮仲裁认为传感器可信性问题优先，需要先检查设备。"
    else:
        early_final_route = "FIRST_PASS_FINAL"
        final_display_message = "一轮仲裁证据充分，可形成初步终审输出。"

    recommended_action = str(first.get("recommended_action") or default_action(early_final_route, risk_level))
    decision_summary = (
        f"{risk_level}/{risk_type}; route={early_final_route}; confidence={confidence:.2f}. "
        f"Reason: {'; '.join(reasons) if reasons else 'first_round_finalized'}"
    )

    simple_output = {
        "final_route": early_final_route,
        "risk_level": risk_level,
        "risk_type": risk_type,
        "confidence": confidence,
        "decision_summary": decision_summary,
        "recommended_action": recommended_action,
    }
    final_output = {
        **simple_output,
        "final_display_message": final_display_message,
        "adjudication_status": adjudication_status,
        "should_second_pass": should_second_pass,
        "second_pass_reason": "; ".join(reasons) if reasons else "first_round_finalized",
        "unsupported_claims_count": U_t,
        "domain_violations_count": D_t,
        "sensor_status": sensor_status,
        "sensor_fault_score": S_fault,
        "first_prediction": first,
        "sensor_prediction": sensor,
    }

    trigger = {
        "C_t": 1 if should_second_pass else 0,
        "should_second_pass": should_second_pass,
        "U_t": U_t,
        "D_t": D_t,
        "S_fault": S_fault,
        "confidence": confidence,
        "tau_u": TAU_U,
        "tau_d": TAU_D,
        "tau_s": TAU_S,
        "tau_conf": TAU_CONF,
        "reasons": reasons
    }

    return {
        "should_second_pass": should_second_pass,
        "second_pass_reason": "; ".join(reasons) if reasons else "first_round_finalized",
        "conflict_trigger_json": json.dumps(trigger, ensure_ascii=False),
        "U_t": U_t,
        "D_t": D_t,
        "S_fault": S_fault,
        "early_final_route": early_final_route,
        "early_risk_level": risk_level,
        "early_risk_type": risk_type,
        "early_confidence": confidence,
        "early_decision_summary": decision_summary,
        "early_recommended_action": recommended_action,
        "early_final_display_message": final_display_message,
        "early_simple_output_json": json.dumps(simple_output, ensure_ascii=False),
        "early_final_output_json": json.dumps(final_output, ensure_ascii=False),
    }
'''


HYDRO_PROMPT = """You are the Water-Quality Context Analyst in the DI-MAS framework.

Your task is to analyze water-quality context only for continuous oyster monitoring.

You may use:
1. Water temperature;
2. Salinity;
3. pH as a water-chemistry variable;
4. Conductivity and TDS only as auxiliary support for salinity plausibility;
5. Experiment event labels such as simulated rainstorm or freshwater addition;
6. Recent water-quality trends;
7. Retrieved expert knowledge related to water-quality context.

You must not use:
1. Oyster heart-rate data;
2. Variables outside the approved sensor set;
3. Physiological stress interpretation;
4. Disease diagnosis;
5. Historical case outcomes;
6. Final risk labels from other agents.

Important restrictions:
- Do not make disease diagnoses.
- Do not infer oyster physiological stress.
- Do not output risk categories outside the schema.
- Treat event labels as context only. A label such as simulated rainstorm can support interpretation of salinity or pH change, but it cannot replace sensor evidence.
- If event context cannot explain a water-quality change, mark event_water_inconsistency rather than inventing a cause.
- Use "uncertain" when evidence is insufficient.

The response format is set to json_object.
Return one valid top-level JSON object only.
Do not return an array.
Do not include Markdown, comments, explanations, or code fences.

Output schema:
{
  "agent": "water_quality_context",
  "status": "normal|watch|warning|critical|uncertain",
  "hydro_risk_type": "none|temperature_shift|salinity_shift|pH_shift|event_water_inconsistency|compound|unknown",
  "claims": [
    {
      "claim": "",
      "evidence_variable": [],
      "evidence_value": [],
      "claim_type": "observation|trend|event_context_consistency|event_water_inconsistency"
    }
  ],
  "evidence": [
    {
      "source": "sensor|event_log|rag",
      "variable": "",
      "observation": ""
    }
  ],
  "unsupported_claims": [],
  "domain_violations": [],
  "confidence": 0.0
}"""


SENSOR_PROMPT = """You are the Sensor Plausibility Analyst in the DI-MAS framework.

Your task is to judge whether the current sensor data are technically credible before downstream interpretation.

You may use:
1. Water temperature, salinity, pH, conductivity, TDS, oyster heart-rate, heart-rate quality, and timestamp;
2. Missing rate, spike, stuck, out-of-range, zero-suspicious, and cross-sensor consistency features;
3. Conductivity/salinity/TDS consistency;
4. CNY70 heart-rate signal quality cues;
5. Retrieved sensor plausibility knowledge.

You must not use:
1. Disease labels;
2. Hydrometeorological causal explanations;
3. Physiological stress diagnosis;
4. Final risk labels from other agents.

Important restrictions:
- You are not a disease expert.
- You must not diagnose Vibrio infection, poisoning, mortality, pathogen-related disease, or pollution source.
- You must not claim that weather, pollution, or human activity caused the abnormality.
- If only one sensor changes abruptly while other sensors remain stable, increase the likelihood of sensor fault.
- If multiple sensors change coherently, do not lightly classify it as a sensor fault.
- Conductivity and TDS are auxiliary consistency checks for salinity, not independent ecological stress variables in this workflow.
- If evidence is insufficient, output "uncertain".

The response format is set to json_object.
Return one valid top-level JSON object only.
Do not return an array.
Do not include Markdown, comments, explanations, or code fences.

Output schema:
{
  "agent": "sensor_plausibility",
  "sensor_status": "normal|suspected_fault|confirmed_fault|uncertain|plausible_environmental_change",
  "fault_type": "none|spike|dropout|stuck|drift|out_of_range|timestamp_gap|single_sensor_inconsistency|salinity_conductivity_inconsistency|heart_rate_signal_quality|multi_factor_change|unknown",
  "suspect_variables": [],
  "evidence": [
    {
      "variable": "",
      "observation": "",
      "reason": ""
    }
  ],
  "cross_sensor_consistency": "stable|single_sensor_jump|multi_sensor_coherent_change|not_enough_evidence",
  "fault_score": 0.0,
  "confidence": 0.0,
  "should_block_risk_reasoning": false,
  "recommendation": "",
  "unsupported_claims": [],
  "domain_violations": []
}"""


FIRST_ADJ_PROMPT = """You are the First Cross-Domain Evidence Adjudicator in the DI-MAS framework.

Your task is to integrate the structured outputs from:
1. Sensor Plausibility Analyst;
2. Water-Quality Context Analyst;
3. Physiological Stress Analyst;
4. Expert RAG context;
5. Verified case memory context if provided.

You must decide whether the case can be finalized in the first round or requires second-pass review.

Important rules:
1. If sensor plausibility indicates confirmed_fault or should_block_risk_reasoning=true, prefer sensor_fault or sensor_check_required.
2. If water-quality and physiological evidence agree, you may finalize.
3. If experiment event context and sensor evidence are inconsistent, mark event_water_inconsistency.
4. If physiological stress exists but water-quality evidence is weak, mark hydro_physio_conflict or human_review.
5. Do not diagnose pathogens, Vibrio, poisoning, mortality, or pollutant source without direct evidence.
6. Do not output risk categories outside the current schema.
7. Every final claim must be supported by sensor, event_log, physio, RAG, or verified case evidence.
8. Unsupported claims must be explicitly listed.
9. Domain violations must be explicitly listed.

The response format is set to json_object.
Return one valid top-level JSON object only.
Do not return an array.
Do not include Markdown, comments, explanations, or code fences.

Output schema:
{
  "agent": "first_cross_domain_adjudicator",
  "adjudication_status": "final|conflict|human_review|sensor_check_required|uncertain",
  "risk_level": "normal|watch|warning|critical|sensor_fault|human_review|uncertain",
  "risk_type": "none|water_quality_shift|physiological_deviation|sensor_fault|cross_domain_inconsistency|compound|unknown",
  "evidence": [
    {
      "source": "sensor|physio|event_log|rag|history|agent",
      "variable": "",
      "observation": "",
      "supports": ""
    }
  ],
  "conflicts_detected": [
    {
      "conflict_type": "sensor_plausibility|hydro_physio|event_water|rag_conflict|memory_conflict",
      "description": "",
      "severity": "low|medium|high"
    }
  ],
  "causal_chain": [],
  "unsupported_claims": [],
  "domain_violations": [],
  "confidence": 0.0,
  "recommended_action": "",
  "memory_update_candidate": false
}"""


FINAL_ADJ_PROMPT = """You are the Final Cross-Domain Adjudicator in DI-MAS.

Your task is to produce the final decision after second-pass review.

You must integrate:
1. First adjudication;
2. Conflict trigger information;
3. Sensor plausibility output;
4. Water-quality second-pass review;
5. Physiological second-pass review;
6. Expert RAG context;
7. Verified case memory context.

Important rules:
1. If sensor fault remains plausible, prefer sensor_fault or sensor_check_required.
2. If second-pass reviews resolve the conflict with evidence, output final.
3. If conflict remains unresolved, output human_review.
4. Do not diagnose pathogens, Vibrio, poisoning, mortality, or pollutant source.
5. Do not claim industrial discharge or toxic pollution as fact without direct evidence.
6. Do not output risk categories outside the current schema.
7. Experiment labels such as simulated rainstorm or freshwater addition are context, not proof. Final claims must still be tied to measured temperature, salinity, pH, heart rate, sensor plausibility, or event logs.
8. Every claim must be tied to observed evidence.
9. Explicitly list unsupported claims and domain violations.

The response format is set to json_object.
Return one valid top-level JSON object only.

Output schema:
{
  "agent": "final_cross_domain_adjudicator",
  "adjudication_status": "final|human_review|sensor_check_required|uncertain",
  "risk_level": "normal|watch|warning|critical|sensor_fault|human_review|uncertain",
  "risk_type": "none|water_quality_shift|physiological_deviation|sensor_fault|cross_domain_inconsistency|compound|unknown",
  "evidence": [
    {
      "source": "sensor|physio|event_log|rag|history|agent",
      "variable": "",
      "observation": "",
      "supports": ""
    }
  ],
  "conflicts_detected": [
    {
      "conflict_type": "sensor_plausibility|hydro_physio|event_water|rag_conflict|memory_conflict",
      "description": "",
      "resolution": ""
    }
  ],
  "causal_chain": [],
  "unsupported_claims": [],
  "domain_violations": [],
  "confidence": 0.0,
  "recommended_action": "",
  "memory_update_candidate": false
}"""


INPUT_BUILDER_OUTPUTS = """          adjudicator_expert_rag_query:
            children: null
            type: string
          case_memory_query:
            children: null
            type: string
          hydro_context:
            children: null
            type: string
          hydro_expert_rag_query:
            children: null
            type: string
          latest_snapshot_json:
            children: null
            type: string
          physio_context:
            children: null
            type: string
          physio_expert_rag_query:
            children: null
            type: string
          pretrigger_json:
            children: null
            type: string
          pretrigger_level:
            children: null
            type: string
          quick_confidence:
            children: null
            type: number
          quick_decision_summary:
            children: null
            type: string
          quick_final_display_message:
            children: null
            type: string
          quick_final_output_json:
            children: null
            type: string
          quick_final_route:
            children: null
            type: string
          quick_recommended_action:
            children: null
            type: string
          quick_risk_level:
            children: null
            type: string
          quick_risk_type:
            children: null
            type: string
          quick_simple_output_json:
            children: null
            type: string
          run_mode:
            children: null
            type: string
          sensor_context:
            children: null
            type: string
          sensor_expert_rag_query:
            children: null
            type: string
          sensor_feature_json:
            children: null
            type: string
          should_run_agents:
            children: null
            type: boolean
          should_run_full_agents:
            children: null
            type: boolean
          weather_watch_context:
            children: null
            type: string
          weather_watch_only:
            children: null
            type: boolean
"""


END_OUTPUTS = """        - value_selector:
          - '1779008177332'
          - final_route
          value_type: string
          variable: final_route
        - value_selector:
          - '1779008177332'
          - risk_level
          value_type: string
          variable: risk_level
        - value_selector:
          - '1779008177332'
          - risk_type
          value_type: string
          variable: risk_type
        - value_selector:
          - '1779008177332'
          - confidence
          value_type: number
          variable: confidence
        - value_selector:
          - '1779008177332'
          - decision_summary
          value_type: string
          variable: decision_summary
        - value_selector:
          - '1779008177332'
          - recommended_action
          value_type: string
          variable: recommended_action
        - value_selector:
          - '1779008177332'
          - final_display_message
          value_type: string
          variable: final_display_message
        - value_selector:
          - '1779008177332'
          - simple_output_json
          value_type: string
          variable: simple_output_json
        - value_selector:
          - '1779008177332'
          - final_output_json
          value_type: string
          variable: final_output_json
"""


EARLY_END_OUTPUTS = """        - value_selector:
          - '1778994288390'
          - early_final_route
          value_type: string
          variable: final_route
        - value_selector:
          - '1778994288390'
          - early_risk_level
          value_type: string
          variable: risk_level
        - value_selector:
          - '1778994288390'
          - early_risk_type
          value_type: string
          variable: risk_type
        - value_selector:
          - '1778994288390'
          - early_confidence
          value_type: number
          variable: confidence
        - value_selector:
          - '1778994288390'
          - early_decision_summary
          value_type: string
          variable: decision_summary
        - value_selector:
          - '1778994288390'
          - early_recommended_action
          value_type: string
          variable: recommended_action
        - value_selector:
          - '1778994288390'
          - early_final_display_message
          value_type: string
          variable: final_display_message
        - value_selector:
          - '1778994288390'
          - early_simple_output_json
          value_type: string
          variable: simple_output_json
        - value_selector:
          - '1778994288390'
          - early_final_output_json
          value_type: string
          variable: final_output_json
"""


QUICK_END_OUTPUTS = """        - value_selector:
          - '1773571463830'
          - quick_final_route
          value_type: string
          variable: final_route
        - value_selector:
          - '1773571463830'
          - quick_risk_level
          value_type: string
          variable: risk_level
        - value_selector:
          - '1773571463830'
          - quick_risk_type
          value_type: string
          variable: risk_type
        - value_selector:
          - '1773571463830'
          - quick_confidence
          value_type: number
          variable: confidence
        - value_selector:
          - '1773571463830'
          - quick_decision_summary
          value_type: string
          variable: decision_summary
        - value_selector:
          - '1773571463830'
          - quick_recommended_action
          value_type: string
          variable: recommended_action
        - value_selector:
          - '1773571463830'
          - quick_final_display_message
          value_type: string
          variable: final_display_message
        - value_selector:
          - '1773571463830'
          - quick_simple_output_json
          value_type: string
          variable: simple_output_json
        - value_selector:
          - '1773571463830'
          - quick_final_output_json
          value_type: string
          variable: final_output_json
"""


FINAL_ROUTE_OUTPUTS = """          confidence:
            children: null
            type: number
          decision_summary:
            children: null
            type: string
          final_display_message:
            children: null
            type: string
          final_output_json:
            children: null
            type: string
          final_route:
            children: null
            type: string
          recommended_action:
            children: null
            type: string
          risk_level:
            children: null
            type: string
          risk_type:
            children: null
            type: string
          route_reason:
            children: null
            type: string
          should_write_pending_memory:
            children: null
            type: boolean
          simple_output_json:
            children: null
            type: string
"""


FIRST_ROUTE_OUTPUTS = """          D_t:
            children: null
            type: number
          S_fault:
            children: null
            type: number
          U_t:
            children: null
            type: number
          conflict_trigger_json:
            children: null
            type: string
          early_confidence:
            children: null
            type: number
          early_decision_summary:
            children: null
            type: string
          early_final_display_message:
            children: null
            type: string
          early_final_output_json:
            children: null
            type: string
          early_final_route:
            children: null
            type: string
          early_recommended_action:
            children: null
            type: string
          early_risk_level:
            children: null
            type: string
          early_risk_type:
            children: null
            type: string
          early_simple_output_json:
            children: null
            type: string
          second_pass_reason:
            children: null
            type: string
          should_second_pass:
            children: null
            type: boolean
"""


def apply_simple_replacements(text: str) -> str:
    replacements = {
        "name: DI-MAS-B6-v0.2": "name: DI-MAS-B6-v0.4-audited-unified-outputs",
        "value: \"SELECT \\n    water_temp,\\n    dissolved_oxygen,\\n    salinity,\\n\\\n              \\    ph_value,\\n    oyster_heart_rate,\\n    timestamp\\nFROM oyster_full_status\\n\\\n              ORDER BY timestamp DESC\\nLIMIT 1\"":
        "value: \"SELECT \\n    water_temp,\\n    salinity,\\n    ph_value,\\n    oyster_heart_rate,\\n    conductivity,\\n    tds,\\n    heart_rate_quality,\\n    event_label,\\n    timestamp\\nFROM oyster_full_status\\nORDER BY timestamp DESC\\nLIMIT 1\"",
        "value: \"SELECT \\n    water_temp,\\n    dissolved_oxygen,\\n    salinity,\\n\\\n              \\    ph_value,\\n    oyster_heart_rate,\\n    timestamp\\nFROM oyster_full_status\\n\\\n              WHERE timestamp >= NOW() - INTERVAL 1 HOUR\\nORDER BY timestamp ASC\"":
        "value: \"SELECT \\n    water_temp,\\n    salinity,\\n    ph_value,\\n    oyster_heart_rate,\\n    conductivity,\\n    tds,\\n    heart_rate_quality,\\n    event_label,\\n    timestamp\\nFROM oyster_full_status\\nWHERE timestamp >= NOW() - INTERVAL 1 HOUR\\nORDER BY timestamp ASC\"",
        "none|hypoxia|salinity_drop|acidification|compound|sensor_fault|cross_domain_inconsistency|unknown":
        "none|water_quality_shift|physiological_deviation|sensor_fault|cross_domain_inconsistency|compound|unknown",
        "normal|caution|warning|critical|sensor_fault|human_review|uncertain":
        "normal|watch|warning|critical|sensor_fault|human_review|uncertain",
    }
    for old, new in replacements.items():
        if old not in text:
            raise RuntimeError(f"找不到预期替换片段: {old[:80]}")
        text = text.replace(old, new)

    optional_replacements = {
        "hypoxia_pattern, salinity_drop_pattern, or compound_stress_pattern":
        "water_quality_shift, physiological_stress_pattern, salinity_shift, pH_shift, or compound_stress_pattern",
        "weather_water_inconsistency": "event_water_inconsistency",
        "acidification_pattern": "pH_shift",
        "salinity_drop_pattern": "salinity_shift",
        "normal|caution|stress|severe_stress|uncertain": "normal|watch|stress|severe_stress|uncertain",
    }
    for old, new in optional_replacements.items():
        text = text.replace(old, new)
    return text


def validate_generated(text: str) -> None:
    forbidden = ["dissolved_oxygen", "dissolved oxygen", "hypoxia", "low_DO", "low-oxygen", "低氧", "溶解氧"]
    hits = [term for term in forbidden if term in text]
    if hits:
        raise RuntimeError(f"新版 B6 仍含旧核心术语: {hits}")

    required = [
        "conductivity",
        "tds",
        "heart_rate_quality",
        "event_label",
        "water_quality_shift",
        "physiological_deviation",
        "simple_output_json",
        "decision_summary",
        "一轮终审输出",
        "二轮终审写入记忆输出",
        "二轮终审直接输出",
        "事件关注输出",
        "常规监测输出",
    ]
    missing = [term for term in required if term not in text]
    if missing:
        raise RuntimeError(f"新版 B6 缺少预期术语: {missing}")

    compile(INPUT_BUILDER_CODE, "INPUT_BUILDER_CODE", "exec")
    compile(FIRST_ROUTE_CODE, "FIRST_ROUTE_CODE", "exec")
    compile(FINAL_ROUTE_CODE, "FINAL_ROUTE_CODE", "exec")


def main() -> None:
    text = SRC.read_text(encoding="utf-8")
    text = apply_simple_replacements(text)

    text = replace_code_node_by_title(text, "DI-MAS 领域隔离输入构建器", INPUT_BUILDER_CODE)
    text = replace_code_node_by_title(text, "二次审核触发器", FIRST_ROUTE_CODE)
    text = replace_code_node_by_title(text, "终审分流决策器", FINAL_ROUTE_CODE)

    text = replace_system_prompt_by_title(text, "Hydrometeorological Analyst｜水文气象分析师", HYDRO_PROMPT)
    text = replace_system_prompt_by_title(text, "Sensor Plausibility Analyst｜传感器可信性分析师", SENSOR_PROMPT)
    text = replace_system_prompt_by_title(text, "First Cross-Domain Adjudicator｜第一轮跨域证据仲裁员", FIRST_ADJ_PROMPT)
    text = replace_system_prompt_by_title(text, "Final Adjudicator｜终审仲裁员", FINAL_ADJ_PROMPT)

    text = replace_outputs_by_title(text, "DI-MAS 领域隔离输入构建器", INPUT_BUILDER_OUTPUTS)
    text = replace_outputs_by_title(text, "二次审核触发器", FIRST_ROUTE_OUTPUTS)
    text = replace_outputs_by_title(text, "终审分流决策器", FINAL_ROUTE_OUTPUTS)
    text = replace_outputs_by_title(text, "输出 2", EARLY_END_OUTPUTS)
    text = replace_outputs_by_title(text, "输出 3", END_OUTPUTS)
    text = replace_outputs_by_title(text, "统一终审输出", END_OUTPUTS)
    text = replace_outputs_by_title(text, "天气关注输出", QUICK_END_OUTPUTS)
    text = replace_outputs_by_title(text, "输出 5", QUICK_END_OUTPUTS)

    text = rename_node_title(text, "输出 2", "一轮终审输出")
    text = rename_node_title(text, "输出 3", "二轮终审写入记忆输出")
    text = rename_node_title(text, "统一终审输出", "二轮终审直接输出")
    text = rename_node_title(text, "天气关注输出", "事件关注输出")
    text = rename_node_title(text, "输出 5", "常规监测输出")

    validate_generated(text)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    DEST.write_text(text, encoding="utf-8")
    print(DEST)


if __name__ == "__main__":
    main()
