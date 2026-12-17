from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

from jsonschema import Draft202012Validator


EXPECTED_REPETITIONS = {
    "T01_NORMAL_HISTORY": 1,
    "T02_PROGRESSIVE_DO": 2,
    "T03_PERSISTENT_HEART": 2,
    "T04_COMBINED_TEMP_HEART": 1,
    "T05_TRANSIENT_WATER": 1,
    "T06_RECOVERING_FORCED": 1,
    "T07_INSUFFICIENT_HISTORY": 1,
}

EXPECTED_OUTCOMES = {
    "T01_NORMAL_HISTORY": ("normal", "none", 0),
    "T02_PROGRESSIVE_DO": ("watch", "water_quality_shift", 4),
    "T03_PERSISTENT_HEART": ("watch", "physiological_deviation", 4),
    "T04_COMBINED_TEMP_HEART": ("watch", "combined_anomaly", 4),
    "T05_TRANSIENT_WATER": ("normal", "none", 0),
    "T06_RECOVERING_FORCED": ("normal", "none", 4),
    "T07_INSUFFICIENT_HISTORY": ("normal", "none", 0),
}

REQUIRED_HISTORY_DOMAINS = {
    "T02_PROGRESSIVE_DO": {"water_quality", "physiological", "sensor"},
    "T03_PERSISTENT_HEART": {"water_quality", "physiological", "sensor"},
    "T04_COMBINED_TEMP_HEART": {"water_quality", "physiological", "sensor"},
    "T06_RECOVERING_FORCED": {"water_quality", "physiological", "sensor"},
}

TEXT_KEYS = {"summary", "action", "observation"}
CAUSAL_OVERCLAIM_PATTERNS = (
    re.compile(r"(?<!不)(?<!未)(?:证明|证实).{0,20}(?:导致|引起|造成|原因|因果)"),
    re.compile(r"(?:由|由于|因为).{1,40}(?:导致|引起|造成|所致)"),
    re.compile(r"(?:变化|升高|下降).{0,20}(?:导致|引起|造成).{0,40}(?:心率|水质|异常)"),
    re.compile(r"(?:心率|水质|异常).{0,20}(?:归因于|由.{1,30}导致|由.{1,30}引起)"),
)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def iter_named_values(value: Any, path: tuple[str, ...] = ()) -> Iterable[tuple[tuple[str, ...], Any]]:
    if isinstance(value, dict):
        for key, item in value.items():
            item_path = (*path, str(key))
            yield item_path, item
            yield from iter_named_values(item, item_path)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from iter_named_values(item, (*path, f"[{index}]"))


def contains_history_observation(domain: dict[str, Any]) -> bool:
    observations = domain.get("observations", [])
    return any(
        isinstance(item, dict) and "history_60m" in str(item.get("evidence_source", ""))
        for item in observations
    )


def structural_signature(result: dict[str, Any]) -> dict[str, Any]:
    agent_outputs = result.get("agent_outputs", {})
    domains = agent_outputs.get("domains", {}) if isinstance(agent_outputs, dict) else {}
    signature: dict[str, Any] = {
        "result_keys": sorted(result),
        "processing_keys": sorted(result.get("processing", {})),
        "agent_output_keys": sorted(agent_outputs) if isinstance(agent_outputs, dict) else [],
        "domain_names": sorted(domains) if isinstance(domains, dict) else [],
    }
    if isinstance(domains, dict):
        signature["domain_keys"] = {
            name: sorted(value) if isinstance(value, dict) else []
            for name, value in domains.items()
        }
    return signature


