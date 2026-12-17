"""冻结演示清单的白名单读取和载荷哈希校验。"""

from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping


class ReplayCatalogError(ValueError):
    """演示清单或案例不满足冻结约束。"""


@dataclass(frozen=True, slots=True)
class ReplayCase:
    case_id: str
    title: str
    relative_path: str
    payload_schema: str
    window_id: str
    expected_entry_route: str
    verified_status: str
    verified_risk_type: str
    needs_human_review: bool
    display_focus: str
    source_sha256: str


class ReplayCatalog:
    def __init__(self, manifest_path: str | Path) -> None:
        self.manifest_path = Path(manifest_path).resolve()
        self.root = self.manifest_path.parent.resolve()
        try:
            manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ReplayCatalogError("演示清单无法读取") from exc
        if not isinstance(manifest, Mapping):
            raise ReplayCatalogError("演示清单顶层必须是对象")
        raw_cases = manifest.get("curated_cases")
        if not isinstance(raw_cases, list):
            raise ReplayCatalogError("演示清单缺少精选案例")

        self._cases: dict[str, ReplayCase] = {}
        self._payloads: dict[str, dict[str, Any]] = {}
        for raw_case in raw_cases:
            if not isinstance(raw_case, Mapping):
                raise ReplayCatalogError("演示案例定义必须是对象")
            if raw_case.get("payload_schema") != "dimas.window.v2":
                continue
            case_id = str(raw_case.get("source_case_id", "")).strip()
            relative_path = str(raw_case.get("relative_path", "")).strip()
            expected_hash = str(raw_case.get("source_sha256", "")).lower()
            if not case_id or not relative_path or len(expected_hash) != 64:
                raise ReplayCatalogError("演示案例编号、路径或哈希无效")
            if case_id in self._cases:
                raise ReplayCatalogError("演示案例编号重复")

            payload_path = (self.root / relative_path).resolve()
            if not payload_path.is_relative_to(self.root):
                raise ReplayCatalogError("演示案例路径超出目录")
            try:
                payload_bytes = payload_path.read_bytes()
            except OSError as exc:
                raise ReplayCatalogError("演示案例文件无法读取") from exc
            actual_hash = hashlib.sha256(payload_bytes).hexdigest()
            if actual_hash != expected_hash:
                raise ReplayCatalogError("演示案例哈希不一致")
            try:
                payload = json.loads(payload_bytes.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ReplayCatalogError("演示案例不是有效JSON") from exc
            if not isinstance(payload, dict) or payload.get("schema_version") != "dimas.window.v2":
                raise ReplayCatalogError("演示案例不是dimas.window.v2")
            window_id = payload.get("window_id")
            if not isinstance(window_id, str) or not window_id:
                raise ReplayCatalogError("演示案例缺少window_id")
            payload = copy.deepcopy(payload)
            payload["data_source"] = "replay"
            case = ReplayCase(
                case_id=case_id,
                title=payload_path.stem,
                relative_path=relative_path,
                payload_schema="dimas.window.v2",
                window_id=window_id,
                expected_entry_route=str(raw_case.get("expected_entry_route", "")),
                verified_status=str(raw_case.get("verified_status", "")),
                verified_risk_type=str(raw_case.get("verified_risk_type", "")),
                needs_human_review=bool(raw_case.get("needs_human_review", False)),
                display_focus=str(raw_case.get("display_focus", "")),
                source_sha256=expected_hash,
            )
            self._cases[case_id] = case
            self._payloads[case_id] = payload

    def list_cases(self) -> tuple[ReplayCase, ...]:
        return tuple(self._cases.values())

    def load_case(self, case_id: str) -> tuple[ReplayCase, dict[str, Any]]:
        case = self._cases.get(case_id)
        if case is None:
            raise KeyError("演示案例不存在或不可运行")
        return case, copy.deepcopy(self._payloads[case_id])
