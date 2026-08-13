from __future__ import annotations

from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, status

from knowledge_core.api.dependencies import ContentStoreDep, SessionDep
from knowledge_core.api.schemas import CreateImportRequest, ImportResponse
from knowledge_core.models.import_record import ImportRecord
from knowledge_core.services.imports import (
    IdempotencyConflictError,
    ImportCommand,
    create_import,
    get_import,
)
from knowledge_core.storage.content_store import ImportPathError

router = APIRouter(prefix="/imports")


def _response(record: ImportRecord) -> ImportResponse:
    return ImportResponse(
        import_id=record.id,
        job_id=record.job_id,
        parse_job_id=record.parse_job_id,
        classification_job_id=record.classification_job_id,
        status=record.status,
        document_id=record.document_id,
        document_version_id=record.document_version_id,
        error=record.error,
    )


@router.post("", response_model=ImportResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_import_route(
    body: CreateImportRequest,
    session: SessionDep,
    store: ContentStoreDep,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=200, alias="Idempotency-Key")],
) -> ImportResponse:
    command = ImportCommand(
        source_path=Path(body.source.path),
        document_hint=body.document_hint,
        assignment_hints=body.assignment_hints,
    )
    try:
        record = await create_import(session, store, command, idempotency_key)
    except ImportPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except IdempotencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _response(record)


@router.get("/{import_id}", response_model=ImportResponse)
async def get_import_route(
    import_id: UUID,
    session: SessionDep,
) -> ImportResponse:
    record = await get_import(session, import_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Import not found")
    return _response(record)
