from __future__ import annotations

import json
import sys
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import app
from extensions.ext_database import db
from models.account import Account
from models.dataset import Dataset, DatasetProcessRule, Document, DocumentSegment
from models.enums import ProcessRuleMode
from services.dataset_service import DocumentService


PENDING_DATASET_ID = "2526c12f-ae87-4a14-92b0-4c65972a932c"
VERIFIED_DATASET_ID = "2a7077d0-ab72-440d-bb3c-541ddcfda546"
SENSOR_TEST_DOCUMENT_ID = "026ee2ea-88c1-493e-a914-1b1d108caf33"
LEGACY_PENDING_DOCUMENT_ID = "ce2af7fa-73d3-41c4-acf3-dbad6f5fe40e"
LEGACY_QA_DOCUMENT_ID = "7b0a0bd4-d9e0-40fa-8350-b45e4253d7be"

CASE_RULES = {
    "pre_processing_rules": [
        {"id": "remove_extra_spaces", "enabled": False},
        {"id": "remove_urls_emails", "enabled": False},
    ],
    "segmentation": {
        "separator": "\n\n---CASE-END---\n\n",
        "max_tokens": 1800,
        "chunk_overlap": 0,
    },
}

CASE_RETRIEVAL_MODEL = {
    "search_method": "hybrid_search",
    "reranking_enable": True,
    "reranking_mode": "reranking_model",
    "reranking_model": {
        "reranking_model_name": "gte-rerank",
        "reranking_provider_name": "langgenius/tongyi/tongyi",
    },
    "top_k": 3,
    "score_threshold_enabled": True,
    "score_threshold": 0.35,
    "weights": None,
}

PENDING_DESCRIPTION = (
    "仅存储通过确定性病例准入门的水质、生理、复合警告，以及非传感器原因的"
    "未决人工复核候选；传感器异常、正常和观察状态不写入。每份文档为一张"
    "待审核病例卡，人工审核后再迁移至生蚝病历本。"
)
VERIFIED_DESCRIPTION = (
    "仅存储经人工审核确认的牡蛎连续监测病例卡；不得写入未经审核候选、"
    "纯传感器故障或通用问答。"
)


def _segment_count(session: Session, document_id: str) -> int:
    return int(
        session.scalar(
            select(func.count(DocumentSegment.id)).where(
                DocumentSegment.document_id == document_id
            )
        )
        or 0
    )


def _latest_rule(session: Session, dataset_id: str) -> DatasetProcessRule | None:
    return session.scalar(
        select(DatasetProcessRule)
        .where(DatasetProcessRule.dataset_id == dataset_id)
        .order_by(DatasetProcessRule.created_at.desc())
        .limit(1)
    )


def _snapshot(session: Session, dataset: Dataset) -> dict[str, Any]:
    documents = list(
        session.scalars(
            select(Document)
            .where(Document.dataset_id == dataset.id)
            .order_by(Document.created_at)
        ).all()
    )
    rule = _latest_rule(session, dataset.id)
    return {
        "id": dataset.id,
        "name": dataset.name,
        "description": dataset.description,
        "indexing_technique": dataset.indexing_technique,
        "chunk_structure": dataset.chunk_structure,
        "retrieval_model": dataset.retrieval_model,
        "latest_process_rule": (
            {
                "id": rule.id,
                "mode": str(rule.mode),
                "rules": rule.rules_dict,
            }
            if rule is not None
            else None
        ),
        "documents": [
            {
                "id": document.id,
                "name": document.name,
                "indexing_status": str(document.indexing_status),
                "enabled": document.enabled,
                "archived": document.archived,
                "doc_form": str(document.doc_form),
                "doc_language": document.doc_language,
                "segment_count": _segment_count(session, document.id),
            }
            for document in documents
        ],
    }


def _ensure_rule(
    session: Session, dataset: Dataset, account: Account
) -> DatasetProcessRule:
    latest = _latest_rule(session, dataset.id)
    if (
        latest is not None
        and str(latest.mode) == ProcessRuleMode.CUSTOM.value
        and latest.rules_dict == CASE_RULES
    ):
        return latest
    rule = DatasetProcessRule(
        dataset_id=dataset.id,
        mode=ProcessRuleMode.CUSTOM,
        rules=json.dumps(CASE_RULES, ensure_ascii=False, sort_keys=True),
        created_by=account.id,
    )
    session.add(rule)
    session.flush()
    return rule


