from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import app
from dify_run_draft_workflow import run_draft
from extensions.ext_database import db
from models.workflow import WorkflowNodeExecutionModel


TRACE_OUTPUT_KEYS = {
    "window_id",
    "analysis_route",
    "status",
    "should_second_pass",
    "second_pass_reasons_json",
    "should_write_pending_memory",
    "needs_human_review",
    "candidate_id",
    "write_status",
    "memory_write_status",
}


def _enum_value(value: Any) -> str:
    return str(getattr(value, "value", value))


def _parse_json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _compact_outputs(value: Any) -> dict[str, Any]:
    parsed = _parse_json_object(value)
    return {key: parsed[key] for key in TRACE_OUTPUT_KEYS if key in parsed}


def load_node_trace(workflow_run_id: str | None) -> list[dict[str, Any]]:
    if not workflow_run_id:
        return []
    with app.app_context(), Session(db.engine, expire_on_commit=False) as session:
        rows = list(
            session.scalars(
                select(WorkflowNodeExecutionModel)
                .where(WorkflowNodeExecutionModel.workflow_run_id == workflow_run_id)
                .order_by(WorkflowNodeExecutionModel.index.asc())
            ).all()
        )
        return [
            {
                "index": row.index,
                "node_id": row.node_id,
                "title": row.title,
                "node_type": row.node_type,
                "status": _enum_value(row.status),
                "elapsed_time": row.elapsed_time,
                "error": row.error,
                "selected_outputs": _compact_outputs(row.outputs),
            }
            for row in rows
        ]


def _parse_result(response: dict[str, Any]) -> dict[str, Any]:
    data = response.get("data", {})
    outputs = data.get("outputs", {}) if isinstance(data, dict) else {}
    raw_result = outputs.get("result_json", "{}") if isinstance(outputs, dict) else "{}"
    return _parse_json_object(raw_result)


def _write_records(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _test_items(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for case in manifest.get("cases", []):
        items.append(
            {
                **case,
                "case_kind": "continuous_window",
            }
        )
    for case in manifest.get("input_errors", []):
        items.append(
            {
                **case,
                "case_kind": "input_error",
                "expected_route": "INPUT_ERROR",
                "expected_trigger_reasons": [],
            }
        )
    return items


def run_continuous_suite(
    app_id: str,
    case_dir: Path,
    output_path: Path,
    selected_case_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    manifest = json.loads((case_dir / "manifest.json").read_text(encoding="utf-8"))
    records: list[dict[str, Any]] = []
    test_items = _test_items(manifest)
    if selected_case_ids is not None:
        test_items = [item for item in test_items if item["case_id"] in selected_case_ids]
        missing = selected_case_ids - {str(item["case_id"]) for item in test_items}
        if missing:
            raise RuntimeError("找不到指定测试案例：" + ", ".join(sorted(missing)))
    for item in test_items:
        case_id = str(item["case_id"])
        case_path = case_dir / str(item["filename"])
        started_at = datetime.now(timezone.utc)
        started = time.perf_counter()
        try:
            response = run_draft(app_id, case_path)
            runtime_seconds = round(time.perf_counter() - started, 3)
            data = response.get("data", {})
            result = _parse_result(response)
            workflow_run_id = response.get("workflow_run_id")
            node_trace = load_node_trace(
                str(workflow_run_id) if workflow_run_id else None
            )
            record = {
                "case_id": case_id,
                "case_kind": item["case_kind"],
                "filename": item["filename"],
                "expected_route": item["expected_route"],
                "expected_trigger_reasons": item.get("expected_trigger_reasons", []),
                "history_ready": item.get("history_ready"),
                "started_at": started_at.isoformat(),
                "execution_status": data.get("status") if isinstance(data, dict) else None,
                "runtime_seconds": runtime_seconds,
                "dify_elapsed_time": data.get("elapsed_time") if isinstance(data, dict) else None,
                "total_tokens": data.get("total_tokens") if isinstance(data, dict) else None,
                "run_steps": data.get("total_steps") if isinstance(data, dict) else None,
                "workflow_run_id": workflow_run_id,
                "task_id": response.get("task_id"),
                "result": result,
                "node_trace": node_trace,
                "raw_response": response,
            }
        except Exception as exc:
            record = {
                "case_id": case_id,
                "case_kind": item["case_kind"],
                "filename": item["filename"],
                "expected_route": item["expected_route"],
                "expected_trigger_reasons": item.get("expected_trigger_reasons", []),
                "history_ready": item.get("history_ready"),
                "started_at": started_at.isoformat(),
                "execution_status": "runner_error",
                "runtime_seconds": round(time.perf_counter() - started, 3),
                "runner_error": f"{type(exc).__name__}: {exc}",
                "result": {},
                "node_trace": [],
            }
        records.append(record)
        _write_records(output_path, records)
        result = record.get("result", {})
        agent_outputs = result.get("agent_outputs", {}) if isinstance(result, dict) else {}
        entry_route = agent_outputs.get("entry_route") if isinstance(agent_outputs, dict) else None
        print(
            json.dumps(
                {
                    "progress": f"{len(records)}/{len(test_items)}",
                    "case_id": case_id,
                    "execution_status": record.get("execution_status"),
                    "expected_route": item["expected_route"],
                    "entry_route": entry_route,
                    "analysis_route": result.get("analysis_route") if isinstance(result, dict) else None,
                    "status": result.get("status") if isinstance(result, dict) else None,
                    "needs_human_review": result.get("needs_human_review") if isinstance(result, dict) else None,
                    "llm_call_count": (
                        result.get("processing", {}).get("llm_call_count")
                        if isinstance(result, dict)
                        else None
                    ),
                    "run_steps": record.get("run_steps"),
                    "runtime_seconds": record.get("runtime_seconds"),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    return records


def main() -> None:
    if len(sys.argv) not in {4, 5}:
        raise SystemExit(
            "用法：python run_b6_v1_6_continuous.py <应用编号> <测试目录> <结果路径> "
            "[逗号分隔的案例编号]"
        )
    selected_case_ids = set(sys.argv[4].split(",")) if len(sys.argv) == 5 else None
    run_continuous_suite(
        sys.argv[1],
        Path(sys.argv[2]),
        Path(sys.argv[3]),
        selected_case_ids,
    )


if __name__ == "__main__":
    main()
