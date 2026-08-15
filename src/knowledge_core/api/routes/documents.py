from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from knowledge_core.api.dependencies import SessionDep
from knowledge_core.api.schemas import (
    ClassificationReviewResponse,
    ClassificationSuggestionResponse,
    ConfirmClassificationRequest,
    DocumentAssignmentResponse,
    DocumentDetail,
    DocumentLifecycleActionRequest,
    DocumentLifecycleEventResponse,
    DocumentLifecycleResponse,
    DocumentListResponse,
    DocumentSummary,
    DocumentVersionHistoryItem,
    DocumentVersionListResponse,
    DocumentVersionSummary,
)
from knowledge_core.models.document import Document, DocumentVersion
from knowledge_core.models.lifecycle import DocumentLifecycleEvent
from knowledge_core.models.taxonomy import (
    Course,
    DocumentAssignment,
    DocumentClassificationSuggestion,
    Subject,
)
from knowledge_core.services.classification import (
    ClassificationConfirmationError,
    confirm_classification,
)
from knowledge_core.services.lifecycle import set_document_archived

router = APIRouter(prefix="/documents")


@router.get("", response_model=DocumentListResponse)
async def list_documents_route(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    include_archived: bool = False,
) -> DocumentListResponse:
    query = select(Document).order_by(Document.created_at.desc()).limit(limit)
    if not include_archived:
        query = query.where(Document.archived_at.is_(None))
    result = await session.scalars(query)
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
    return await _document_detail(session, document)


@router.post("/{document_id}/archive", response_model=DocumentDetail)
async def archive_document_route(
    document_id: UUID,
    body: DocumentLifecycleActionRequest,
    session: SessionDep,
) -> DocumentDetail:
    document = await session.get(Document, document_id, with_for_update=True)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    set_document_archived(session, document, True, reason=body.reason)
    await session.commit()
    await session.refresh(document)
    return await _document_detail(session, document)


@router.post("/{document_id}/restore", response_model=DocumentDetail)
async def restore_document_route(
    document_id: UUID,
    body: DocumentLifecycleActionRequest,
    session: SessionDep,
) -> DocumentDetail:
    document = await session.get(Document, document_id, with_for_update=True)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    set_document_archived(session, document, False, reason=body.reason)
    await session.commit()
    await session.refresh(document)
    return await _document_detail(session, document)


@router.get("/{document_id}/lifecycle", response_model=DocumentLifecycleResponse)
async def get_document_lifecycle_route(
    document_id: UUID,
    session: SessionDep,
) -> DocumentLifecycleResponse:
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    version = (
        await session.get(DocumentVersion, document.current_version_id)
        if document.current_version_id
        else None
    )
    events = await session.scalars(
        select(DocumentLifecycleEvent)
        .where(DocumentLifecycleEvent.document_id == document.id)
        .order_by(DocumentLifecycleEvent.occurred_at.asc(), DocumentLifecycleEvent.id.asc())
    )
    return DocumentLifecycleResponse(
        document_id=document.id,
        document_state="archived" if document.archived_at else "active",
        current_version_id=document.current_version_id,
        current_version_state=version.status if version else None,
        events=[
            DocumentLifecycleEventResponse(
                id=event.id,
                document_version_id=event.document_version_id,
                event_type=event.event_type,
                from_state=event.from_state,
                to_state=event.to_state,
                actor=event.actor,
                reason=event.reason,
                details=event.details,
                occurred_at=event.occurred_at,
            )
            for event in events
        ],
    )


async def _document_detail(session: AsyncSession, document: Document) -> DocumentDetail:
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
            classification_error=version.classification_error,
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


@router.get("/{document_id}/versions", response_model=DocumentVersionListResponse)
async def list_document_versions_route(
    document_id: UUID,
    session: SessionDep,
) -> DocumentVersionListResponse:
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    versions = await session.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document.id)
        .order_by(DocumentVersion.version_number.desc())
    )
    return DocumentVersionListResponse(
        items=[
            DocumentVersionHistoryItem(
                id=version.id,
                version_number=version.version_number,
                content_sha256=version.content_sha256,
                source_filename=version.source_filename,
                source_mime_type=version.source_mime_type,
                status=version.status,
                parser_name=version.parser_name,
                parser_version=version.parser_version,
                page_count=version.page_count,
                block_count=version.block_count,
                created_at=version.created_at,
                is_current=version.id == document.current_version_id,
            )
            for version in versions
        ]
    )


@router.get("/{document_id}/classification", response_model=ClassificationReviewResponse)
async def get_document_classification_route(
    document_id: UUID,
    session: SessionDep,
) -> ClassificationReviewResponse:
    document = await session.get(Document, document_id)
    if document is None or document.current_version_id is None:
        raise HTTPException(status_code=404, detail="Document not found")
    version = await session.get(DocumentVersion, document.current_version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Document version not found")
    return await _classification_response(session, document, version)


@router.post("/{document_id}/classification/confirm", response_model=ClassificationReviewResponse)
async def confirm_document_classification_route(
    document_id: UUID,
    body: ConfirmClassificationRequest,
    session: SessionDep,
) -> ClassificationReviewResponse:
    try:
        await confirm_classification(session, document_id, body.suggestion_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ClassificationConfirmationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    document = await session.get(Document, document_id)
    if document is None or document.current_version_id is None:
        raise HTTPException(status_code=404, detail="Document not found")
    version = await session.get(DocumentVersion, document.current_version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Document version not found")
    return await _classification_response(session, document, version)


async def _classification_response(
    session: SessionDep,
    document: Document,
    version: DocumentVersion,
) -> ClassificationReviewResponse:
    suggestions = await session.scalars(
        select(DocumentClassificationSuggestion)
        .where(DocumentClassificationSuggestion.document_version_id == version.id)
        .order_by(DocumentClassificationSuggestion.rank.asc())
    )
    assignment_rows = await session.execute(
        select(DocumentAssignment, Subject, Course)
        .join(Subject, Subject.id == DocumentAssignment.subject_id)
        .outerjoin(Course, Course.id == DocumentAssignment.course_id)
        .where(DocumentAssignment.document_id == document.id)
        .order_by(DocumentAssignment.confirmed_at.asc())
    )
    return ClassificationReviewResponse(
        document_id=document.id,
        document_version_id=version.id,
        status=version.status,
        suggestions=[
            ClassificationSuggestionResponse(
                id=item.id,
                rank=item.rank,
                subject_name=item.subject_name,
                course_name=item.course_name,
                role=item.role,
                confidence=item.confidence,
                rationale=item.rationale,
                classifier_name=item.classifier_name,
                model_name=item.model_name,
                status=item.status,
            )
            for item in suggestions
        ],
        assignments=[
            DocumentAssignmentResponse(
                id=assignment.id,
                subject_id=subject.id,
                subject_name=subject.name,
                course_id=course.id if course else None,
                course_name=course.name if course else None,
                role=assignment.role,
                confidence=assignment.confidence,
                confirmed_by=assignment.confirmed_by,
                confirmed_at=assignment.confirmed_at,
            )
            for assignment, subject, course in assignment_rows
        ],
    )
