from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import app
from extensions.ext_database import db
from models import Account, App
from models.account import TenantAccountJoin, TenantAccountRole
from services.workflow_service import WorkflowService


EDITING_ROLES = {
    TenantAccountRole.OWNER,
    TenantAccountRole.ADMIN,
    TenantAccountRole.EDITOR,
}


def sync_graph(app_id: str, dsl_path: Path) -> dict[str, object]:
    dsl = yaml.safe_load(dsl_path.read_text(encoding="utf-8"))
    graph = dsl["workflow"]["graph"]
    app_config = dsl.get("app", {})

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
            raise RuntimeError("应用所在工作区没有可同步草稿的账户。")
        account = session.get(Account, editor_join.account_id)
        if account is None:
            raise RuntimeError("找不到工作区编辑账户。")
        account.set_tenant_id_with_session(app_model.tenant_id, session=session)

        service = WorkflowService()
        current = service.get_draft_workflow(app_model=app_model, session=session)
        if current is None:
            raise RuntimeError("应用没有现有草稿。")

        environment_variables = list(current.environment_variables)
        conversation_variables = list(current.conversation_variables)
        secret_state = {
            item.name: bool(str(item.value or ""))
            for item in environment_variables
            if str(getattr(getattr(item, "value_type", ""), "value", getattr(item, "value_type", "")))
            == "secret"
        }
        synced = service.sync_draft_workflow(
            app_model=app_model,
            graph=graph,
            features=json.loads(current.features or "{}"),
            unique_hash=current.unique_hash,
            account=account,
            environment_variables=environment_variables,
            conversation_variables=conversation_variables,
            session=session,
        )
        app_model.name = str(app_config.get("name", app_model.name))
        app_model.description = str(
            app_config.get("description", app_model.description or "")
        )
        session.add(app_model)
        session.commit()
        return {
            "app_id": app_id,
            "app_name": app_model.name,
            "workflow_id": synced.id,
            "node_count": len(graph.get("nodes", [])),
            "edge_count": len(graph.get("edges", [])),
            "environment_variable_count": len(environment_variables),
            "secret_variables_configured": secret_state,
            "synced": True,
        }


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("用法：python dify_sync_draft_graph.py <应用编号> <容器内DSL路径>")
    result = sync_graph(sys.argv[1], Path(sys.argv[2]))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
