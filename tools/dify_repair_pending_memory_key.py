from __future__ import annotations

import hmac
import json
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import app
from extensions.ext_database import db
from models import App
from models.dataset import Dataset
from models.enums import ApiTokenType
from models.model import ApiToken
from services.workflow_service import WorkflowService


VARIABLE_NAME = "PENDING_MEMORY_API_KEY"


def audit_or_repair(app_id: str, dataset_id: str, repair: bool) -> dict[str, object]:
    with app.app_context(), Session(db.engine, expire_on_commit=False) as session:
        app_model = session.get(App, app_id)
        dataset = session.get(Dataset, dataset_id)
        if app_model is None:
            raise RuntimeError(f"找不到应用：{app_id}")
        if dataset is None:
            raise RuntimeError(f"找不到知识库：{dataset_id}")
        if app_model.tenant_id != dataset.tenant_id:
            raise RuntimeError("应用与待审核知识库不属于同一工作区。")

        workflow = WorkflowService().get_draft_workflow(
            app_model=app_model,
            session=session,
        )
        if workflow is None:
            raise RuntimeError("应用没有草稿工作流。")

        variables = list(workflow.environment_variables)
        variable_index = next(
            (index for index, item in enumerate(variables) if item.name == VARIABLE_NAME),
            None,
        )
        if variable_index is None:
            raise RuntimeError(f"草稿缺少环境变量：{VARIABLE_NAME}")

        tokens = list(
            session.scalars(
                select(ApiToken)
                .where(
                    ApiToken.type == ApiTokenType.DATASET,
                    ApiToken.tenant_id == dataset.tenant_id,
                )
                .order_by(ApiToken.created_at.desc())
            ).all()
        )
        current_value = str(variables[variable_index].value or "")
        matching_token = next(
            (
                token
                for token in tokens
                if hmac.compare_digest(current_value, str(token.token))
            ),
            None,
        )
        before_matches = matching_token is not None
        created_new_token = False

        if repair and not before_matches:
            if tokens:
                replacement = tokens[0]
            else:
                replacement = ApiToken()
                replacement.tenant_id = dataset.tenant_id
                replacement.type = ApiTokenType.DATASET
                replacement.token = ApiToken.generate_api_key("ds-", 24, session=session)
                session.add(replacement)
                tokens.insert(0, replacement)
                created_new_token = True

            variables[variable_index] = variables[variable_index].model_copy(
                update={"value": replacement.token}
            )
            workflow.environment_variables = variables
            session.commit()
            current_value = str(variables[variable_index].value or "")
            matching_token = replacement

        after_matches = matching_token is not None and hmac.compare_digest(
            current_value,
            str(matching_token.token),
        )
        return {
            "app_id": app_id,
            "dataset_id": dataset_id,
            "variable_name": VARIABLE_NAME,
            "dataset_token_count": len(tokens),
            "dataset_api_enabled": bool(dataset.enable_api),
            "secret_is_configured": bool(current_value),
            "before_matches_dataset_token": before_matches,
            "repair_requested": repair,
            "created_new_dataset_token": created_new_token,
            "after_matches_dataset_token": after_matches,
        }


def main() -> None:
    if len(sys.argv) not in {3, 4}:
        raise SystemExit(
            "用法：python dify_repair_pending_memory_key.py <应用编号> <知识库编号> [--repair]"
        )
    repair = len(sys.argv) == 4 and sys.argv[3] == "--repair"
    if len(sys.argv) == 4 and not repair:
        raise SystemExit("第三个参数只允许为 --repair。")
    result = audit_or_repair(sys.argv[1], sys.argv[2], repair)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
