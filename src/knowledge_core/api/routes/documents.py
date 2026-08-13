from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from knowledge_core.api.dependencies import SessionDep
from knowledge_core.api.schemas import (
    DocumentDetail,
    DocumentListResponse,
    DocumentSummary,
    DocumentVersionSummary,
)
from knowledge_core.models.document import Document, DocumentVersion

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


@router.get("/{document_id}", response_model=DocumentDetail)
async def get_document_route(document_id: UUID, session: SessionDep) -> DocumentDetail:
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    version = (
        await session.get(DocumentVersion, document.current_version_id)
        if document.current_version_id
        else None
    )
    version_response = (
        DocumentVersionSummary(
            id=version.id,
            version_number=version.version_number,
            status=version.status,
            parser_name=version.parser_name,
            parser_version=version.parser_version,
            page_count=version.page_count,
            block_count=version.block_count,
            normalized_manifest_path=version.normalized_manifest_path,
            parsed_at=version.parsed_at,
            parse_error=version.parse_error,
        )
        if version
        else None
    )
    return DocumentDetail(
        id=document.id,
        title=document.title,
        document_kind=document.document_kind,
        language_codes=document.language_codes,
        current_version_id=document.current_version_id,
        archived_at=document.archived_at,
        current_version=version_response,
    )
