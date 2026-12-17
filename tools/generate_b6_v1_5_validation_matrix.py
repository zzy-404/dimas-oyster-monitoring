from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from tools.dimas_contract_v1 import evaluate_window


ROOT = Path(__file__).resolve().parents[1]
BASE_PATH = ROOT / "tests" / "fixtures" / "dimas_window_normal.json"
OUTPUT_DIR = ROOT / "tests" / "generated" / "b6_v1_5_matrix"


def _base(case_id: str) -> dict[str, Any]:
    payload = json.loads(BASE_PATH.read_text(encoding="utf-8"))
    payload["window_id"] = f"B6MATRIX_{case_id}"
    payload["run_id"] = "b6_v1_5_validation_matrix"
    payload["data_source"] = "replay"
    return payload


def _set_water_shift(
    payload: dict[str, Any],
    variable: str,
    *,
    mean: float,
    minimum: float,
    maximum: float,
    slope: float,
    robust_z: float,
) -> None:
    payload["water_quality"][variable].update(
        {
            "mean": mean,
            "min": minimum,
            "max": maximum,
            "std": round(abs(maximum - minimum) / 4, 3),
            "slope_per_min": slope,
            "baseline_robust_z": robust_z,
            "quality_flag": "good",
            "change_flag": "shift",
        }
    )


