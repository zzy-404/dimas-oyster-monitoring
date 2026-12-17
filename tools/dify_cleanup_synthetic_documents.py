from __future__ import annotations

import json
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import app
from extensions.ext_database import db
from models.dataset import Document
from services.dataset_service import DocumentService


def find_documents(dataset_id: str, prefix: str) -> list[Document]:
    with app.app_context(), Session(db.engine, expire_on_commit=False) as session:
        documents = list(
            session.scalars(select(Document).where(Document.dataset_id == dataset_id)).all()
        )
        return [document for document in documents if document.name.startswith(prefix)]


def delete_documents(dataset_id: str, prefix: str) -> dict[str, object]:
    with app.app_context(), Session(db.engine, expire_on_commit=False) as session:
        documents = list(
            session.scalars(select(Document).where(Document.dataset_id == dataset_id)).all()
        )
        targets = [document for document in documents if document.name.startswith(prefix)]
        names = [document.name for document in targets]
        for document in targets:
            DocumentService.delete_document(document, session)
        remaining = list(
            session.scalars(select(Document).where(Document.dataset_id == dataset_id)).all()
        )
        return {
            "dataset_id": dataset_id,
            "prefix": prefix,
            "deleted_count": len(targets),
            "deleted_names": names,
            "remaining_count": len(remaining),
            "remaining_matching_count": sum(
                document.name.startswith(prefix) for document in remaining
            ),
        }


def main() -> None:
    if len(sys.argv) not in {3, 4}:
        raise SystemExit(
            "用法：python dify_cleanup_synthetic_documents.py <知识库编号> <名称前缀> [--delete]"
        )
    dataset_id = sys.argv[1]
    prefix = "" if sys.argv[2] == "--list-all" else sys.argv[2]
    if len(sys.argv) == 4:
        if sys.argv[3] != "--delete":
            raise SystemExit("第三个参数只允许为 --delete。")
        result = delete_documents(dataset_id, prefix)
    else:
        documents = find_documents(dataset_id, prefix)
        result = {
            "dataset_id": dataset_id,
            "prefix": prefix,
            "matching_count": len(documents),
            "matching_names": [document.name for document in documents],
        }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
