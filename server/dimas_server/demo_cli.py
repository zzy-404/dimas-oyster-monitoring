"""生成不含心率数值的最终控制台软件演示数据库。"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import math
from pathlib import Path

from .aggregation import utc_text
from .contracts import parse_water_record
from .database import DimasDatabase
from .result_contract import ResultContractValidator
from .service_repository import AnalysisRun, ServiceRepository
from .sync_state import SourceStatus


@dataclass(frozen=True, slots=True)
class DemoDatabaseSummary:
    database_path: Path
    run_id: str
    water_records: int
    heart_seeded: bool
    replay_analysis_seeded: bool


def _remove_database_files(database_path: Path) -> None:
    for candidate in (
        database_path,
        database_path.with_name(f"{database_path.name}-wal"),
        database_path.with_name(f"{database_path.name}-shm"),
    ):
        candidate.unlink(missing_ok=True)


def _water_payload(
    *,
    run_id: str,
    observed_at: datetime,
    sequence_number: int,
) -> dict:
    phase = sequence_number / 18.0
    temperature = 24.7 + 0.34 * math.sin(phase)
    salinity = 29.2 + 0.22 * math.sin(phase * 0.72 + 0.8)
    ph = 8.05 + 0.025 * math.sin(phase * 0.55 + 1.4)
    dissolved_oxygen = 6.75 + 0.18 * math.sin(phase * 0.9 + 2.0)
    observed_text = utc_text(observed_at)
    compact_time = observed_at.strftime("%Y%m%dT%H%M%SZ")
    return {
        "schema_version": "dimas.water.raw.v1",
        "record_id": f"demo-water:{compact_time}:{sequence_number}",
        "run_id": run_id,
        "tank_id": "tank01",
        "device_id": "demo-water-probe",
        "observed_at": observed_text,
        "received_at": utc_text(observed_at + timedelta(seconds=1)),
        "sequence_number": sequence_number,
        "measurements": {
            "temperature_c": round(temperature, 3),
            "salinity_ppt": round(salinity, 3),
            "ph": round(ph, 3),
            "dissolved_oxygen_mg_l": round(dissolved_oxygen, 3),
            "dissolved_oxygen_saturation_pct": round(dissolved_oxygen / 7.4 * 100, 2),
            "do_probe_temperature_c": round(temperature - 0.03, 3),
            "conductivity_ms_cm": round(salinity * 1.56, 3),
            "tds_mg_l": round(salinity * 1000, 1),
        },
        "quality": {
            "time_basis": "device",
            "clock_skew_seconds": 1.0,
            "flags": [],
        },
        "raw_payload": {
            "source": "software_demo",
            "synthetic": True,
        },
    }


def _replay_result(window_id: str) -> dict:
    result = {
        "schema_version": "dimas.result.v1",
        "window_id": window_id,
        "analysis_route": "FIRST_PASS_FINAL",
        "status": "warning",
        "risk_type": "water_quality_shift",
        "evidence_strength": "high",
        "summary": "演示回放识别到溶解氧连续下降模式，本结果仅用于软件功能验收。",
        "action": "核对回放窗口与设备状态；演示结果不得作为真实养殖结论。",
        "needs_human_review": True,
        "event_context_used": False,
        "eligible_for_detection_metric": False,
        "trigger_reasons": ["replay_demo:progressive_do_decline"],
        "evidence": [
            {
                "source": "deterministic",
                "variable": "dissolved_oxygen_mg_l",
                "observation": "软件回放案例中的连续窗口呈下降趋势。",
                "supports": "water_quality_shift",
                "reliability": "high",
            }
        ],
        "agent_outputs": {"demo_notice": "software_only"},
        "memory_candidate": {
            "candidate_id": f"case:{window_id}",
            "case_type": "water_quality_shift",
            "pattern": "软件演示回放中的溶解氧连续下降模式。",
            "evidence_window_ids": [window_id],
            "review_status": "pending",
        },
        "processing": {
            "data_source": "replay",
            "force_full_analysis": False,
            "llm_invoked": True,
            "llm_call_count": 4,
        },
    }
    return ResultContractValidator().validate(result, window_id)


def create_demo_database(
    database_path: str | Path,
    *,
    run_id: str = "software_demo_001",
    now_utc: datetime | None = None,
    replace: bool = False,
) -> DemoDatabaseSummary:
    path = Path(database_path)
    if not run_id.strip():
        raise ValueError("run_id不能为空")
    if path.exists() and not replace:
        raise FileExistsError(f"演示数据库已存在：{path}")
    if path.exists() and path.is_dir():
        raise IsADirectoryError(path)
    if replace:
        _remove_database_files(path)

    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if now_utc is not None and now_utc.utcoffset() is None:
        raise ValueError("now_utc必须包含时区")
    end = now.replace(second=0, microsecond=0)
    start = end - timedelta(hours=6)
    last_observed = end - timedelta(minutes=2)
    analysis_finished = end - timedelta(minutes=12)
    window_id = "demo-replay-window-001"

    with DimasDatabase(path) as database:
        for sequence_number in range(180):
            observed = start + timedelta(minutes=sequence_number * 2)
            database.ingest_water(
                parse_water_record(
                    _water_payload(
                        run_id=run_id,
                        observed_at=observed,
                        sequence_number=sequence_number,
                    )
                )
            )

        database.upsert_source_status(
            SourceStatus(
                source_id="mordeniot-1001",
                host_id=1001,
                device_name="软件演示水质主机",
                platform_status="ONLINE",
                sync_status="ok",
                last_error_category=None,
                last_attempt_at=utc_text(end),
                last_success_at=utc_text(end),
                last_observed_at=utc_text(last_observed),
                consecutive_failures=0,
                updated_at=utc_text(end),
            )
        )

        repository = ServiceRepository(database)
        result = _replay_result(window_id)
        analysis = AnalysisRun(
            analysis_id="analysis:software-demo-replay",
            window_id=window_id,
            run_id=run_id,
            tank_id="tank01",
            data_source="replay",
            workflow_version="oyster-monitoring-workflow-v1.6.1",
            status="succeeded",
            started_at=utc_text(analysis_finished - timedelta(seconds=3)),
            finished_at=utc_text(analysis_finished),
            latency_ms=3000,
            request_sha256=hashlib.sha256(b"dimas-software-demo").hexdigest(),
            result=result,
            error_category=None,
        )
        repository.create_analysis(analysis)
        repository.create_alert(
            analysis_id=analysis.analysis_id,
            window_id=window_id,
            run_id=run_id,
            tank_id="tank01",
            risk_type="water_quality_shift",
            title="演示回放：水质变化",
            summary=result["summary"],
            created_at=utc_text(analysis_finished),
        )
        repository.create_review_task(
            analysis_id=analysis.analysis_id,
            window_id=window_id,
            run_id=run_id,
            tank_id="tank01",
            task_type="human_review",
            title="演示结果待人工复核",
            reason=result["summary"],
            created_at=utc_text(analysis_finished),
        )
        repository.create_review_task(
            analysis_id=analysis.analysis_id,
            window_id=window_id,
            run_id=run_id,
            tank_id="tank01",
            task_type="memory_candidate",
            title="演示候选病例待审核",
            reason=result["memory_candidate"]["pattern"],
            created_at=utc_text(analysis_finished),
        )

    return DemoDatabaseSummary(
        database_path=path,
        run_id=run_id,
        water_records=180,
        heart_seeded=False,
        replay_analysis_seeded=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 DI-MAS 软件演示数据库")
    parser.add_argument("--database", default="data/dashboard-demo.sqlite3")
    parser.add_argument("--run-id", default="software_demo_001")
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    summary = create_demo_database(
        args.database,
        run_id=args.run_id,
        replace=args.replace,
    )
    print(f"已生成软件演示数据库：{summary.database_path}")
    print(f"水质记录：{summary.water_records}；心率记录：0；回放分析：1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
