from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class LocalPathSource(BaseModel):
    type: Literal["local_path"]
    path: str = Field(min_length=1)


class CreateImportRequest(BaseModel):
    source: LocalPathSource
    document_hint: dict[str, Any] = Field(default_factory=dict)
    assignment_hints: list[dict[str, Any]] = Field(default_factory=list)


class ImportResponse(BaseModel):
    import_id: UUID
    job_id: UUID
    parse_job_id: UUID | None = None
    status: str
    document_id: UUID | None = None
    document_version_id: UUID | None = None
    error: dict[str, Any] | None = None


class JobResponse(BaseModel):
    id: UUID
    job_type: str
    status: str
    attempt_count: int
    max_attempts: int
    available_at: datetime
    error: dict[str, Any] | None = None


class JobListResponse(BaseModel):
    items: list[JobResponse]


class JobAttemptResponse(BaseModel):
    id: UUID
    attempt_number: int
    status: str
    worker_id: str
    started_at: datetime
    finished_at: datetime | None
    error: dict[str, Any] | None = None


class JobAttemptListResponse(BaseModel):
    items: list[JobAttemptResponse]


class RetryJobRequest(BaseModel):
    additional_attempts: int = Field(default=1, ge=1, le=10)


class DocumentSummary(BaseModel):
    id: UUID
    title: str
    document_kind: str
    language_codes: list[str]
    current_version_id: UUID | None
    archived_at: datetime | None


class DocumentListResponse(BaseModel):
    items: list[DocumentSummary]


class DocumentVersionSummary(BaseModel):
    id: UUID
    version_number: int
    status: str
    parser_name: str | None
    parser_version: str | None
    page_count: int | None
    block_count: int | None
    normalized_manifest_path: str | None
    parsed_at: datetime | None
    parse_error: dict[str, Any] | None


class DocumentDetail(DocumentSummary):
    current_version: DocumentVersionSummary | None
