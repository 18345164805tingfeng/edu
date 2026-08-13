from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from knowledge_core.api.dependencies import SessionDep
from knowledge_core.api.schemas import DocumentListResponse, DocumentSummary
from knowledge_core.models.document import Document

router = APIRouter(prefix="/documents")


@router.get("", response_model=DocumentListResponse)
async def list_documents_route(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> DocumentListResponse:
    result = await session.scalars(
        select(Document).order_by(Document.created_at.desc()).limit(limit)
    )
    return DocumentListResponse(
        items=[
            DocumentSummary(
                id=document.id,
                title=document.title,
                document_kind=document.document_kind,
                language_codes=document.language_codes,
                current_version_id=document.current_version_id,
                archived_at=document.archived_at,
            )
            for document in result
        ]
    )
