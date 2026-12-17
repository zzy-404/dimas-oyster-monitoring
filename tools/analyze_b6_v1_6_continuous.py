from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

import yaml
from jsonschema import Draft202012Validator


FULL_ROUTES = {
    "FULL_ANALYSIS_WATER",
    "FULL_ANALYSIS_PHYSIO",
    "FULL_ANALYSIS_SENSOR",
    "FULL_ANALYSIS_COMBINED",
    "FULL_ANALYSIS_FORCED",
    "FULL_ANALYSIS_EVENT",
}
FINAL_ROUTES = {"FIRST_PASS_FINAL", "SECOND_PASS_FINAL"}
REQUIRED_RAG_STAGES = {
    "water",
    "physiological",
    "sensor",
    "verified_memory",
    "first_adjudication",
}
E2E_OPTIONAL_NODES = {
    "写入草稿本知识库（首轮）",
    "首轮草稿写入结果整理",
}
TEXT_KEYS = {"summary", "action", "observation"}
CAUSAL_PATTERN = re.compile(
    r"(?:水温|盐度|pH|溶解氧|水质).{0,40}(?:导致|造成|引起).{0,40}(?:心率|生理|异常|健康)",
)
NEGATION_PATTERN = re.compile(r"(?:不|未|无法|不能|不得|尚不能|未证实|不用于确认)")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def iter_named_values(value: Any, path: tuple[str, ...] = ()) -> Iterable[tuple[tuple[str, ...], Any]]:
    if isinstance(value, dict):
        for key, item in value.items():
            current = (*path, str(key))
            yield current, item
            yield from iter_named_values(item, current)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from iter_named_values(item, (*path, f"[{index}]"))


def contains_history_observation(domain: Any) -> bool:
    if not isinstance(domain, dict):
        return False
    return any(
        isinstance(item, dict) and item.get("evidence_source") == "history_60m"
        for item in domain.get("observations", [])
    )


