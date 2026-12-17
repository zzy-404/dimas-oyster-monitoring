from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import build_b6_continuous_model as b6


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "基线模型和消融模型"
DEFAULT_OUT_DIR = SRC_DIR / "改进模型"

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
    "salinity_drop",
    "acidification",
]


@dataclass(frozen=True)
class BaselineConfig:
    source_name: str
    dest_name: str
    app_name: str
    kind: str
    end_title: str
    end_source_id: str


BASELINE_CONFIGS = [
    BaselineConfig(
        source_name="Baseline_1_loT.yml",
        dest_name="Baseline_1_IoT-v0.4-continuous.yml",
        app_name="Baseline_1_IoT-v0.4-continuous",
        kind="b1",
        end_title="输出",
        end_source_id="1778901828368",
    ),
    BaselineConfig(
        source_name="Baseline_4_Single_LLM (1).yml",
        dest_name="Baseline_4_Single_LLM-v0.4-continuous.yml",
        app_name="Baseline_4_Single_LLM-v0.4-continuous",
        kind="b4",
        end_title="输出",
        end_source_id="1778680197605",
    ),
    BaselineConfig(
        source_name="Baseline_5_LLM+RAG (1).yml",
        dest_name="Baseline_5_LLM_RAG-v0.4-continuous.yml",
        app_name="Baseline_5_LLM_RAG-v0.4-continuous",
        kind="b5",
        end_title="输出",
        end_source_id="1778744911727",
    ),
]

PYTHON_DEST_NAMES = [
    "baseline_2_classical_ml_v0.4_continuous.py",
    "baseline_3_lstm_autoencoder_v0.4_continuous.py",
]

END_NODE_TITLES_BY_DEST = {config.dest_name: [config.end_title] for config in BASELINE_CONFIGS}


