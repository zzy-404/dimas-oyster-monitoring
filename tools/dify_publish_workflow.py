from __future__ import annotations

import json
import sys

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app import app
from extensions.ext_database import db
from libs.datetime_utils import naive_utc_now
from models import Account, App
from models.account import TenantAccountJoin, TenantAccountRole
from services.workflow_service import WorkflowService


EDITING_ROLES = {
    TenantAccountRole.OWNER,
    TenantAccountRole.ADMIN,
    TenantAccountRole.EDITOR,
}


def publish_workflow(app_id: str, marked_name: str, marked_comment: str) -> dict[str, object]:
    with app.app_context(), sessionmaker(db.engine).begin() as session:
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
            raise RuntimeError("应用所在工作区没有可发布工作流的账户。")
        account = session.get(Account, editor_join.account_id)
        if account is None:
            raise RuntimeError("找不到工作区编辑账户。")
        account.set_tenant_id_with_session(app_model.tenant_id, session=session)

        service = WorkflowService()
        draft = service.get_draft_workflow(app_model=app_model, session=session)
        if draft is None:
            raise RuntimeError("应用没有草稿工作流。")
        published = service.get_published_workflow(app_model, session=session)
        if published is not None and published.graph == draft.graph:
            return {
                "app_id": app_id,
                "published": False,
                "reason": "published_graph_already_matches_draft",
                "workflow_id": published.id,
                "version": published.version,
            }

        workflow = service.publish_workflow(
            session=session,
            app_model=app_model,
            account=account,
            marked_name=marked_name,
            marked_comment=marked_comment,
        )
        app_model.workflow_id = workflow.id
        app_model.updated_by = account.id
        app_model.updated_at = naive_utc_now()
        session.add(app_model)
        return {
            "app_id": app_id,
            "published": True,
            "workflow_id": workflow.id,
            "version": workflow.version,
            "marked_name": marked_name,
        }


def main() -> None:
    if len(sys.argv) not in {2, 3, 4}:
        raise SystemExit(
            "用法：python dify_publish_workflow.py <应用编号> [版本名称] [发布说明]"
        )
    marked_name = sys.argv[2] if len(sys.argv) >= 3 else ""
    marked_comment = sys.argv[3] if len(sys.argv) >= 4 else ""
    result = publish_workflow(sys.argv[1], marked_name, marked_comment)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
