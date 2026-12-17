from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from dify_run_draft_workflow import run_draft


TEST_PLAN = [
    ("T01_NORMAL_HISTORY", 1),
    ("T02_PROGRESSIVE_DO", 2),
    ("T03_PERSISTENT_HEART", 2),
    ("T04_COMBINED_TEMP_HEART", 1),
    ("T05_TRANSIENT_WATER", 1),
    ("T06_RECOVERING_FORCED", 1),
    ("T07_INSUFFICIENT_HISTORY", 1),
]


def run_regression(app_id: str, case_dir: Path, output_path: Path) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    output_path.parent.mkdir(parents=True, exist_ok=True)
    for case_id, repetitions in TEST_PLAN:
        case_path = case_dir / f"{case_id}.json"
        for repetition in range(1, repetitions + 1):
            started = time.perf_counter()
            response = run_draft(app_id, case_path)
            elapsed = time.perf_counter() - started
            data = response.get("data", {})
            outputs = data.get("outputs", {}) if isinstance(data, dict) else {}
            raw_result = outputs.get("result_json", "{}") if isinstance(outputs, dict) else "{}"
            try:
                result = json.loads(raw_result)
            except (TypeError, json.JSONDecodeError):
                result = {}
            records.append(
                {
                    "case_id": case_id,
                    "repetition": repetition,
                    "execution_status": data.get("status") if isinstance(data, dict) else None,
                    "runtime_seconds": round(elapsed, 3),
                    "dify_elapsed_time": data.get("elapsed_time") if isinstance(data, dict) else None,
                    "total_tokens": data.get("total_tokens") if isinstance(data, dict) else None,
                    "run_steps": data.get("total_steps") if isinstance(data, dict) else None,
                    "workflow_run_id": response.get("workflow_run_id"),
                    "task_id": response.get("task_id"),
                    "result": result,
                    "raw_response": response,
                }
            )
            output_path.write_text(
                json.dumps(records, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            summary = {
                "case_id": case_id,
                "repetition": repetition,
                "execution_status": records[-1]["execution_status"],
                "analysis_route": result.get("analysis_route"),
                "status": result.get("status"),
                "risk_type": result.get("risk_type"),
                "needs_human_review": result.get("needs_human_review"),
                "llm_call_count": result.get("processing", {}).get("llm_call_count"),
                "runtime_seconds": records[-1]["runtime_seconds"],
            }
            print(json.dumps(summary, ensure_ascii=False), flush=True)
    return records


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit(
            "用法：python run_b6_v1_6_regression.py <应用编号> <测试目录> <结果路径>"
        )
    run_regression(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))


if __name__ == "__main__":
    main()
