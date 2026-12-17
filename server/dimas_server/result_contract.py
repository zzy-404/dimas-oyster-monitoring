"""Dify B6 输出的 `dimas.result.v1` 严格校验。"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Mapping

from jsonschema import Draft202012Validator


class ResultValidationError(ValueError):
    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


class ResultContractValidator:
    def __init__(self, schema_path: str | Path | None = None) -> None:
        path = (
            Path(schema_path)
            if schema_path is not None
            else Path(__file__).resolve().parents[2]
            / "schemas"
            / "dimas_result_v1.schema.json"
        )
        try:
            schema = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ResultValidationError("result_schema_unavailable") from exc
        Draft202012Validator.check_schema(schema)
        self._validator = Draft202012Validator(schema)

    def validate(
        self, value: str | Mapping[str, Any], expected_window_id: str
    ) -> dict[str, Any]:
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                raise ResultValidationError("invalid_result_json") from None
        elif isinstance(value, Mapping):
            parsed = dict(value)
        else:
            raise ResultValidationError("invalid_result_json")
        if not isinstance(parsed, dict):
            raise ResultValidationError("invalid_result_json")
        if next(self._validator.iter_errors(parsed), None) is not None:
            raise ResultValidationError("invalid_result_schema")
        if parsed["window_id"] != expected_window_id:
            raise ResultValidationError("window_id_mismatch")
        return copy.deepcopy(parsed)
