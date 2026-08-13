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


class DocumentSummary(BaseModel):
    id: UUID
    title: str
    document_kind: str
    language_codes: list[str]
    current_version_id: UUID | None
    archived_at: datetime | None


class DocumentListResponse(BaseModel):
    items: list[DocumentSummary]