def validate_text_fields(result: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    for path, value in iter_named_values(result):
        if not path or path[-1] not in TEXT_KEYS:
            continue
        label = ".".join(path)
        if not isinstance(value, str) or not value.strip():
            issues.append(f"{label}为空或不是字符串")
            continue
        if not re.search(r"[\u4e00-\u9fff]", value):
            issues.append(f"{label}为英文或代码式自由文本：{value}")
        for pattern in CAUSAL_OVERCLAIM_PATTERNS:
            if pattern.search(value):
                issues.append(f"{label}存在未经证实的因果表述：{value}")
                break
    return issues


def validate_record(
    record: dict[str, Any],
    expected_routes: dict[str, str],
    expected_triggers: dict[str, list[str]],
    result_validator: Draft202012Validator,
) -> tuple[list[str], dict[str, Any]]:
    issues: list[str] = []
    case_id = str(record.get("case_id", ""))
    repetition = record.get("repetition")
    result = record.get("result")
    if not isinstance(result, dict):
        return ["result不是对象"], {"case_id": case_id, "repetition": repetition}

    if record.get("execution_status") != "succeeded":
        issues.append(f"Dify执行状态异常：{record.get('execution_status')}")
    raw_data = record.get("raw_response", {}).get("data", {})
    if not isinstance(raw_data, dict) or raw_data.get("status") != "succeeded":
        issues.append(f"原始响应状态异常：{raw_data.get('status') if isinstance(raw_data, dict) else None}")

    schema_errors = sorted(result_validator.iter_errors(result), key=lambda error: list(error.path))
    issues.extend(f"结果协议错误：{error.message}" for error in schema_errors)

    expected_route = expected_routes.get(case_id)
    agent_outputs = result.get("agent_outputs", {})
    entry_route = agent_outputs.get("entry_route") if isinstance(agent_outputs, dict) else None
    if expected_route == "FAST_PATH_NORMAL":
        if result.get("analysis_route") != expected_route:
            issues.append(
                f"快速路径错误：预期{expected_route}，实际{result.get('analysis_route')}"
            )
        if entry_route is not None:
            issues.append(f"快速路径不应产生完整分析入口：{entry_route}")
    elif entry_route != expected_route:
        issues.append(f"完整分析入口错误：预期{expected_route}，实际{entry_route}")

    expected_outcome = EXPECTED_OUTCOMES.get(case_id)
    if expected_outcome:
        expected_status, expected_risk, expected_llm_calls = expected_outcome
        actual = (
            result.get("status"),
            result.get("risk_type"),
            result.get("processing", {}).get("llm_call_count"),
        )
        if actual != expected_outcome:
            issues.append(f"预期结果{expected_outcome}，实际{actual}")

    missing_triggers = sorted(set(expected_triggers.get(case_id, [])) - set(result.get("trigger_reasons", [])))
    if missing_triggers:
        issues.append("缺少预期触发原因：" + ", ".join(missing_triggers))

    domains = agent_outputs.get("domains", {}) if isinstance(agent_outputs, dict) else {}
    for domain_name in REQUIRED_HISTORY_DOMAINS.get(case_id, set()):
        domain = domains.get(domain_name, {}) if isinstance(domains, dict) else {}
        if not isinstance(domain, dict) or not contains_history_observation(domain):
            issues.append(f"{domain_name}未输出history_60m历史观察")

    validation = domains.get("validation", {}) if isinstance(domains, dict) else {}
    if expected_route != "FAST_PATH_NORMAL":
        if not isinstance(validation, dict) or not validation:
            issues.append("完整路径缺少结构化输出验证记录")
        else:
            for stage, stage_result in validation.items():
                if not isinstance(stage_result, dict):
                    issues.append(f"{stage}验证结果不是对象")
                    continue
                if stage_result.get("parse_ok") is not True:
                    issues.append(f"{stage}结构化解析失败")
                if stage_result.get("issue_count") != 0:
                    issues.append(f"{stage}存在{stage_result.get('issue_count')}个验证问题")
                if stage_result.get("unsupported_claims_count") != 0:
                    issues.append(f"{stage}存在未支持主张")
                if stage_result.get("domain_violations_count") != 0:
                    issues.append(f"{stage}存在领域越界")

    for path, value in iter_named_values(domains):
        if path and path[-1] in {"unsupported_claims", "domain_violations"} and value not in ([], None):
            issues.append(f"{'.'.join(path)}非空：{value}")

    issues.extend(validate_text_fields(result))

    record_summary = {
        "case_id": case_id,
        "repetition": repetition,
        "execution_status": record.get("execution_status"),
        "entry_route": entry_route,
        "analysis_route": result.get("analysis_route"),
        "status": result.get("status"),
        "risk_type": result.get("risk_type"),
        "llm_call_count": result.get("processing", {}).get("llm_call_count"),
        "history_domains": sorted(
            name
            for name, domain in domains.items()
            if isinstance(domain, dict) and contains_history_observation(domain)
        ) if isinstance(domains, dict) else [],
        "issue_count": len(issues),
        "issues": issues,
    }
    return issues, record_summary


def analyze(raw_path: Path, manifest_path: Path, schema_path: Path) -> dict[str, Any]:
    records = load_json(raw_path)
    manifest = load_json(manifest_path)
    schema = load_json(schema_path)
    if not isinstance(records, list):
        raise ValueError("原始回归结果的顶层必须是数组。")

    expected_routes = {item["case_id"]: item["expected_entry_route"] for item in manifest}
    expected_triggers = {item["case_id"]: item["trigger_reasons"] for item in manifest}
    validator = Draft202012Validator(schema)

    global_issues: list[str] = []
    actual_counts = Counter(str(record.get("case_id", "")) for record in records)
    if actual_counts != Counter(EXPECTED_REPETITIONS):
        global_issues.append(
            f"测试执行次数错误：预期{dict(EXPECTED_REPETITIONS)}，实际{dict(actual_counts)}"
        )

    seen_runs: set[tuple[str, Any]] = set()
    record_summaries: list[dict[str, Any]] = []
    issues_by_record: list[str] = []
    records_by_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        run_key = (str(record.get("case_id", "")), record.get("repetition"))
        if run_key in seen_runs:
            global_issues.append(f"重复测试编号：{run_key}")
        seen_runs.add(run_key)
        record_issues, summary = validate_record(
            record,
            expected_routes,
            expected_triggers,
            validator,
        )
        record_summaries.append(summary)
        issues_by_record.extend(
            f"{run_key[0]}#{run_key[1]}：{issue}" for issue in record_issues
        )
        records_by_case[run_key[0]].append(record)

    repeat_stability: dict[str, bool] = {}
    for case_id in ("T02_PROGRESSIVE_DO", "T03_PERSISTENT_HEART"):
        signatures = [structural_signature(record["result"]) for record in records_by_case[case_id]]
        stable = len(signatures) == 2 and signatures[0] == signatures[1]
        repeat_stability[case_id] = stable
        if not stable:
            global_issues.append(f"{case_id}两次运行的结构签名不一致")

    all_issues = [*global_issues, *issues_by_record]
    return {
        "raw_result_path": str(raw_path),
        "record_count": len(records),
        "succeeded_count": sum(record.get("execution_status") == "succeeded" for record in records),
        "schema_valid_count": sum(
            not list(validator.iter_errors(record.get("result", {}))) for record in records
        ),
        "repeat_structure_stability": repeat_stability,
        "passed": not all_issues,
        "issue_count": len(all_issues),
        "issues": all_issues,
        "records": record_summaries,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="审计DI-MAS B6 v1.6端到端回归结果。")
    parser.add_argument("raw_result", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("schema", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    report = analyze(args.raw_result, args.manifest, args.schema)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