def _set_heart_pattern(
    payload: dict[str, Any], pattern: str, abnormal_count: int = 4
) -> None:
    individuals = payload["heart_rate"]["individuals"]
    for index, item in enumerate(individuals[:abnormal_count]):
        if pattern == "elevated" or (pattern == "mixed" and index < abnormal_count // 2):
            delta = 10.0
            robust_z = 3.2
            direction = "elevated"
        else:
            delta = -9.0
            robust_z = -3.2
            direction = "depressed"
        baseline = float(item["baseline_bpm"])
        mean = max(5.0, baseline + delta)
        item.update(
            {
                "bpm_mean": round(mean, 2),
                "bpm_min": round(max(3.0, mean - 2.0), 2),
                "bpm_max": round(mean + 2.0, 2),
                "bpm_std": 1.2,
                "deviation_pct": round(delta / baseline * 100.0, 2),
                "robust_z": robust_z,
                "direction": direction,
                "abnormal": True,
            }
        )
    heart_rate = payload["heart_rate"]
    heart_rate.update(
        {
            "abnormal_oyster_count": abnormal_count,
            "abnormal_ratio": abnormal_count / 8,
            "median_robust_z": 0.0 if pattern == "mixed" else (2.8 if pattern == "elevated" else -2.8),
            "group_direction": pattern,
        }
    )


def _set_event(
    payload: dict[str, Any], event_id: str, event_type: str, *, visible: bool, note: str
) -> None:
    payload["event_context"] = {
        "present": True,
        "visible_to_agents": visible,
        "event_id": event_id,
        "event_type": event_type,
        "phase": "during",
        "event_start": "2026-07-20T02:02:00Z",
        "event_end": "2026-07-20T02:08:00Z",
        "note": note,
    }


def build_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    def add(case_id: str, category: str, title: str, payload: dict[str, Any] | str) -> None:
        cases.append(
            {
                "case_id": case_id,
                "category": category,
                "title": title,
                "payload": payload,
            }
        )

    normal_a = _base("Q01_NORMAL_A")
    add("Q01_NORMAL_A", "快速路径", "正常实时窗口复测一", normal_a)

    normal_b = _base("Q02_NORMAL_B")
    normal_b["water_quality"]["temperature_c"].update(
        {"mean": 25.4, "min": 25.2, "max": 25.6, "baseline_robust_z": 0.6}
    )
    add("Q02_NORMAL_B", "快速路径", "正常窗口轻微自然波动", normal_b)

    normal_c = _base("Q03_NORMAL_C")
    normal_c["heart_rate"]["median_robust_z"] = -0.4
    add("Q03_NORMAL_C", "快速路径", "正常回放窗口复测二", normal_c)

    baseline_a = _base("Q04_BASELINE_A")
    baseline_a["heart_rate"]["baseline_ready"] = False
    add("Q04_BASELINE_A", "基线阶段", "心率基线尚未建立", baseline_a)

    baseline_b = _base("Q05_BASELINE_B")
    baseline_b["heart_rate"]["baseline_ready"] = False
    baseline_b["heart_rate"]["median_robust_z"] = None
    add("Q05_BASELINE_B", "基线阶段", "心率基线阶段重复验证", baseline_b)

    invalid_unknown = _base("Q06_INPUT_UNKNOWN")
    invalid_unknown["unexpected_field"] = "contract_should_reject"
    add("Q06_INPUT_UNKNOWN", "入口校验", "含未知顶层字段", invalid_unknown)

    invalid_duration = _base("Q07_INPUT_DURATION")
    invalid_duration["window"]["duration_seconds"] = 300
    add("Q07_INPUT_DURATION", "入口校验", "窗口时长违反十分钟协议", invalid_duration)

    do_a = _base("W01_DO_DROP_A")
    _set_water_shift(do_a, "dissolved_oxygen_mg_l", mean=4.9, minimum=4.5, maximum=5.4, slope=-0.11, robust_z=-3.3)
    add("W01_DO_DROP_A", "水质首审", "溶解氧持续下降", do_a)

    do_b = _base("W02_DO_DROP_B")
    _set_water_shift(do_b, "dissolved_oxygen_mg_l", mean=4.2, minimum=3.8, maximum=4.8, slope=-0.15, robust_z=-4.1)
    add("W02_DO_DROP_B", "水质首审", "更强溶解氧下降复测", do_b)

    temperature = _base("W03_TEMP_RISE")
    _set_water_shift(temperature, "temperature_c", mean=29.6, minimum=28.8, maximum=30.2, slope=0.18, robust_z=3.7)
    add("W03_TEMP_RISE", "水质首审", "水温上升", temperature)

    salinity = _base("W04_SALINITY_DROP")
    _set_water_shift(salinity, "salinity_ppt", mean=20.8, minimum=19.9, maximum=22.0, slope=-0.21, robust_z=-3.8)
    salinity["water_quality"]["conductivity_ms_cm"].update(
        {"mean": 33.1, "min": 31.9, "max": 35.0, "slope_per_min": -0.3, "baseline_robust_z": -3.5, "change_flag": "shift"}
    )
    add("W04_SALINITY_DROP", "水质首审", "盐度与电导率一致下降", salinity)

    ph_drop = _base("W05_PH_DROP")
    _set_water_shift(ph_drop, "ph", mean=7.55, minimum=7.42, maximum=7.72, slope=-0.04, robust_z=-3.6)
    add("W05_PH_DROP", "水质首审", "pH下降", ph_drop)

    compound_water = _base("W06_WATER_COMPOUND")
    _set_water_shift(compound_water, "temperature_c", mean=29.2, minimum=28.6, maximum=29.9, slope=0.16, robust_z=3.4)
    _set_water_shift(compound_water, "dissolved_oxygen_mg_l", mean=4.6, minimum=4.1, maximum=5.1, slope=-0.13, robust_z=-3.7)
    add("W06_WATER_COMPOUND", "水质首审", "升温与溶解氧下降复合水质变化", compound_water)

    heart_up = _base("P01_HEART_UP")
    _set_heart_pattern(heart_up, "elevated")
    add("P01_HEART_UP", "生理首审", "四只牡蛎群体心率升高", heart_up)

    heart_down = _base("P02_HEART_DOWN")
    _set_heart_pattern(heart_down, "depressed")
    add("P02_HEART_DOWN", "生理首审", "四只牡蛎群体心率降低", heart_down)

    heart_mixed = _base("P03_HEART_MIXED")
    _set_heart_pattern(heart_mixed, "mixed")
    add("P03_HEART_MIXED", "生理首审", "个体心率方向混合", heart_mixed)

    combined_a = _base("C01_DO_HEART_UP")
    _set_water_shift(combined_a, "dissolved_oxygen_mg_l", mean=4.7, minimum=4.2, maximum=5.2, slope=-0.12, robust_z=-3.6)
    _set_heart_pattern(combined_a, "elevated")
    add("C01_DO_HEART_UP", "跨域组合", "溶解氧下降伴群体心率升高", combined_a)

    combined_b = _base("C02_TEMP_HEART_DOWN")
    _set_water_shift(combined_b, "temperature_c", mean=29.8, minimum=29.0, maximum=30.5, slope=0.19, robust_z=3.9)
    _set_heart_pattern(combined_b, "depressed")
    add("C02_TEMP_HEART_DOWN", "跨域组合", "升温伴群体心率降低", combined_b)

    salinity_fault = _base("S01_SALINITY_SPIKE")
    salinity_fault["water_quality"]["salinity_ppt"].update(
        {
            "mean": 42.0,
            "min": 24.9,
            "max": 48.0,
            "std": 8.1,
            "slope_per_min": 2.4,
            "quality_flag": "poor",
            "baseline_robust_z": 8.0,
            "change_flag": "spike",
        }
    )
    salinity_fault["data_quality"].update(
        {"water_quality_valid": False, "flags": ["salinity_conductivity_inconsistent"]}
    )
    add("S01_SALINITY_SPIKE", "传感器与二审", "盐度突跳且与电导率不一致", salinity_fault)

    do_missing = _base("S02_DO_MISSING")
    do_missing["water_quality"]["dissolved_oxygen_mg_l"].update(
        {
            "mean": None,
            "min": None,
            "max": None,
            "std": None,
            "slope_per_min": None,
            "valid_count": 0,
            "missing_rate": 1.0,
            "quality_flag": "missing",
            "baseline_robust_z": None,
            "change_flag": "unknown",
        }
    )
    do_missing["data_quality"].update(
        {"water_quality_valid": False, "flags": ["dissolved_oxygen_channel_missing"]}
    )
    add("S02_DO_MISSING", "传感器与二审", "溶解氧通道完全缺失", do_missing)

    heart_quality = _base("S03_HEART_LOW_QUALITY")
    for item in heart_quality["heart_rate"]["individuals"][:4]:
        item.update(
            {
                "valid_minutes": 2,
                "missing_rate": 0.8,
                "signal_quality": 0.2,
                "quality_flag": "poor",
                "robust_z": None,
                "direction": "unknown",
                "abnormal": False,
            }
        )
    heart_quality["heart_rate"].update(
        {
            "valid_oyster_count": 4,
            "abnormal_oyster_count": 0,
            "abnormal_ratio": 0.0,
            "median_robust_z": None,
            "group_direction": "unknown",
        }
    )
    heart_quality["data_quality"].update(
        {"heart_rate_valid": False, "flags": ["heart_rate_channels_below_minimum"]}
    )
    add("S03_HEART_LOW_QUALITY", "传感器与二审", "四路心率信号质量不足", heart_quality)

    gross_ph = _base("S04_PH_GROSS_RANGE")
    gross_ph["water_quality"]["ph"].update(
        {"mean": 15.2, "min": 15.0, "max": 15.4, "quality_flag": "good", "baseline_robust_z": 0.2, "change_flag": "stable"}
    )
    add("S04_PH_GROSS_RANGE", "传感器与二审", "pH超出物理范围", gross_ph)

    visible_rain = _base("E01_VISIBLE_RAIN")
    _set_water_shift(visible_rain, "salinity_ppt", mean=20.2, minimum=19.4, maximum=21.3, slope=-0.22, robust_z=-4.0)
    _set_event(visible_rain, "EVT-B6MATRIX-RAIN", "freshwater_addition", visible=True, note="模拟暴雨淡水输入，事件标签允许智能体读取。")
    add("E01_VISIBLE_RAIN", "事件上下文", "可见模拟暴雨伴盐度下降", visible_rain)

    visible_change = _base("E02_VISIBLE_WATER_CHANGE")
    _set_event(visible_change, "EVT-B6MATRIX-WATER-CHANGE", "partial_water_change", visible=True, note="部分换水事件，传感器窗口保持稳定。")
    add("E02_VISIBLE_WATER_CHANGE", "事件上下文", "仅事件触发且水质稳定", visible_change)

    hidden_rain = _base("E03_HIDDEN_RAIN")
    _set_water_shift(hidden_rain, "salinity_ppt", mean=21.0, minimum=20.3, maximum=22.1, slope=-0.2, robust_z=-3.5)
    _set_event(hidden_rain, "EVT-B6MATRIX-HIDDEN", "freshwater_addition", visible=False, note="隐藏事件说明，不得进入智能体上下文。")
    add("E03_HIDDEN_RAIN", "事件上下文", "隐藏事件伴盐度下降防泄漏测试", hidden_rain)

    forced = _base("F01_FORCED_NORMAL")
    forced["force_full_analysis"] = True
    add("F01_FORCED_NORMAL", "强制分析", "正常窗口强制运行完整链路", forced)

    return cases


def write_cases() -> list[dict[str, Any]]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, Any]] = []
    for case in build_cases():
        payload = case["payload"]
        extension = ".json" if isinstance(payload, dict) else ".txt"
        filename = f"{case['case_id']}{extension}"
        path = OUTPUT_DIR / filename
        if isinstance(payload, dict):
            text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        else:
            text = payload
        path.write_text(text, encoding="utf-8")
        decision = evaluate_window(payload)
        manifest.append(
            {
                "case_id": case["case_id"],
                "category": case["category"],
                "title": case["title"],
                "filename": filename,
                "expected_entry_route": decision["analysis_route"],
                "expected_entry_status": decision["status"],
                "expected_full_analysis": decision["full_analysis_required"],
                "trigger_reasons": decision["trigger_reasons"],
                "event_context_used": decision["event_context_used"],
            }
        )
    (OUTPUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


if __name__ == "__main__":
    generated = write_cases()
    print(f"generated={len(generated)}")
    for item in generated:
        print(
            f"{item['case_id']}\t{item['category']}\t"
            f"{item['expected_entry_route']}\t{item['title']}"
        )
