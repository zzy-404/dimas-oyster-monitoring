from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import app
from core.app.entities.app_invoke_entities import InvokeFrom
from extensions.ext_database import db
from graphon.model_runtime.utils.encoders import jsonable_encoder
from models import Account, App
from models.account import TenantAccountJoin, TenantAccountRole
from services.app_generate_service import AppGenerateService


EDITING_ROLES = {
    TenantAccountRole.OWNER,
    TenantAccountRole.ADMIN,
    TenantAccountRole.EDITOR,
}


def run_draft(app_id: str, payload_path: Path) -> dict[str, object]:
    payload = json.loads(payload_path.read_text(encoding="utf-8"))

    with app.app_context(), Session(db.engine, expire_on_commit=False) as session:
        app_model = session.get(App, app_id)
        if app_model is None:
            raise RuntimeError(f"找不到应用：{app_id}")

        joins = list(
            session.scalars(
                select(TenantAccountJoin).where(
                    TenantAccountJoin.tenant_id == app_model.tenant_id
                )
            ).all()
        )
        editor_join = next(
            (join for join in joins if TenantAccountRole(join.role) in EDITING_ROLES),
            None,
        )
        if editor_join is None:
            raise RuntimeError("应用所在工作区没有可运行草稿的账户。")

        account = session.get(Account, editor_join.account_id)
        if account is None:
            raise RuntimeError("找不到工作区编辑账户。")
        account.set_tenant_id_with_session(app_model.tenant_id, session=session)

        response = AppGenerateService.generate(
            session=session,
            app_model=app_model,
            user=account,
            args={
                "inputs": {
                    "window_payload": json.dumps(
                        payload,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                },
                "files": [],
            },
            invoke_from=InvokeFrom.DEBUGGER,
            streaming=False,
        )
        encoded = jsonable_encoder(response)
        if not isinstance(encoded, dict):
            raise RuntimeError(f"草稿执行返回了未知类型：{type(encoded).__name__}")
        return encoded


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(
            "用法：python dify_run_draft_workflow.py <应用编号> <容器内测试JSON路径>"
        )
    result = run_draft(sys.argv[1], Path(sys.argv[2]))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