def _load_targets(session: Session) -> tuple[Dataset, Dataset, Account]:
    pending = session.get(Dataset, PENDING_DATASET_ID)
    verified = session.get(Dataset, VERIFIED_DATASET_ID)
    if pending is None or pending.name != "待定病历本":
        raise RuntimeError("待定病历本编号或名称不匹配，拒绝修改。")
    if verified is None or verified.name != "生蚝病历本":
        raise RuntimeError("生蚝病历本编号或名称不匹配，拒绝修改。")
    if pending.tenant_id != verified.tenant_id:
        raise RuntimeError("两个病例知识库不属于同一工作区，拒绝修改。")
    account = session.get(Account, pending.created_by)
    if account is None:
        raise RuntimeError("找不到待定病历本创建账户。")
    return pending, verified, account


def inspect_datasets() -> dict[str, Any]:
    with app.app_context(), Session(db.engine, expire_on_commit=False) as session:
        pending, verified, _ = _load_targets(session)
        return {
            "mode": "inspect",
            "datasets": [_snapshot(session, pending), _snapshot(session, verified)],
        }


def harden_datasets() -> dict[str, Any]:
    with app.app_context(), Session(db.engine, expire_on_commit=False) as session:
        pending, verified, account = _load_targets(session)
        before = [_snapshot(session, pending), _snapshot(session, verified)]

        deleted_sensor_document = False
        sensor_document = session.get(Document, SENSOR_TEST_DOCUMENT_ID)
        if sensor_document is not None:
            if sensor_document.dataset_id != pending.id:
                raise RuntimeError("C23测试文档不属于待定病历本，拒绝删除。")
            if not sensor_document.name.startswith("待审核病例_CONT_B6_23_"):
                raise RuntimeError("C23测试文档名称不匹配，拒绝删除。")
            DocumentService.delete_document(sensor_document, session)
            deleted_sensor_document = True

        archived_legacy_pending = False
        legacy_pending = session.get(Document, LEGACY_PENDING_DOCUMENT_ID)
        if legacy_pending is not None:
            if legacy_pending.dataset_id != pending.id:
                raise RuntimeError("旧待定测试样例不属于待定病历本，拒绝归档。")
            if not legacy_pending.name.startswith("常规病历_"):
                raise RuntimeError("旧待定测试样例名称不匹配，拒绝归档。")
            if not legacy_pending.archived:
                DocumentService.batch_update_document_status(
                    pending,
                    [legacy_pending.id],
                    "archive",
                    account,
                    session,
                )
                archived_legacy_pending = True

        archived_legacy_qa = False
        legacy_qa = session.get(Document, LEGACY_QA_DOCUMENT_ID)
        if legacy_qa is not None:
            if legacy_qa.dataset_id != verified.id:
                raise RuntimeError("通用问答CSV不属于生蚝病历本，拒绝归档。")
            if not legacy_qa.archived:
                DocumentService.batch_update_document_status(
                    verified,
                    [legacy_qa.id],
                    "archive",
                    account,
                    session,
                )
                archived_legacy_qa = True

        pending.description = PENDING_DESCRIPTION
        pending.retrieval_model = dict(CASE_RETRIEVAL_MODEL)
        pending.chunk_structure = "text_model"
        pending.updated_by = account.id
        verified.description = VERIFIED_DESCRIPTION
        verified.retrieval_model = dict(CASE_RETRIEVAL_MODEL)
        verified.chunk_structure = "text_model"
        verified.updated_by = account.id

        for document in session.scalars(
            select(Document).where(
                Document.dataset_id == pending.id,
                Document.archived.is_(False),
            )
        ).all():
            document.doc_language = "Chinese Simplified"
            session.add(document)

        _ensure_rule(session, pending, account)
        _ensure_rule(session, verified, account)
        session.add_all([pending, verified])
        session.commit()

        after = [_snapshot(session, pending), _snapshot(session, verified)]
        return {
            "mode": "apply",
            "deleted_sensor_document": deleted_sensor_document,
            "archived_legacy_pending": archived_legacy_pending,
            "archived_legacy_qa": archived_legacy_qa,
            "before": before,
            "after": after,
        }


def main() -> None:
    if len(sys.argv) == 1:
        result = inspect_datasets()
    elif len(sys.argv) == 2 and sys.argv[1] == "--apply":
        result = harden_datasets()
    else:
        raise SystemExit("用法：python dify_harden_case_memory_datasets.py [--apply]")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
