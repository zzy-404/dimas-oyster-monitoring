from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import app
from extensions.ext_database import db
from models import Account, App
from models.account import TenantAccountJoin, TenantAccountRole
from services.app_dsl_service import AppDslService
from services.entities.dsl_entities import ImportStatus
from services.workflow_service import WorkflowService


EDITING_ROLES = {
    TenantAccountRole.OWNER,
    TenantAccountRole.ADMIN,
    TenantAccountRole.EDITOR,
}


def import_dsl(reference_app_id: str, dsl_path: Path) -> dict[str, object]:
    content = dsl_path.read_text(encoding="utf-8")

    with app.app_context(), Session(db.engine, expire_on_commit=False) as session:
        reference_app = session.get(App, reference_app_id)
        if reference_app is None:
            raise RuntimeError(f"找不到参考应用：{reference_app_id}")

        joins = list(
            session.scalars(
                select(TenantAccountJoin).where(
                    TenantAccountJoin.tenant_id == reference_app.tenant_id
                )
            ).all()
        )
        editor_join = next(
            (join for join in joins if TenantAccountRole(join.role) in EDITING_ROLES),
            None,
        )
        if editor_join is None:
            raise RuntimeError("参考应用所在工作区没有可执行导入的账户。")

        account = session.get(Account, editor_join.account_id)
        if account is None:
            raise RuntimeError("找不到工作区编辑账户。")
        account.set_tenant_id_with_session(reference_app.tenant_id, session=session)

        result = AppDslService(session).import_app(
            account=account,
            import_mode="yaml-content",
            yaml_content=content,
        )
        if result.status == ImportStatus.FAILED:
            session.rollback()
        else:
            session.commit()

        return result.model_dump(mode="json")


def copy_secret_variable(
    source_app_id: str,
    target_app_id: str,
    variable_name: str,
) -> dict[str, object]:
    with app.app_context(), Session(db.engine, expire_on_commit=False) as session:
        source_app = session.get(App, source_app_id)
        target_app = session.get(App, target_app_id)
        if source_app is None or target_app is None:
            raise RuntimeError("找不到源应用或目标应用。")
        if source_app.tenant_id != target_app.tenant_id:
            raise RuntimeError("源应用与目标应用不属于同一工作区。")

        workflow_service = WorkflowService()
        source_workflow = workflow_service.get_draft_workflow(
            app_model=source_app,
            session=session,
        )
        target_workflow = workflow_service.get_draft_workflow(
            app_model=target_app,
            session=session,
        )
        if source_workflow is None or target_workflow is None:
            raise RuntimeError("源应用或目标应用缺少草稿工作流。")

        source_variable = next(
            (var for var in source_workflow.environment_variables if var.name == variable_name),
            None,
        )
        if source_variable is None or not str(source_variable.value):
            raise RuntimeError(f"源应用未配置变量：{variable_name}")

        target_variables = list(target_workflow.environment_variables)
        target_index = next(
            (index for index, var in enumerate(target_variables) if var.name == variable_name),
            None,
        )
        if target_index is None:
            raise RuntimeError(f"目标应用缺少变量：{variable_name}")

        target_variables[target_index] = target_variables[target_index].model_copy(
            update={"value": source_variable.value}
        )
        target_workflow.environment_variables = target_variables
        session.commit()
        return {
            "source_app_id": source_app_id,
            "target_app_id": target_app_id,
            "variable_name": variable_name,
            "configured": True,
        }


def main() -> None:
    if len(sys.argv) == 5 and sys.argv[1] == "copy-secret":
        result = copy_secret_variable(sys.argv[2], sys.argv[3], sys.argv[4])
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return
    if len(sys.argv) != 3:
        raise SystemExit(
            "用法：python dify_import_dsl_via_service.py <参考应用编号> <容器内DSL路径>；"
            "或 python dify_import_dsl_via_service.py copy-secret <源应用编号> "
            "<目标应用编号> <变量名>"
        )
    result = import_dsl(sys.argv[1], Path(sys.argv[2]))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if result.get("status") == ImportStatus.FAILED.value:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