def q(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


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


def end_outputs_for(source_id: str) -> str:
    lines: list[str] = []
    for variable in FINAL_VISIBLE_FIELDS:
        value_type = "number" if variable == "confidence" else "string"
        lines.extend(
            [
                "        - value_selector:",
                f"          - '{source_id}'",
                f"          - {variable}",
                f"          value_type: {value_type}",
                f"          variable: {variable}",
            ]
        )
    return "\n".join(lines) + "\n"


FINAL_OUTPUT_TYPES = {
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

B1_OUTPUTS = code_outputs_block(FINAL_OUTPUT_TYPES)
B4_INPUT_OUTPUTS = code_outputs_block(
    {
        "b4_latest_text": "string",
        "b4_leakage_guard_pass": "boolean",
        "b4_llm_input": "string",
        "b4_raw_sequence_text": "string",
        "b4_record_count": "number",
        "b4_sampled_count": "number",
        "b4_sensor_json": "string",
        "b4_time_end": "string",
        "b4_time_start": "string",
        "b4_weather_raw": "string",
    }
)
B5_INPUT_OUTPUTS = code_outputs_block(
    {
        "b5_latest_text": "string",
        "b5_leakage_guard_pass": "boolean",
        "b5_llm_input": "string",
        "b5_rag_query": "string",
        "b5_raw_sequence_text": "string",
        "b5_record_count": "number",
        "b5_sampled_count": "number",
        "b5_sensor_json": "string",
        "b5_time_end": "string",
        "b5_time_start": "string",
        "b5_weather_raw": "string",
    }
)
B5_RAG_OUTPUTS = code_outputs_block(
    {
        "b5_rag_context": "string",
        "b5_rag_doc_ids": "string",
        "b5_rag_hit_count": "number",
    }
)
PARSER_OUTPUTS = code_outputs_block(FINAL_OUTPUT_TYPES)


LATEST_SQL = (
    'value: "SELECT\\n    timestamp,\\n    water_temp,\\n    salinity,\\n'
    '    ph_value,\\n    oyster_heart_rate,\\n    conductivity,\\n    tds,\\n'
    '    heart_rate_quality,\\n    event_label\\nFROM oyster_full_status\\n'
    'ORDER BY timestamp DESC\\nLIMIT 1;"'
)

HISTORY_SQL = (
    'value: "SELECT\\n    timestamp,\\n    water_temp,\\n    salinity,\\n'
    '    ph_value,\\n    oyster_heart_rate,\\n    conductivity,\\n    tds,\\n'
    '    heart_rate_quality,\\n    event_label\\nFROM oyster_full_status\\n'
    'WHERE timestamp >= (\\n    SELECT DATE_SUB(MAX(timestamp), INTERVAL 1 HOUR)\\n'
    '    FROM oyster_full_status\\n)\\nORDER BY timestamp ASC;"'
)


B1_CODE = r'''
import json
from datetime import datetime

MODEL_NAME = "Baseline_1_IoT_threshold"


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
            return parse_any(json.loads(value))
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
    value = row.get(key)
    return default if value in [None, ""] else value


def get_float(row, key):
    return to_float(safe_value(row, key))


def add_trigger(triggers, variable, value, level, risk_type, reason):
    triggers.append({
        "variable": variable,
        "value": value,
        "level": level,
        "risk_type": risk_type,
        "reason": reason,
    })


def level_rank(level):
    return {"normal": 0, "watch": 1, "warning": 2, "critical": 3, "sensor_fault": 4}.get(level, 0)


def main(latest_data):
    rows = parse_any(latest_data)
    rows = sorted(rows, key=lambda r: parse_timestamp(r.get("timestamp")) if isinstance(r, dict) else datetime.min)
    latest = rows[-1] if rows else {}

    water_temp = get_float(latest, "water_temp")
    salinity = get_float(latest, "salinity")
    ph_value = get_float(latest, "ph_value")
    heart_rate = get_float(latest, "oyster_heart_rate")
    conductivity = get_float(latest, "conductivity")
    tds = get_float(latest, "tds")
    heart_rate_quality = get_float(latest, "heart_rate_quality")
    event_label = str(safe_value(latest, "event_label", "none") or "none")

    triggers = []
    sensor_faults = []

    hard_ranges = {
        "water_temp": (0, 40),
        "salinity": (0, 50),
        "ph_value": (0, 14),
        "oyster_heart_rate": (0, 180),
        "conductivity": (0, 100),
        "tds": (0, 100000),
    }
    values = {
        "water_temp": water_temp,
        "salinity": salinity,
        "ph_value": ph_value,
        "oyster_heart_rate": heart_rate,
        "conductivity": conductivity,
        "tds": tds,
    }
    for variable, value in values.items():
        low, high = hard_ranges[variable]
        if value is None:
            sensor_faults.append(f"{variable} missing")
        elif value < low or value > high:
            sensor_faults.append(f"{variable} out_of_range={value}")

    if heart_rate_quality is not None and heart_rate_quality < 0.4:
        sensor_faults.append(f"heart_rate_quality={heart_rate_quality} below 0.4")

    if salinity is not None:
        if salinity <= 8 or salinity >= 35:
            add_trigger(triggers, "salinity", salinity, "critical", "water_quality_shift", "salinity outside hard threshold")
        elif salinity < 12 or salinity > 32:
            add_trigger(triggers, "salinity", salinity, "warning", "water_quality_shift", "salinity outside warning threshold")

    if ph_value is not None:
        if ph_value <= 6.8 or ph_value >= 9.2:
            add_trigger(triggers, "ph_value", ph_value, "critical", "water_quality_shift", "pH outside hard threshold")
        elif ph_value < 7.4 or ph_value > 8.8:
            add_trigger(triggers, "ph_value", ph_value, "warning", "water_quality_shift", "pH outside warning threshold")

    if water_temp is not None:
        if water_temp <= 10 or water_temp >= 35:
            add_trigger(triggers, "water_temp", water_temp, "critical", "water_quality_shift", "temperature outside hard threshold")
        elif water_temp < 15 or water_temp > 32:
            add_trigger(triggers, "water_temp", water_temp, "warning", "water_quality_shift", "temperature outside warning threshold")

    if heart_rate is not None:
        if heart_rate <= 5 or heart_rate >= 90:
            add_trigger(triggers, "oyster_heart_rate", heart_rate, "warning", "physiological_deviation", "heart rate outside conservative threshold")

    if conductivity is not None and salinity is not None:
        if salinity <= 10 and conductivity >= 50:
            sensor_faults.append("salinity/conductivity inconsistency")
        if salinity >= 30 and conductivity <= 10:
            sensor_faults.append("salinity/conductivity inconsistency")

    if sensor_faults:
        final_route = "IOT_THRESHOLD_SENSOR_CHECK"
        risk_level = "sensor_fault"
        risk_type = "sensor_fault"
        confidence = 0.80
        decision_summary = "硬阈值基线检测到传感器或数据可信性问题。"
        recommended_action = "先复核探头、时间戳、校准状态和原始读数，再解释养殖风险。"
    elif triggers:
        worst = max(triggers, key=lambda item: level_rank(item["level"]))
        final_route = "IOT_THRESHOLD_FINAL"
        risk_level = worst["level"]
        risk_type = "compound" if len({t["risk_type"] for t in triggers}) > 1 else worst["risk_type"]
        confidence = 0.65 + min(0.20, 0.05 * len(triggers))
        decision_summary = f"硬阈值基线触发{len(triggers)}项规则，最高等级为{risk_level}。"
        recommended_action = "提高监测频率，复核水温、盐度、pH、心率和事件记录。"
    else:
        final_route = "IOT_THRESHOLD_FINAL"
        risk_level = "normal"
        risk_type = "none"
        confidence = 0.72
        decision_summary = "硬阈值基线未发现当前单点数据越界。"
        recommended_action = "保持常规连续监测。"

    simple_output = {
        "final_route": final_route,
        "risk_level": risk_level,
        "risk_type": risk_type,
        "confidence": round(float(confidence), 3),
        "decision_summary": decision_summary,
        "recommended_action": recommended_action,
    }
    final_output = {
        **simple_output,
        "model": MODEL_NAME,
        "final_display_message": f"{decision_summary} {recommended_action}",
        "latest_snapshot": {
            "timestamp": safe_value(latest, "timestamp"),
            "water_temp": water_temp,
            "salinity": salinity,
            "ph_value": ph_value,
            "oyster_heart_rate": heart_rate,
            "conductivity": conductivity,
            "tds": tds,
            "heart_rate_quality": heart_rate_quality,
            "event_label": event_label,
        },
        "triggered_rules": triggers,
        "sensor_faults": sensor_faults,
        "note": "B1 is a hard-threshold IoT baseline without LLM, RAG, multi-agent adjudication or case memory.",
    }
    return {
        **simple_output,
        "final_display_message": final_output["final_display_message"],
        "simple_output_json": json.dumps(simple_output, ensure_ascii=False),
        "final_output_json": json.dumps(final_output, ensure_ascii=False),
    }
'''


COMMON_INPUT_CODE = r'''
import json
from datetime import datetime

VISIBLE_COLUMNS = [
    "timestamp",
    "water_temp",
    "salinity",
    "ph_value",
    "oyster_heart_rate",
    "conductivity",
    "tds",
    "heart_rate_quality",
    "event_label",
]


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
            return parse_any(json.loads(value))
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


def safe_value(row, key, default=""):
    if not isinstance(row, dict):
        return default
    value = row.get(key)
    return default if value in [None, ""] else value


def event_text(latest, weather_data):
    labels = []
    for key in ["event_label", "event_type", "event_note", "experiment_event", "scenario_label"]:
        value = safe_value(latest, key, "")
        if value:
            labels.append(str(value))
    if weather_data:
        labels.append("optional_weather_context_available")
    return "; ".join(labels) if labels else "none"


def row_to_line(row):
    return (
        f"timestamp={safe_value(row, 'timestamp')}; "
        f"water_temp={safe_value(row, 'water_temp')}; "
        f"salinity={safe_value(row, 'salinity')}; "
        f"ph_value={safe_value(row, 'ph_value')}; "
        f"oyster_heart_rate={safe_value(row, 'oyster_heart_rate')}; "
        f"conductivity={safe_value(row, 'conductivity')}; "
        f"tds={safe_value(row, 'tds')}; "
        f"heart_rate_quality={safe_value(row, 'heart_rate_quality')}; "
        f"event_label={safe_value(row, 'event_label')}"
    )


def build_sensor_json(latest, history, event_label):
    return {
        "latest": {key: safe_value(latest, key) for key in VISIBLE_COLUMNS},
        "event_label": event_label,
        "history": [{key: safe_value(row, key) for key in VISIBLE_COLUMNS} for row in history],
    }


def build_common_input(latest_data, history_data, weather_data, model_note):
    latest_rows = parse_any(latest_data)
    history_rows = parse_any(history_data)
    weather_rows = parse_any(weather_data)
    history_rows = sorted(history_rows, key=lambda r: parse_timestamp(r.get("timestamp")) if isinstance(r, dict) else datetime.min)

    latest = latest_rows[0] if latest_rows else (history_rows[-1] if history_rows else {})
    if latest and not history_rows:
        history_rows = [latest]

    sampled = history_rows[-12:]
    event_label = event_text(latest, weather_rows)
    sensor_json = build_sensor_json(latest, sampled, event_label)

    time_start = str(safe_value(sampled[0], "timestamp")) if sampled else ""
    time_end = str(safe_value(sampled[-1], "timestamp")) if sampled else ""
    latest_text = row_to_line(latest)
    sequence_text = "\n".join(row_to_line(row) for row in sampled)
    weather_raw = json.dumps(weather_rows[:3], ensure_ascii=False)
    llm_input = (
        f"{model_note}\n"
        "Allowed variables: water_temp, salinity, ph_value, oyster_heart_rate, conductivity, tds, heart_rate_quality, event_label.\n"
        "Event labels are context only and cannot replace measured sensor evidence.\n\n"
        f"Latest snapshot:\n{latest_text}\n\n"
        f"Recent sequence:\n{sequence_text}\n\n"
        f"Weather or event context:\n{weather_raw}"
    )
    return {
        "latest_text": latest_text,
        "leakage_guard_pass": True,
        "llm_input": llm_input,
        "raw_sequence_text": sequence_text,
        "record_count": len(history_rows),
        "sampled_count": len(sampled),
        "sensor_json": json.dumps(sensor_json, ensure_ascii=False),
        "time_end": time_end,
        "time_start": time_start,
        "weather_raw": weather_raw,
    }
'''


B4_INPUT_CODE = COMMON_INPUT_CODE + r'''


def main(latest_data, history_data, weather_data=None):
    out = build_common_input(
        latest_data,
        history_data,
        weather_data,
        "B4 single LLM baseline: no RAG, no multi-agent separation, no case memory.",
    )
    return {
        "b4_latest_text": out["latest_text"],
        "b4_leakage_guard_pass": out["leakage_guard_pass"],
        "b4_llm_input": out["llm_input"],
        "b4_raw_sequence_text": out["raw_sequence_text"],
        "b4_record_count": out["record_count"],
        "b4_sampled_count": out["sampled_count"],
        "b4_sensor_json": out["sensor_json"],
        "b4_time_end": out["time_end"],
        "b4_time_start": out["time_start"],
        "b4_weather_raw": out["weather_raw"],
    }
'''


B5_INPUT_CODE = COMMON_INPUT_CODE + r'''


def main(latest_data, history_data, weather_data=None):
    out = build_common_input(
        latest_data,
        history_data,
        weather_data,
        "B5 single LLM plus one expert RAG baseline: no multi-agent separation, no case memory.",
    )
    rag_query = (
        "oyster aquaculture continuous monitoring water temperature salinity pH "
        "oyster heart rate conductivity TDS heart-rate signal quality event context "
        f"latest {out['latest_text']}"
    )
    return {
        "b5_latest_text": out["latest_text"],
        "b5_leakage_guard_pass": out["leakage_guard_pass"],
        "b5_llm_input": out["llm_input"],
        "b5_rag_query": rag_query,
        "b5_raw_sequence_text": out["raw_sequence_text"],
        "b5_record_count": out["record_count"],
        "b5_sampled_count": out["sampled_count"],
        "b5_sensor_json": out["sensor_json"],
        "b5_time_end": out["time_end"],
        "b5_time_start": out["time_start"],
        "b5_weather_raw": out["weather_raw"],
    }
'''


B5_RAG_CONTEXT_CODE = r'''
import json


def parse_any(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        if "result" in value:
            return parse_any(value.get("result"))
        return [value]
    if isinstance(value, str):
        try:
            return parse_any(json.loads(value))
        except Exception:
            return [{"content": value}]
    return []


def main(expert_retrieval):
    docs = parse_any(expert_retrieval)
    lines = []
    doc_ids = []
    for index, doc in enumerate(docs[:5], start=1):
        if not isinstance(doc, dict):
            continue
        content = doc.get("content") or doc.get("text") or doc.get("page_content") or ""
        doc_id = doc.get("id") or doc.get("document_id") or doc.get("metadata", {}).get("document_id") or f"doc_{index}"
        if content:
            lines.append(f"[{index}] {str(content)[:1200]}")
            doc_ids.append(str(doc_id))
    context = "\n\n".join(lines) if lines else "No expert retrieval hit was provided."
    return {
        "b5_rag_context": context,
        "b5_rag_doc_ids": ",".join(doc_ids),
        "b5_rag_hit_count": len(lines),
    }
'''


PARSER_CODE_TEMPLATE = r'''
import json

MODEL_NAME = "__MODEL_NAME__"
FINAL_ROUTE = "__FINAL_ROUTE__"

ALLOWED_RISK_LEVELS = ["normal", "watch", "warning", "critical", "sensor_fault", "human_review", "uncertain"]
ALLOWED_RISK_TYPES = ["none", "water_quality_shift", "physiological_deviation", "sensor_fault", "cross_domain_inconsistency", "compound", "unknown"]


def strip_code_fence(text):
    if not isinstance(text, str):
        return text
    text = text.strip()
    if text.startswith("```"):
        text = text.replace("```json", "").replace("```", "").strip()
    return text


def parse_json_safe(text):
    if isinstance(text, dict):
        return text, True, ""
    try:
        return json.loads(strip_code_fence(text)), True, ""
    except Exception as exc:
        return {}, False, str(exc)


def normalize_level(value):
    value = str(value or "uncertain").strip()
    if value == "caution":
        value = "watch"
    return value if value in ALLOWED_RISK_LEVELS else "uncertain"


def normalize_type(value):
    value = str(value or "unknown").strip()
    mapping = {
        "salinity_shift": "water_quality_shift",
        "pH_shift": "water_quality_shift",
        "temperature_extreme": "water_quality_shift",
        "stress": "physiological_deviation",
    }
    value = mapping.get(value, value)
    return value if value in ALLOWED_RISK_TYPES else "unknown"


def to_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def default_action(risk_level):
    if risk_level == "sensor_fault":
        return "先复核传感器安装、校准、时间戳和原始读数。"
    if risk_level in ["warning", "critical"]:
        return "提高监测频率，复核水温、盐度、pH、心率曲线和事件记录。"
    if risk_level == "watch":
        return "继续观察后续窗口，不要仅凭单点或事件标签下结论。"
    if risk_level in ["human_review", "uncertain"]:
        return "由人工复核证据链后再形成结论。"
    return "保持常规连续监测。"


def main(llm_text):
    obj, parse_ok, parse_error = parse_json_safe(llm_text)
    risk_level = normalize_level(obj.get("risk_level"))
    risk_type = normalize_type(obj.get("risk_type"))
    confidence = max(0.0, min(1.0, to_float(obj.get("confidence"), 0.0)))
    evidence = obj.get("evidence") if isinstance(obj.get("evidence"), list) else []
    unsupported = obj.get("unsupported_claims") if isinstance(obj.get("unsupported_claims"), list) else []

    if not parse_ok:
        final_route = "SYSTEM_ERROR"
        risk_level = "uncertain"
        risk_type = "unknown"
        confidence = 0.0
        decision_summary = f"{MODEL_NAME} 输出无法解析为合法 JSON。"
        recommended_action = "检查 LLM 输出格式并重新运行。"
    else:
        final_route = FINAL_ROUTE
        decision_summary = f"{MODEL_NAME}: {risk_level}/{risk_type}; confidence={confidence:.2f}; evidence_count={len(evidence)}."
        recommended_action = str(obj.get("recommended_action") or default_action(risk_level))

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
        "model": MODEL_NAME,
        "parse_ok": parse_ok,
        "parse_error": parse_error,
        "evidence_count": len(evidence),
        "unsupported_claims_count": len(unsupported),
        "raw_model_json": obj,
        "final_display_message": f"{decision_summary} {recommended_action}",
    }
    return {
        **simple_output,
        "final_display_message": final_output["final_display_message"],
        "simple_output_json": json.dumps(simple_output, ensure_ascii=False),
        "final_output_json": json.dumps(final_output, ensure_ascii=False),
    }
'''

B4_PARSER_CODE = (
    PARSER_CODE_TEMPLATE
    .replace("__MODEL_NAME__", "B4_single_llm_no_rag")
    .replace("__FINAL_ROUTE__", "BASELINE_SINGLE_LLM_FINAL")
)
B5_PARSER_CODE = (
    PARSER_CODE_TEMPLATE
    .replace("__MODEL_NAME__", "B5_single_llm_rag")
    .replace("__FINAL_ROUTE__", "BASELINE_LLM_RAG_FINAL")
)


B4_PROMPT = """你是 B4 单一大模型基线，用于牡蛎养殖连续监测风险判断。

你只能使用用户消息中的原始传感器序列和事件/天气上下文。你不是多智能体系统，没有领域隔离、知识库检索、病例记忆或终审仲裁。

重要规则：
1. 允许使用的变量只有 water_temp、salinity、ph_value、oyster_heart_rate、conductivity、tds、heart_rate_quality、event_label。
2. event_label 只能作为上下文，不能单独作为报警证据。
3. 不要编造氨氮、亚硝酸盐、重金属、病原检测、毒素、死亡率或污染源。
4. 如果证据不足，输出 uncertain。
5. 只返回一个合法 JSON 对象，不要 Markdown。

输出格式：
{
  "model": "B4_single_llm_no_rag",
  "risk_level": "normal|watch|warning|critical|sensor_fault|human_review|uncertain",
  "risk_type": "none|water_quality_shift|physiological_deviation|sensor_fault|cross_domain_inconsistency|compound|unknown",
  "evidence": [
    {"source": "sensor|event", "variable": "", "observation": ""}
  ],
  "causal_chain": [],
  "unsupported_claims": [],
  "confidence": 0.0,
  "recommended_action": ""
}"""


B5_PROMPT = """你是 B5 单一大模型加知识检索基线，用于牡蛎养殖连续监测风险判断。

你只能使用用户消息中的原始传感器序列、事件/天气上下文和单一综合知识检索结果。你不是多智能体系统，没有领域隔离、病例记忆或终审仲裁。

重要规则：
1. 允许使用的变量只有 water_temp、salinity、ph_value、oyster_heart_rate、conductivity、tds、heart_rate_quality、event_label。
2. 检索文本只能辅助解释，最终判断仍必须绑定到实际观测数据。
3. event_label 只能作为上下文，不能单独作为报警证据。
4. 不要编造氨氮、亚硝酸盐、重金属、病原检测、毒素、死亡率或污染源。
5. 如果证据不足，输出 uncertain。
6. 只返回一个合法 JSON 对象，不要 Markdown。

输出格式：
{
  "model": "B5_single_llm_rag",
  "risk_level": "normal|watch|warning|critical|sensor_fault|human_review|uncertain",
  "risk_type": "none|water_quality_shift|physiological_deviation|sensor_fault|cross_domain_inconsistency|compound|unknown",
  "evidence": [
    {"source": "sensor|event|rag", "variable": "", "observation": ""}
  ],
  "causal_chain": [],
  "unsupported_claims": [],
  "confidence": 0.0,
  "recommended_action": ""
}"""


B2_PYTHON = r'''from __future__ import annotations

import argparse
import json
import os
import warnings
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

MODEL_NAME = "B2_ClassicalML_v0.4_continuous"

try:
    from xgboost import XGBClassifier
    HAS_XGBOOST = True
except Exception:
    HAS_XGBOOST = False


@dataclass
class B2Config:
    window_steps: int = 6
    test_size: float = 0.25
    random_state: int = 42
    output_dir: str = "b2_outputs"


SENSOR_COLS = [
    "water_temp",
    "salinity",
    "ph_value",
    "oyster_heart_rate",
    "conductivity",
    "tds",
    "heart_rate_quality",
]

OPTIONAL_WEATHER_COLS = ["air_temp", "relative_humidity", "precipitation_1h", "wind_angle", "pressure"]
LABEL_COL = "risk_level_int"


def generate_synthetic_oyster_dataset(n_steps: int = 1200, interval_minutes: int = 10, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    timestamps = pd.date_range(start="2026-01-01 00:00:00", periods=n_steps, freq=f"{interval_minutes}min")
    hour = timestamps.hour + timestamps.minute / 60.0
    circadian = np.sin(2 * np.pi * hour / 24.0)
    salinity = 25.0 + rng.normal(0, 0.35, n_steps)
    conductivity = salinity * 1.65 + rng.normal(0, 0.4, n_steps)
    df = pd.DataFrame({
        "timestamp": timestamps,
        "water_temp": 25.0 + 0.8 * circadian + rng.normal(0, 0.25, n_steps),
        "salinity": salinity,
        "ph_value": 8.05 + rng.normal(0, 0.04, n_steps),
        "oyster_heart_rate": 32.0 + 3.0 * circadian + rng.normal(0, 2.0, n_steps),
        "conductivity": conductivity,
        "tds": conductivity * 640 + rng.normal(0, 80, n_steps),
        "heart_rate_quality": np.clip(0.88 + rng.normal(0, 0.04, n_steps), 0, 1),
        "air_temp": 26.0 + 1.5 * circadian + rng.normal(0, 0.4, n_steps),
        "relative_humidity": 82.0 - 5.0 * circadian + rng.normal(0, 2.0, n_steps),
        "precipitation_1h": np.zeros(n_steps),
        "wind_angle": 120.0 + rng.normal(0, 15.0, n_steps),
        "pressure": 1008.0 + rng.normal(0, 1.5, n_steps),
        "event_label": "none",
        "scenario_id": "S0_baseline",
        "event_id": "event_0",
        "risk_type": "none",
        "risk_level_int": 0,
    })

    def inject_event(start: int, length: int, scenario: str, event_id: str) -> None:
        end = min(start + length, n_steps)
        idx = np.arange(start, end)
        progress = np.linspace(0, 1, len(idx))
        df.loc[idx, "scenario_id"] = scenario
        df.loc[idx, "event_id"] = event_id
        if scenario == "S1_simulated_rain":
            df.loc[idx, "event_label"] = "simulated_rainstorm"
            df.loc[idx, "precipitation_1h"] = 4.0 + 6.0 * progress
            df.loc[idx, "salinity"] -= 8.0 * progress
            df.loc[idx, "conductivity"] -= 12.0 * progress
            df.loc[idx, "tds"] -= 7500.0 * progress
            df.loc[idx, "ph_value"] -= 0.25 * progress
            df.loc[idx, "oyster_heart_rate"] += 10.0 * progress
            df.loc[idx, "risk_type"] = "water_quality_shift"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.65, 2, 1)
        elif scenario == "S2_pH_shift":
            df.loc[idx, "ph_value"] -= 0.75 * progress
            df.loc[idx, "oyster_heart_rate"] += 16.0 * progress
            df.loc[idx, "risk_type"] = "water_quality_shift"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.70, 2, 1)
        elif scenario == "S3_temperature_shift":
            df.loc[idx, "water_temp"] += 6.0 * progress
            df.loc[idx, "oyster_heart_rate"] += 14.0 * progress
            df.loc[idx, "risk_type"] = "water_quality_shift"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.60, 2, 1)
        elif scenario == "S4_sensor_fault":
            df.loc[idx, "heart_rate_quality"] = np.where(np.arange(len(idx)) % 2 == 0, 0.15, 0.95)
            df.loc[idx, "oyster_heart_rate"] = np.where(np.arange(len(idx)) % 2 == 0, 0.0, 120.0)
            df.loc[idx, "risk_type"] = "sensor_fault"
            df.loc[idx, "risk_level_int"] = 1
        elif scenario == "S5_compound_shift":
            df.loc[idx, "water_temp"] += 5.0 * progress
            df.loc[idx, "salinity"] -= 5.0 * progress
            df.loc[idx, "conductivity"] -= 8.0 * progress
            df.loc[idx, "tds"] -= 5000.0 * progress
            df.loc[idx, "ph_value"] -= 0.45 * progress
            df.loc[idx, "oyster_heart_rate"] += 20.0 * progress
            df.loc[idx, "risk_type"] = "compound"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.55, 2, 1)

    events = [
        (120, 60, "S1_simulated_rain", "event_s1_1"),
        (280, 55, "S2_pH_shift", "event_s2_1"),
        (450, 65, "S3_temperature_shift", "event_s3_1"),
        (620, 30, "S4_sensor_fault", "event_s4_1"),
        (760, 70, "S5_compound_shift", "event_s5_1"),
        (950, 55, "S2_pH_shift", "event_s2_2"),
    ]
    for event in events:
        inject_event(*event)

    df["water_temp"] = df["water_temp"].clip(0, 40)
    df["salinity"] = df["salinity"].clip(0, 45)
    df["ph_value"] = df["ph_value"].clip(6.0, 9.5)
    df["oyster_heart_rate"] = df["oyster_heart_rate"].clip(0, 140)
    df["conductivity"] = df["conductivity"].clip(0, 100)
    df["tds"] = df["tds"].clip(0, 100000)
    df["heart_rate_quality"] = df["heart_rate_quality"].clip(0, 1)
    return df


def slope_of_series(values: np.ndarray) -> float:
    values = np.asarray(values, dtype=float)
    if len(values) < 2 or np.all(np.isnan(values)):
        return 0.0
    x = np.arange(len(values))
    mask = ~np.isnan(values)
    if mask.sum() < 2:
        return 0.0
    try:
        return float(np.polyfit(x[mask], values[mask], 1)[0])
    except Exception:
        return 0.0


def build_sliding_window_features(df: pd.DataFrame, config: B2Config, label_col: str = LABEL_COL) -> Tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    df = df.copy()
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
        df = df.sort_values("timestamp").reset_index(drop=True)
    feature_cols = [col for col in SENSOR_COLS + OPTIONAL_WEATHER_COLS if col in df.columns]
    rows, labels, meta_rows = [], [], []
    for i in range(config.window_steps - 1, len(df)):
        window = df.iloc[i - config.window_steps + 1:i + 1]
        current = df.iloc[i]
        feat = {}
        for col in feature_cols:
            values = pd.to_numeric(window[col], errors="coerce").values.astype(float)
            feat[f"{col}_latest"] = float(values[-1]) if not np.isnan(values[-1]) else 0.0
            feat[f"{col}_mean"] = float(np.nanmean(values))
            feat[f"{col}_std"] = float(np.nanstd(values))
            feat[f"{col}_min"] = float(np.nanmin(values))
            feat[f"{col}_max"] = float(np.nanmax(values))
            feat[f"{col}_delta"] = float(values[-1] - values[0])
            feat[f"{col}_slope"] = slope_of_series(values)
        if "timestamp" in df.columns and pd.notna(current["timestamp"]):
            hour = current["timestamp"].hour + current["timestamp"].minute / 60.0
            feat["hour_sin"] = float(np.sin(2 * np.pi * hour / 24.0))
            feat["hour_cos"] = float(np.cos(2 * np.pi * hour / 24.0))
        rows.append(feat)
        labels.append(int(current[label_col]))
        meta_rows.append({
            "timestamp": current.get("timestamp", ""),
            "scenario_id": current.get("scenario_id", ""),
            "event_id": current.get("event_id", ""),
            "event_label": current.get("event_label", ""),
            "risk_type": current.get("risk_type", ""),
            "risk_level_int": int(current[label_col]),
        })
    return pd.DataFrame(rows).fillna(0), pd.Series(labels, name=label_col), pd.DataFrame(meta_rows)


def train_test_split_no_leakage(X: pd.DataFrame, y: pd.Series, meta: pd.DataFrame, config: B2Config):
    if "event_id" in meta.columns and meta["event_id"].nunique() > 1:
        groups = meta["event_id"].astype(str)
        splitter = GroupShuffleSplit(n_splits=1, test_size=config.test_size, random_state=config.random_state)
        train_idx, test_idx = next(splitter.split(X, y, groups=groups))
        return X.iloc[train_idx], X.iloc[test_idx], y.iloc[train_idx], y.iloc[test_idx], meta.iloc[train_idx], meta.iloc[test_idx]
    return train_test_split(X, y, meta, test_size=config.test_size, random_state=config.random_state, stratify=y if y.nunique() > 1 else None)


def train_models(X_train: pd.DataFrame, y_train: pd.Series, config: B2Config):
    models = {
        "RandomForest": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", RandomForestClassifier(n_estimators=300, min_samples_leaf=2, class_weight="balanced", random_state=config.random_state, n_jobs=-1)),
        ])
    }
    if HAS_XGBOOST:
        num_classes = int(y_train.nunique())
        objective = "binary:logistic" if num_classes <= 2 else "multi:softprob"
        params = dict(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.9, colsample_bytree=0.9, random_state=config.random_state, n_jobs=-1)
        if num_classes > 2:
            params["num_class"] = num_classes
        models["XGBoost"] = XGBClassifier(objective=objective, eval_metric="logloss" if num_classes <= 2 else "mlogloss", **params)
    trained = {}
    for name, model in models.items():
        model.fit(X_train, y_train)
        trained[name] = model
    return trained


def evaluate_predictions(name: str, y_true: pd.Series, y_pred: np.ndarray) -> Dict:
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    labels = sorted(list(set(y_true.tolist()) | set(y_pred.tolist())))
    precision_macro, recall_macro, f1_macro, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average="macro", zero_division=0)
    y_true_bin = (y_true > 0).astype(int)
    y_pred_bin = (y_pred > 0).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true_bin, y_pred_bin, labels=[0, 1]).ravel()
    abnormal_precision = tp / (tp + fp) if (tp + fp) else 0.0
    abnormal_recall = tp / (tp + fn) if (tp + fn) else 0.0
    abnormal_f1 = 2 * abnormal_precision * abnormal_recall / (abnormal_precision + abnormal_recall) if (abnormal_precision + abnormal_recall) else 0.0
    return {
        "model": name,
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision_macro": float(precision_macro),
        "recall_macro": float(recall_macro),
        "f1_macro": float(f1_macro),
        "abnormal_precision": float(abnormal_precision),
        "abnormal_recall": float(abnormal_recall),
        "abnormal_f1": float(abnormal_f1),
        "false_alarm_rate": float(fp / (fp + tn)) if (fp + tn) else 0.0,
        "miss_rate": float(fn / (tp + fn)) if (tp + fn) else 0.0,
        "confusion_matrix_multiclass": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        "classification_report": classification_report(y_true, y_pred, labels=labels, zero_division=0, output_dict=True),
    }


def risk_level_to_text(level: int) -> str:
    return {0: "normal", 1: "warning", 2: "critical"}.get(int(level), "unknown")


def unified_output_from_prediction(pred_int: int, risk_type: str, confidence: float, model_name: str = MODEL_NAME) -> Dict:
    risk_level = risk_level_to_text(pred_int)
    risk_type = risk_type if pred_int > 0 else "none"
    simple_output = {
        "final_route": "CLASSICAL_ML_FINAL",
        "risk_level": risk_level,
        "risk_type": risk_type,
        "confidence": float(confidence),
        "decision_summary": f"{model_name}: predicted {risk_level}/{risk_type}.",
        "recommended_action": "根据模型输出复核水温、盐度、pH、心率和事件记录。" if pred_int > 0 else "保持常规连续监测。",
    }
    return {**simple_output, "final_display_message": simple_output["decision_summary"], "simple_output_json": json.dumps(simple_output, ensure_ascii=False), "final_output_json": json.dumps({"model": model_name, **simple_output}, ensure_ascii=False)}


def save_outputs(output_dir: str, models: Dict, metrics: List[Dict], predictions: pd.DataFrame, x_columns: List[str]) -> None:
    os.makedirs(output_dir, exist_ok=True)
    with open(os.path.join(output_dir, "b2_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    predictions.to_csv(os.path.join(output_dir, "b2_predictions.csv"), index=False, encoding="utf-8-sig")
    with open(os.path.join(output_dir, "b2_feature_columns.json"), "w", encoding="utf-8") as f:
        json.dump(x_columns, f, ensure_ascii=False, indent=2)
    for name, model in models.items():
        joblib.dump(model, os.path.join(output_dir, f"{name}_model.joblib"))


def run_b2_pipeline(data_path: Optional[str], generate_synthetic: bool, output_dir: str, window_steps: int) -> None:
    config = B2Config(window_steps=window_steps, output_dir=output_dir)
    os.makedirs(output_dir, exist_ok=True)
    if generate_synthetic:
        df = generate_synthetic_oyster_dataset()
        df.to_csv(os.path.join(output_dir, "synthetic_oyster_dataset.csv"), index=False, encoding="utf-8-sig")
    else:
        if not data_path:
            raise ValueError("Please provide --data_path or use --generate_synthetic")
        df = pd.read_csv(data_path)
    if LABEL_COL not in df.columns:
        raise ValueError(f"Dataset must contain label column: {LABEL_COL}")
    X, y, meta = build_sliding_window_features(df, config=config, label_col=LABEL_COL)
    X_train, X_test, y_train, y_test, meta_train, meta_test = train_test_split_no_leakage(X, y, meta, config)
    models = train_models(X_train, y_train, config=config)
    metrics = []
    prediction_table = meta_test.reset_index(drop=True).copy()
    for name, model in models.items():
        y_pred = model.predict(X_test)
        metric = evaluate_predictions(name, y_test, y_pred)
        metrics.append(metric)
        prediction_table[f"{name}_pred_int"] = y_pred
        prediction_table[f"{name}_pred_level"] = [risk_level_to_text(v) for v in y_pred]
    save_outputs(output_dir, models, metrics, prediction_table, list(X.columns))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data_path", type=str, default=None)
    parser.add_argument("--generate_synthetic", action="store_true")
    parser.add_argument("--output_dir", type=str, default="b2_outputs")
    parser.add_argument("--window_steps", type=int, default=6)
    args = parser.parse_args()
    run_b2_pipeline(args.data_path, args.generate_synthetic, args.output_dir, args.window_steps)
'''


B3_PYTHON = r'''from __future__ import annotations

import argparse
import json
import os
import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, precision_recall_fscore_support
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, Dataset

MODEL_NAME = "B3_LSTM_AE_v0.4_continuous"


@dataclass
class B3Config:
    window_steps: int = 6
    batch_size: int = 64
    epochs: int = 80
    learning_rate: float = 1e-3
    hidden_dim: int = 64
    latent_dim: int = 32
    num_layers: int = 1
    dropout: float = 0.0
    val_ratio: float = 0.2
    test_start_ratio: float = 0.75
    warning_quantile: float = 0.95
    critical_quantile: float = 0.995
    random_state: int = 42
    output_dir: str = "b3_outputs"


FEATURE_COLS = ["water_temp", "salinity", "ph_value", "oyster_heart_rate", "conductivity", "tds", "heart_rate_quality"]
OPTIONAL_WEATHER_COLS = ["air_temp", "relative_humidity", "precipitation_1h", "wind_angle", "pressure"]
LABEL_COL = "risk_level_int"


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def generate_synthetic_oyster_dataset(n_steps: int = 1400, interval_minutes: int = 10, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    timestamps = pd.date_range(start="2026-01-01 00:00:00", periods=n_steps, freq=f"{interval_minutes}min")
    hour = timestamps.hour + timestamps.minute / 60.0
    circadian = np.sin(2 * np.pi * hour / 24.0)
    salinity = 25.0 + rng.normal(0, 0.25, n_steps)
    conductivity = salinity * 1.65 + rng.normal(0, 0.35, n_steps)
    df = pd.DataFrame({
        "timestamp": timestamps,
        "water_temp": 25.0 + 0.7 * circadian + rng.normal(0, 0.20, n_steps),
        "salinity": salinity,
        "ph_value": 8.05 + rng.normal(0, 0.03, n_steps),
        "oyster_heart_rate": 32.0 + 2.5 * circadian + rng.normal(0, 1.8, n_steps),
        "conductivity": conductivity,
        "tds": conductivity * 640 + rng.normal(0, 70, n_steps),
        "heart_rate_quality": np.clip(0.88 + rng.normal(0, 0.04, n_steps), 0, 1),
        "air_temp": 26.0 + 1.4 * circadian + rng.normal(0, 0.3, n_steps),
        "relative_humidity": 82.0 - 4.0 * circadian + rng.normal(0, 1.5, n_steps),
        "precipitation_1h": np.zeros(n_steps),
        "wind_angle": 120.0 + rng.normal(0, 12.0, n_steps),
        "pressure": 1008.0 + rng.normal(0, 1.2, n_steps),
        "event_label": "none",
        "scenario_id": "S0_baseline",
        "event_id": "event_0",
        "risk_type": "none",
        "risk_level_int": 0,
    })

    def inject_event(start: int, length: int, scenario: str, event_id: str) -> None:
        end = min(start + length, n_steps)
        idx = np.arange(start, end)
        progress = np.linspace(0, 1, len(idx))
        df.loc[idx, "scenario_id"] = scenario
        df.loc[idx, "event_id"] = event_id
        if scenario == "S1_simulated_rain":
            df.loc[idx, "event_label"] = "simulated_rainstorm"
            df.loc[idx, "precipitation_1h"] = 5.0 + 5.0 * progress
            df.loc[idx, "salinity"] -= 8.0 * progress
            df.loc[idx, "conductivity"] -= 12.0 * progress
            df.loc[idx, "tds"] -= 7500.0 * progress
            df.loc[idx, "ph_value"] -= 0.25 * progress
            df.loc[idx, "oyster_heart_rate"] += 10.0 * progress
            df.loc[idx, "risk_type"] = "water_quality_shift"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.65, 2, 1)
        elif scenario == "S2_pH_shift":
            df.loc[idx, "ph_value"] -= 0.75 * progress
            df.loc[idx, "oyster_heart_rate"] += 16.0 * progress
            df.loc[idx, "risk_type"] = "water_quality_shift"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.70, 2, 1)
        elif scenario == "S3_temperature_shift":
            df.loc[idx, "water_temp"] += 6.0 * progress
            df.loc[idx, "oyster_heart_rate"] += 14.0 * progress
            df.loc[idx, "risk_type"] = "water_quality_shift"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.60, 2, 1)
        elif scenario == "S4_sensor_fault":
            df.loc[idx, "heart_rate_quality"] = np.where(np.arange(len(idx)) % 2 == 0, 0.15, 0.95)
            df.loc[idx, "oyster_heart_rate"] = np.where(np.arange(len(idx)) % 2 == 0, 0.0, 120.0)
            df.loc[idx, "risk_type"] = "sensor_fault"
            df.loc[idx, "risk_level_int"] = 1
        elif scenario == "S5_compound_shift":
            df.loc[idx, "water_temp"] += 5.0 * progress
            df.loc[idx, "salinity"] -= 5.0 * progress
            df.loc[idx, "conductivity"] -= 8.0 * progress
            df.loc[idx, "tds"] -= 5000.0 * progress
            df.loc[idx, "ph_value"] -= 0.45 * progress
            df.loc[idx, "oyster_heart_rate"] += 20.0 * progress
            df.loc[idx, "risk_type"] = "compound"
            df.loc[idx, "risk_level_int"] = np.where(progress > 0.55, 2, 1)

    for event in [
        (180, 60, "S1_simulated_rain", "event_s1_1"),
        (360, 60, "S2_pH_shift", "event_s2_1"),
        (540, 70, "S3_temperature_shift", "event_s3_1"),
        (720, 35, "S4_sensor_fault", "event_s4_1"),
        (900, 75, "S5_compound_shift", "event_s5_1"),
        (1120, 60, "S2_pH_shift", "event_s2_2"),
    ]:
        inject_event(*event)
    for col, low, high in [
        ("water_temp", 0, 40), ("salinity", 0, 45), ("ph_value", 6.0, 9.5),
        ("oyster_heart_rate", 0, 140), ("conductivity", 0, 100), ("tds", 0, 100000), ("heart_rate_quality", 0, 1),
    ]:
        df[col] = df[col].clip(low, high)
    return df


def build_windows(df: pd.DataFrame, feature_cols: List[str], window_steps: int, label_col: str = LABEL_COL) -> Tuple[np.ndarray, np.ndarray, pd.DataFrame]:
    df = df.copy()
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
        df = df.sort_values("timestamp").reset_index(drop=True)
    missing = [c for c in feature_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Missing feature columns: {missing}")
    if label_col not in df.columns:
        raise ValueError(f"Missing label column: {label_col}")
    values = df[feature_cols].apply(pd.to_numeric, errors="coerce").interpolate().ffill().bfill().values
    labels = df[label_col].astype(int).values
    X_windows, y_windows, meta_rows = [], [], []
    for i in range(window_steps - 1, len(df)):
        X_windows.append(values[i - window_steps + 1:i + 1])
        y_windows.append(labels[i])
        current = df.iloc[i]
        meta_rows.append({
            "row_index": int(i),
            "timestamp": current.get("timestamp", ""),
            "scenario_id": current.get("scenario_id", ""),
            "event_id": current.get("event_id", ""),
            "event_label": current.get("event_label", ""),
            "risk_type": current.get("risk_type", ""),
            "true_risk_level_int": int(labels[i]),
        })
    return np.asarray(X_windows, dtype=np.float32), np.asarray(y_windows, dtype=int), pd.DataFrame(meta_rows)


def split_for_lstm_ae(X: np.ndarray, y: np.ndarray, meta: pd.DataFrame, config: B3Config):
    n = len(X)
    test_start = int(n * config.test_start_ratio)
    train_val_idx = np.arange(0, test_start)
    test_idx = np.arange(test_start, n)
    normal_idx = train_val_idx[y[train_val_idx] == 0]
    if len(normal_idx) < 20:
        raise ValueError(f"Not enough normal windows for LSTM-AE training: {len(normal_idx)}")
    rng = np.random.default_rng(config.random_state)
    rng.shuffle(normal_idx)
    val_size = max(1, int(len(normal_idx) * config.val_ratio))
    val_idx = normal_idx[:val_size]
    train_idx = normal_idx[val_size:]
    return X[train_idx], X[val_idx], X[test_idx], y[test_idx], meta.iloc[test_idx].reset_index(drop=True), train_idx, val_idx, test_idx


class WindowDataset(Dataset):
    def __init__(self, X: np.ndarray):
        self.X = torch.tensor(X, dtype=torch.float32)
    def __len__(self):
        return len(self.X)
    def __getitem__(self, idx):
        return self.X[idx]


class LSTMAutoencoder(nn.Module):
    def __init__(self, n_features: int, hidden_dim: int = 64, latent_dim: int = 32, num_layers: int = 1, dropout: float = 0.0):
        super().__init__()
        self.encoder = nn.LSTM(input_size=n_features, hidden_size=hidden_dim, num_layers=num_layers, batch_first=True, dropout=dropout if num_layers > 1 else 0.0)
        self.to_latent = nn.Linear(hidden_dim, latent_dim)
        self.from_latent = nn.Linear(latent_dim, hidden_dim)
        self.decoder = nn.LSTM(input_size=hidden_dim, hidden_size=hidden_dim, num_layers=num_layers, batch_first=True, dropout=dropout if num_layers > 1 else 0.0)
        self.output_layer = nn.Linear(hidden_dim, n_features)
    def forward(self, x):
        batch_size, seq_len, _ = x.size()
        _, (h_n, _) = self.encoder(x)
        z = self.to_latent(h_n[-1])
        decoder_input = self.from_latent(z).unsqueeze(1).repeat(1, seq_len, 1)
        decoded, _ = self.decoder(decoder_input)
        return self.output_layer(decoded)


def fit_scaler(X_train: np.ndarray) -> StandardScaler:
    scaler = StandardScaler()
    n_samples, seq_len, n_features = X_train.shape
    scaler.fit(X_train.reshape(-1, n_features))
    return scaler


def transform_windows(X: np.ndarray, scaler: StandardScaler) -> np.ndarray:
    n_samples, seq_len, n_features = X.shape
    return scaler.transform(X.reshape(-1, n_features)).reshape(n_samples, seq_len, n_features).astype(np.float32)


def train_lstm_ae(X_train: np.ndarray, X_val: np.ndarray, config: B3Config, device: torch.device) -> LSTMAutoencoder:
    model = LSTMAutoencoder(X_train.shape[-1], config.hidden_dim, config.latent_dim, config.num_layers, config.dropout).to(device)
    train_loader = DataLoader(WindowDataset(X_train), batch_size=config.batch_size, shuffle=True)
    val_loader = DataLoader(WindowDataset(X_val), batch_size=config.batch_size, shuffle=False)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    criterion = nn.MSELoss()
    best_val_loss, best_state, bad_epochs = float("inf"), None, 0
    for epoch in range(1, config.epochs + 1):
        model.train()
        for batch in train_loader:
            batch = batch.to(device)
            optimizer.zero_grad()
            loss = criterion(model(batch), batch)
            loss.backward()
            optimizer.step()
        model.eval()
        val_losses = []
        with torch.no_grad():
            for batch in val_loader:
                batch = batch.to(device)
                val_losses.append(criterion(model(batch), batch).item())
        val_loss = float(np.mean(val_losses)) if val_losses else 0.0
        if val_loss < best_val_loss:
            best_val_loss, best_state, bad_epochs = val_loss, model.state_dict(), 0
        else:
            bad_epochs += 1
        if bad_epochs >= 10:
            break
    if best_state is not None:
        model.load_state_dict(best_state)
    return model


def compute_reconstruction_errors(model: LSTMAutoencoder, X: np.ndarray, device: torch.device, batch_size: int = 128) -> np.ndarray:
    loader = DataLoader(WindowDataset(X), batch_size=batch_size, shuffle=False)
    errors = []
    model.eval()
    with torch.no_grad():
        for batch in loader:
            batch = batch.to(device)
            recon = model(batch)
            errors.extend(torch.mean((recon - batch) ** 2, dim=(1, 2)).cpu().numpy().tolist())
    return np.asarray(errors, dtype=float)


def determine_thresholds(val_errors: np.ndarray, config: B3Config) -> Tuple[float, float]:
    warning_th = float(np.quantile(val_errors, config.warning_quantile))
    critical_th = float(np.quantile(val_errors, config.critical_quantile))
    if critical_th <= warning_th:
        critical_th = warning_th * 1.5
    return warning_th, critical_th


def predict_from_errors(errors: np.ndarray, warning_th: float, critical_th: float) -> np.ndarray:
    pred = np.zeros(len(errors), dtype=int)
    pred[errors > warning_th] = 1
    pred[errors > critical_th] = 2
    return pred


def risk_level_to_text(level: int) -> str:
    return {0: "normal", 1: "warning", 2: "critical"}.get(int(level), "unknown")


def evaluate_b3(y_true: np.ndarray, y_pred: np.ndarray) -> Dict:
    labels = sorted(list(set(y_true.tolist()) | set(y_pred.tolist())))
    precision_macro, recall_macro, f1_macro, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average="macro", zero_division=0)
    y_true_bin = (y_true > 0).astype(int)
    y_pred_bin = (y_pred > 0).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true_bin, y_pred_bin, labels=[0, 1]).ravel()
    abnormal_precision = tp / (tp + fp) if (tp + fp) else 0.0
    abnormal_recall = tp / (tp + fn) if (tp + fn) else 0.0
    abnormal_f1 = 2 * abnormal_precision * abnormal_recall / (abnormal_precision + abnormal_recall) if (abnormal_precision + abnormal_recall) else 0.0
    return {
        "model": MODEL_NAME,
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision_macro": float(precision_macro),
        "recall_macro": float(recall_macro),
        "f1_macro": float(f1_macro),
        "abnormal_precision": float(abnormal_precision),
        "abnormal_recall": float(abnormal_recall),
        "abnormal_f1": float(abnormal_f1),
        "false_alarm_rate": float(fp / (fp + tn)) if (fp + tn) else 0.0,
        "miss_rate": float(fn / (tp + fn)) if (tp + fn) else 0.0,
        "confusion_matrix_multiclass": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        "classification_report": classification_report(y_true, y_pred, labels=labels, zero_division=0, output_dict=True),
    }


def unified_output_from_prediction(pred_int: int, score: float, warning_th: float, critical_th: float) -> Dict:
    risk_level = risk_level_to_text(pred_int)
    risk_type = "temporal_anomaly" if pred_int > 0 else "none"
    confidence = min(1.0, float(score / critical_th)) if critical_th > 0 else 0.0
    simple_output = {
        "final_route": "LSTM_AE_FINAL",
        "risk_level": risk_level,
        "risk_type": "water_quality_shift" if risk_type == "temporal_anomaly" else "none",
        "confidence": confidence,
        "decision_summary": f"{MODEL_NAME}: reconstruction score={score:.6f}, warning_th={warning_th:.6f}, critical_th={critical_th:.6f}.",
        "recommended_action": "复核水温、盐度、pH、心率的连续变化。" if pred_int > 0 else "保持常规连续监测。",
    }
    return {**simple_output, "final_display_message": simple_output["decision_summary"], "simple_output_json": json.dumps(simple_output, ensure_ascii=False), "final_output_json": json.dumps({"model": MODEL_NAME, **simple_output}, ensure_ascii=False)}


def save_outputs(output_dir: str, model: LSTMAutoencoder, scaler: StandardScaler, metrics: Dict, predictions: pd.DataFrame, feature_cols: List[str], thresholds: Dict) -> None:
    os.makedirs(output_dir, exist_ok=True)
    with open(os.path.join(output_dir, "b3_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    with open(os.path.join(output_dir, "b3_thresholds.json"), "w", encoding="utf-8") as f:
        json.dump(thresholds, f, ensure_ascii=False, indent=2)
    with open(os.path.join(output_dir, "b3_feature_columns.json"), "w", encoding="utf-8") as f:
        json.dump(feature_cols, f, ensure_ascii=False, indent=2)
    predictions.to_csv(os.path.join(output_dir, "b3_predictions.csv"), index=False, encoding="utf-8-sig")
    torch.save(model.state_dict(), os.path.join(output_dir, "B3_LSTM_AE_model.pt"))
    joblib.dump(scaler, os.path.join(output_dir, "B3_scaler.joblib"))


def run_b3_pipeline(data_path: Optional[str], generate_synthetic: bool, output_dir: str, window_steps: int, epochs: int, use_weather: bool) -> None:
    config = B3Config(window_steps=window_steps, epochs=epochs, output_dir=output_dir)
    set_seed(config.random_state)
    os.makedirs(output_dir, exist_ok=True)
    if generate_synthetic:
        df = generate_synthetic_oyster_dataset()
        df.to_csv(os.path.join(output_dir, "synthetic_oyster_dataset.csv"), index=False, encoding="utf-8-sig")
    else:
        if not data_path:
            raise ValueError("Please provide --data_path or use --generate_synthetic.")
        df = pd.read_csv(data_path)
    feature_cols = FEATURE_COLS.copy()
    if use_weather:
        feature_cols.extend([col for col in OPTIONAL_WEATHER_COLS if col in df.columns])
    X, y, meta = build_windows(df, feature_cols, config.window_steps, LABEL_COL)
    X_train, X_val, X_test, y_test, meta_test, *_ = split_for_lstm_ae(X, y, meta, config)
    scaler = fit_scaler(X_train)
    X_train_s, X_val_s, X_test_s = transform_windows(X_train, scaler), transform_windows(X_val, scaler), transform_windows(X_test, scaler)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = train_lstm_ae(X_train_s, X_val_s, config, device)
    val_errors = compute_reconstruction_errors(model, X_val_s, device, config.batch_size)
    test_errors = compute_reconstruction_errors(model, X_test_s, device, config.batch_size)
    warning_th, critical_th = determine_thresholds(val_errors, config)
    y_pred = predict_from_errors(test_errors, warning_th, critical_th)
    metrics = evaluate_b3(y_test, y_pred)
    prediction_table = meta_test.copy()
    prediction_table["true_risk_level_int"] = y_test
    prediction_table["true_risk_level"] = [risk_level_to_text(v) for v in y_test]
    prediction_table["b3_anomaly_score"] = test_errors
    prediction_table["b3_pred_int"] = y_pred
    prediction_table["b3_pred_level"] = [risk_level_to_text(v) for v in y_pred]
    thresholds = {"warning_threshold": warning_th, "critical_threshold": critical_th, "threshold_source": "normal validation reconstruction errors"}
    save_outputs(output_dir, model, scaler, metrics, prediction_table, feature_cols, thresholds)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data_path", type=str, default=None)
    parser.add_argument("--generate_synthetic", action="store_true")
    parser.add_argument("--output_dir", type=str, default="b3_outputs")
    parser.add_argument("--window_steps", type=int, default=6)
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--use_weather", action="store_true")
    args = parser.parse_args()
    run_b3_pipeline(args.data_path, args.generate_synthetic, args.output_dir, args.window_steps, args.epochs, args.use_weather)
'''


def replace_app_name(text: str, config: BaselineConfig) -> str:
    return re.sub(r"name: Baseline_[^\n]+", f"name: {config.app_name}", text, count=1)


def replace_sql(text: str, expected_count: int) -> str:
    pattern = r'value: "SELECT\\n    timestamp,\\n    water_temp,\\n    dissolved_oxygen,[\s\S]*?LIMIT 1;"'
    text, latest_count = re.subn(pattern, LATEST_SQL, text, count=1)
    history_pattern = (
        r'value: "SELECT\\n    timestamp,\\n    water_temp,\\n    dissolved_oxygen,[\s\S]*?'
        r'WHERE timestamp >= \([\\n\s\S]*?ORDER BY timestamp ASC;"'
    )
    text, history_count = re.subn(history_pattern, HISTORY_SQL, text, count=1)
    actual = latest_count + history_count
    if actual != expected_count:
        raise RuntimeError(f"SQL 替换数量不对: expected={expected_count}, actual={actual}")
    return text


def replace_code_node_by_title(text: str, title: str, code: str) -> str:
    return b6.replace_code_node_by_title(text, title, code)


def replace_outputs_by_title(text: str, title: str, outputs: str) -> str:
    return b6.replace_outputs_by_title(text, title, outputs)


def replace_system_prompt_by_title(text: str, title: str, prompt: str) -> str:
    return b6.replace_system_prompt_by_title(text, title, prompt)


def apply_yml_transform(text: str, config: BaselineConfig) -> str:
    text = replace_app_name(text, config)
    if config.kind == "b1":
        text = replace_sql(text, expected_count=1)
        text = replace_code_node_by_title(text, "传统硬阈值判断", B1_CODE)
        text = replace_outputs_by_title(text, "传统硬阈值判断", B1_OUTPUTS)
    elif config.kind == "b4":
        text = replace_sql(text, expected_count=2)
        text = replace_code_node_by_title(text, "原始输入构建器", B4_INPUT_CODE)
        text = replace_outputs_by_title(text, "原始输入构建器", B4_INPUT_OUTPUTS)
        text = replace_system_prompt_by_title(text, "Single LLM", B4_PROMPT)
        text = replace_code_node_by_title(text, "解析json", B4_PARSER_CODE)
        text = replace_outputs_by_title(text, "解析json", PARSER_OUTPUTS)
    elif config.kind == "b5":
        text = replace_sql(text, expected_count=2)
        text = replace_code_node_by_title(text, "原始输入与RAG查询构建器", B5_INPUT_CODE)
        text = replace_outputs_by_title(text, "原始输入与RAG查询构建器", B5_INPUT_OUTPUTS)
        text = replace_code_node_by_title(text, "RAG上下文整理器", B5_RAG_CONTEXT_CODE)
        text = replace_outputs_by_title(text, "RAG上下文整理器", B5_RAG_OUTPUTS)
        text = replace_system_prompt_by_title(text, "LLM", B5_PROMPT)
        text = replace_code_node_by_title(text, "代码执行 3", B5_PARSER_CODE)
        text = replace_outputs_by_title(text, "代码执行 3", PARSER_OUTPUTS)
    else:
        raise RuntimeError(f"未知基线类型: {config.kind}")

    text = replace_outputs_by_title(text, config.end_title, end_outputs_for(config.end_source_id))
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
    block = extract_node_block(text.replace("\r\n", "\n"), title)
    outputs_match = re.search(r"\n        outputs:\n([\s\S]*?)\n        selected:", block)
    if not outputs_match:
        raise RuntimeError(f"找不到结束节点 outputs: {title}")
    return re.findall(r"\n\s+variable: ([^\n]+)", outputs_match.group(1))


def validate_text(text: str, name: str) -> None:
    hits = [term for term in FORBIDDEN_TERMS if term in text]
    if hits:
        raise RuntimeError(f"{name} 仍含旧路线术语: {hits}")
    for term in ["water_temp", "salinity", "ph_value", "oyster_heart_rate"]:
        if term not in text:
            raise RuntimeError(f"{name} 缺少核心变量: {term}")


def validate_yml(text: str, config: BaselineConfig) -> None:
    validate_text(text, config.dest_name)
    variables = extract_end_node_variables(text, config.end_title)
    if variables != FINAL_VISIBLE_FIELDS:
        raise RuntimeError(f"{config.dest_name} 输出字段不一致: {variables}")
    compile(B1_CODE, "B1_CODE", "exec")
    compile(B4_INPUT_CODE, "B4_INPUT_CODE", "exec")
    compile(B5_INPUT_CODE, "B5_INPUT_CODE", "exec")
    compile(B5_RAG_CONTEXT_CODE, "B5_RAG_CONTEXT_CODE", "exec")
    compile(B4_PARSER_CODE, "B4_PARSER_CODE", "exec")
    compile(B5_PARSER_CODE, "B5_PARSER_CODE", "exec")


def build_yml(config: BaselineConfig, out_dir: Path) -> Path:
    text = (SRC_DIR / config.source_name).read_text(encoding="utf-8")
    text = apply_yml_transform(text, config)
    validate_yml(text, config)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / config.dest_name
    dest.write_text(text, encoding="utf-8")
    return dest


def build_python(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = [
        (out_dir / PYTHON_DEST_NAMES[0], B2_PYTHON),
        (out_dir / PYTHON_DEST_NAMES[1], B3_PYTHON),
    ]
    paths = []
    for path, text in outputs:
        validate_text(text, path.name)
        compile(text, path.name, "exec")
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths


def build_all(out_dir: Path | None = None) -> list[Path]:
    out_dir = out_dir or DEFAULT_OUT_DIR
    paths = [build_yml(config, out_dir) for config in BASELINE_CONFIGS]
    paths.extend(build_python(out_dir))
    return paths


def main() -> None:
    for path in build_all():
        print(path)


if __name__ == "__main__":
    main()