def chinese_text_issues(result: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    for path, value in iter_named_values(result):
        if not path or path[-1] not in TEXT_KEYS:
            continue
        label = ".".join(path)
        if not isinstance(value, str) or not value.strip():
            issues.append(f"{label}为空或不是字符串")
        elif not re.search(r"[\u4e00-\u9fff]", value):
            issues.append(f"{label}缺少中文自由文本：{value}")
    return issues


def causal_overclaim_issues(result: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    texts = [
        str(result.get("summary", "")),
        str(result.get("action", "")),
        *[
            str(item.get("observation", ""))
            for item in result.get("evidence", [])
            if isinstance(item, dict)
        ],
    ]
    for text in texts:
        for match in CAUSAL_PATTERN.finditer(text):
            prefix = text[max(0, match.start() - 20) : match.end()]
            if not NEGATION_PATTERN.search(prefix):
                issues.append(f"存在未经证实的因果表述：{match.group(0)}")
    return issues


def domain_boundary_issues(domains: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    checks = {
        "water_quality": re.compile(r"心率|生理偏离|个体基线"),
        "water_second_pass": re.compile(r"心率|生理偏离|个体基线"),
        "physiological": re.compile(r"水温|盐度|溶解氧|水质|低氧|酸化|降雨|污染|\bpH\b", re.I),
        "physiological_second_pass": re.compile(
            r"水温|盐度|溶解氧|水质|低氧|酸化|降雨|污染|\bpH\b",
            re.I,
        ),
    }
    for domain_name, pattern in checks.items():
        domain = domains.get(domain_name)
        if not isinstance(domain, dict):
            continue
        texts = [
            str(value)
            for path, value in iter_named_values(domain)
            if path and path[-1] in {"summary", "observation"} and isinstance(value, str)
        ]
        for text in texts:
            if pattern.search(text):
                issues.append(f"{domain_name}领域越界文本：{text}")
    return issues


def validation_issues_and_catches(domains: dict[str, Any], result: dict[str, Any]) -> tuple[list[str], list[str]]:
    issues: list[str] = []
    catches: list[str] = []
    initial_catches: list[str] = []
    unresolved_second_pass: list[str] = []
    validation_groups = {
        "initial": domains.get("validation", {}),
        "second_pass": domains.get("review_validation", {}),
    }
    for group_name, group in validation_groups.items():
        if not isinstance(group, dict):
            continue
        for stage, stage_result in group.items():
            if not isinstance(stage_result, dict):
                issues.append(f"{group_name}.{stage}校验记录不是对象")
                continue
            issue_count = int(stage_result.get("issue_count", 0) or 0)
            unsupported = int(stage_result.get("unsupported_claims_count", 0) or 0)
            violations = int(stage_result.get("domain_violations_count", 0) or 0)
            parse_failed = stage_result.get("parse_ok") is not True
            if parse_failed or issue_count or unsupported or violations:
                detail = (
                    f"{group_name}.{stage}: parse_ok={not parse_failed}, "
                    f"issues={issue_count}, unsupported={unsupported}, violations={violations}"
                )
                catches.append(detail)
                if group_name == "initial":
                    initial_catches.append(detail)
                else:
                    unresolved_second_pass.append(detail)

    normalization = domains.get("review_normalization", {})
    if isinstance(normalization, dict) and int(normalization.get("issue_count", 0) or 0) > 0:
        detail = "second_pass.review_normalization触发"
        catches.append(detail)
        unresolved_second_pass.append(detail)

    safe_downgrade = (
        result.get("status") == "uncertain"
        and result.get("risk_type") == "insufficient_evidence"
        and result.get("needs_human_review") is True
    )
    final_route = result.get("analysis_route")
    if initial_catches and final_route != "SECOND_PASS_FINAL" and not safe_downgrade:
        issues.append("初审结构化校验发现问题后，既未进入二审，也未降级为uncertain并转人工复核")
    if unresolved_second_pass and not safe_downgrade:
        issues.append("二审结构化校验仍有未解决问题，最终结果未降级为uncertain并转人工复核")
    return issues, catches


def expected_case_items(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    items = [dict(item, case_kind="continuous_window") for item in manifest.get("cases", [])]
    items.extend(
        {
            **item,
            "case_kind": "input_error",
            "expected_route": "INPUT_ERROR",
            "expected_trigger_reasons": [],
        }
        for item in manifest.get("input_errors", [])
    )
    return items


def validate_record(
    record: dict[str, Any],
    expected: dict[str, Any],
    case_dir: Path,
    result_validator: Draft202012Validator,
) -> tuple[list[str], list[str], dict[str, Any]]:
    issues: list[str] = []
    catches: list[str] = []
    case_id = str(expected["case_id"])
    result = record.get("result")
    if not isinstance(result, dict):
        return ["result不是对象"], catches, {"case_id": case_id, "issues": ["result不是对象"]}

    if record.get("execution_status") != "succeeded":
        issues.append(f"Dify执行状态不是succeeded：{record.get('execution_status')}")
    raw_data = record.get("raw_response", {}).get("data", {})
    if not isinstance(raw_data, dict) or raw_data.get("status") != "succeeded":
        issues.append("原始响应状态不是succeeded")

    schema_errors = sorted(result_validator.iter_errors(result), key=lambda item: list(item.path))
    issues.extend(f"结果协议错误：{item.message}" for item in schema_errors)

    payload = load_json(case_dir / str(expected["filename"]))
    payload_window_id = payload.get("window_id") if isinstance(payload, dict) else None
    if expected["case_kind"] == "continuous_window" and result.get("window_id") != payload_window_id:
        issues.append(f"window_id不一致：{result.get('window_id')} != {payload_window_id}")

    expected_route = str(expected["expected_route"])
    agent_outputs = result.get("agent_outputs", {})
    entry_route = agent_outputs.get("entry_route") if isinstance(agent_outputs, dict) else None
    final_route = result.get("analysis_route")
    if expected_route in FULL_ROUTES:
        if entry_route != expected_route:
            issues.append(f"完整分析入口错误：预期{expected_route}，实际{entry_route}")
        if final_route not in FINAL_ROUTES:
            issues.append(f"完整分析最终轮次错误：{final_route}")
    else:
        if final_route != expected_route:
            issues.append(f"确定性路由错误：预期{expected_route}，实际{final_route}")
        if entry_route is not None:
            issues.append(f"确定性路径不应产生完整分析入口：{entry_route}")

    expected_triggers = expected.get("expected_trigger_reasons", [])
    if expected["case_kind"] == "continuous_window" and result.get("trigger_reasons") != expected_triggers:
        issues.append(
            "触发原因不一致：预期"
            + json.dumps(expected_triggers, ensure_ascii=False)
            + "，实际"
            + json.dumps(result.get("trigger_reasons"), ensure_ascii=False)
        )

    processing = result.get("processing", {})
    llm_count = processing.get("llm_call_count") if isinstance(processing, dict) else None
    trace = record.get("node_trace", [])
    llm_trace_count = sum(item.get("node_type") == "llm" for item in trace if isinstance(item, dict))
    if llm_count != llm_trace_count:
        issues.append(f"模型调用数与节点记录不一致：{llm_count} != {llm_trace_count}")
    if record.get("run_steps") != len(trace):
        issues.append(f"总步骤数与节点记录不一致：{record.get('run_steps')} != {len(trace)}")
    for node in trace:
        if node.get("status") != "succeeded" or node.get("error"):
            issues.append(f"节点异常：{node.get('title')} / {node.get('status')} / {node.get('error')}")

    if expected_route in FULL_ROUTES:
        if llm_count not in {4, 7} or processing.get("llm_invoked") is not True:
            issues.append(f"完整路径模型调用元数据错误：{processing}")
        if final_route == "FIRST_PASS_FINAL" and llm_count != 4:
            issues.append("首轮终审必须对应4次模型调用")
        if final_route == "SECOND_PASS_FINAL" and llm_count != 7:
            issues.append("二审终审必须对应7次模型调用")

        domains = agent_outputs.get("domains", {}) if isinstance(agent_outputs, dict) else {}
        if not isinstance(domains, dict):
            issues.append("完整路径缺少domains对象")
            domains = {}
        for domain_name in ("water_quality", "physiological", "sensor"):
            if not contains_history_observation(domains.get(domain_name)):
                issues.append(f"{domain_name}缺少history_60m历史观察")
        rag_trace = domains.get("rag_trace", {})
        if not isinstance(rag_trace, dict):
            issues.append("完整路径缺少RAG轨迹")
        else:
            missing_rag = REQUIRED_RAG_STAGES - set(rag_trace)
            if missing_rag:
                issues.append("缺少RAG阶段：" + ", ".join(sorted(missing_rag)))
            for stage, stage_trace in rag_trace.items():
                if not isinstance(stage_trace, dict):
                    issues.append(f"RAG阶段{stage}不是对象")
                    continue
                if not str(stage_trace.get("query", "")).strip():
                    issues.append(f"RAG阶段{stage}缺少动态查询")
                if int(stage_trace.get("unresolved_segment_count", 0) or 0) != 0:
                    issues.append(f"RAG阶段{stage}存在未解析分段")
        validation_issues, validation_catches = validation_issues_and_catches(domains, result)
        issues.extend(validation_issues)
        catches.extend(validation_catches)
        issues.extend(domain_boundary_issues(domains))
    else:
        if llm_count != 0 or processing.get("llm_invoked") is not False:
            issues.append(f"确定性路径不应调用模型：{processing}")

    if expected_route == "BASELINE_BUILDING":
        if (result.get("status"), result.get("risk_type"), result.get("needs_human_review")) != (
            "not_assessed",
            "insufficient_evidence",
            False,
        ):
            issues.append("基线建立阶段的状态、风险或人工复核标记错误")
    elif expected_route == "FAST_PATH_NORMAL":
        if (result.get("status"), result.get("risk_type"), result.get("needs_human_review")) != (
            "normal",
            "none",
            False,
        ):
            issues.append("快速正常路径的状态、风险或人工复核标记错误")
    elif expected_route == "INPUT_ERROR":
        if (result.get("status"), result.get("risk_type"), result.get("needs_human_review")) != (
            "input_error",
            "insufficient_evidence",
            True,
        ):
            issues.append("输入错误路径未正确标记人工复核")
    elif expected_route == "FULL_ANALYSIS_SENSOR":
        if (result.get("status"), result.get("risk_type"), result.get("needs_human_review")) != (
            "sensor_check",
            "sensor_anomaly",
            True,
        ):
            issues.append("传感器硬门控最终状态错误")
        titles = {item.get("title") for item in trace}
        for title in (
            "水质二审智能体",
            "生理二审智能体",
            "最终仲裁智能体",
            "写入草稿本知识库（二审）",
            "二审草稿写入结果整理",
            "二审后是否转人工审核",
        ):
            if title not in titles:
                issues.append(f"传感器案例未覆盖节点：{title}")
    elif expected_route == "FULL_ANALYSIS_EVENT":
        if result.get("event_context_used") is not True or result.get("eligible_for_detection_metric") is not False:
            issues.append("可见事件窗口的事件标记或指标纳入标记错误")

    if "草稿写入失败" in str(result.get("action", "")):
        issues.append("最终动作仍包含草稿写入失败")
    issues.extend(chinese_text_issues(result))
    issues.extend(causal_overclaim_issues(result))

    if case_id == "C11_DO_RECOVERY_1":
        guard = agent_outputs.get("temporal_transition_guard", {}) if isinstance(agent_outputs, dict) else {}
        if guard.get("applied") is not True:
            issues.append("溶解氧恢复首窗未触发确定性时序校正")
        summary = str(result.get("summary", ""))
        if "4.8 mg/L回升至当前5.5 mg/L" not in summary or "持续下降至5.5" in summary:
            issues.append("溶解氧恢复首窗表述仍不准确")
    if case_id == "C19_RECOVERY_1":
        guard = agent_outputs.get("temporal_transition_guard", {}) if isinstance(agent_outputs, dict) else {}
        summary = str(result.get("summary", ""))
        if guard.get("applied") is not True or "50.0%降至当前12.5%" not in summary or "正在缓解" not in summary:
            issues.append("心率恢复首窗未正确表达群体异常比例下降")
    if case_id == "C18_COMBINED_2":
        summary = str(result.get("summary", ""))
        if re.search(r"(?:持续60分钟|已持续60分钟|60分钟.{0,8}持续)", summary):
            issues.append("心率持续时间超过确定性支持上限")

    summary = {
        "case_id": case_id,
        "expected_route": expected_route,
        "entry_route": entry_route,
        "analysis_route": final_route,
        "status": result.get("status"),
        "risk_type": result.get("risk_type"),
        "needs_human_review": result.get("needs_human_review"),
        "llm_call_count": llm_count,
        "run_steps": record.get("run_steps"),
        "runtime_seconds": record.get("runtime_seconds"),
        "validation_catches": catches,
        "issue_count": len(issues),
        "issues": issues,
    }
    return issues, catches, summary


def analyze(
    raw_path: Path,
    manifest_path: Path,
    case_dir: Path,
    result_schema_path: Path,
    dsl_path: Path,
) -> dict[str, Any]:
    records = load_json(raw_path)
    manifest = load_json(manifest_path)
    result_schema = load_json(result_schema_path)
    dsl = yaml.safe_load(dsl_path.read_text(encoding="utf-8"))
    expected_items = expected_case_items(manifest)
    expected_by_id = {str(item["case_id"]): item for item in expected_items}
    records_by_id = {str(item.get("case_id")): item for item in records}
    validator = Draft202012Validator(result_schema)

    global_issues: list[str] = []
    if len(records) != len(expected_items):
        global_issues.append(f"记录数错误：预期{len(expected_items)}，实际{len(records)}")
    if len(records_by_id) != len(records):
        global_issues.append("存在重复案例编号")
    missing_cases = set(expected_by_id) - set(records_by_id)
    extra_cases = set(records_by_id) - set(expected_by_id)
    if missing_cases:
        global_issues.append("缺少案例：" + ", ".join(sorted(missing_cases)))
    if extra_cases:
        global_issues.append("多出案例：" + ", ".join(sorted(extra_cases)))

    record_summaries: list[dict[str, Any]] = []
    validation_catches: list[str] = []
    record_issues: list[str] = []
    for case_id in expected_by_id:
        record = records_by_id.get(case_id)
        if record is None:
            continue
        issues, catches, summary = validate_record(
            record,
            expected_by_id[case_id],
            case_dir,
            validator,
        )
        record_summaries.append(summary)
        validation_catches.extend(f"{case_id}: {item}" for item in catches)
        record_issues.extend(f"{case_id}: {item}" for item in issues)

    graph_nodes = {
        str(item["data"].get("title", item["id"]))
        for item in dsl["workflow"]["graph"]["nodes"]
    }
    executed_nodes = {
        str(node.get("title"))
        for record in records
        for node in record.get("node_trace", [])
        if isinstance(node, dict)
    }
    uncovered_nodes = graph_nodes - executed_nodes
    unexpected_uncovered = uncovered_nodes - E2E_OPTIONAL_NODES
    if unexpected_uncovered:
        global_issues.append("端到端未覆盖关键节点：" + ", ".join(sorted(unexpected_uncovered)))

    runtimes = [float(item.get("runtime_seconds", 0) or 0) for item in records]
    total_llm_calls = sum(
        int(item.get("result", {}).get("processing", {}).get("llm_call_count", 0) or 0)
        for item in records
    )
    all_issues = [*global_issues, *record_issues]
    return {
        "raw_result_path": str(raw_path),
        "record_count": len(records),
        "expected_record_count": len(expected_items),
        "succeeded_count": sum(item.get("execution_status") == "succeeded" for item in records),
        "schema_valid_count": sum(
            not list(validator.iter_errors(item.get("result", {}))) for item in records
        ),
        "entry_route_counts": dict(Counter(item.get("expected_route") for item in records)),
        "final_route_counts": dict(
            Counter(item.get("result", {}).get("analysis_route") for item in records)
        ),
        "status_counts": dict(Counter(item.get("result", {}).get("status") for item in records)),
        "total_llm_calls": total_llm_calls,
        "runtime_seconds": {
            "total": round(sum(runtimes), 3),
            "median": round(statistics.median(runtimes), 3) if runtimes else 0,
            "maximum": round(max(runtimes), 3) if runtimes else 0,
        },
        "node_coverage": {
            "executed": len(executed_nodes & graph_nodes),
            "total": len(graph_nodes),
            "uncovered": sorted(uncovered_nodes),
            "accepted_unit_test_only": sorted(uncovered_nodes & E2E_OPTIONAL_NODES),
        },
        "validation_catch_count": len(validation_catches),
        "validation_catches": validation_catches,
        "passed": not all_issues,
        "issue_count": len(all_issues),
        "issues": all_issues,
        "records": record_summaries,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="审计DI-MAS B6 v1.6连续窗口端到端回放结果。")
    parser.add_argument("raw_result", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("case_dir", type=Path)
    parser.add_argument("result_schema", type=Path)
    parser.add_argument("dsl", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = analyze(
        args.raw_result,
        args.manifest,
        args.case_dir,
        args.result_schema,
        args.dsl,
    )
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
