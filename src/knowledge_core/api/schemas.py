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
    classification_job_id: UUID | None = None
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
    classification_error: dict[str, Any] | None


class DocumentDetail(DocumentSummary):
    current_version: DocumentVersionSummary | None


class DocumentVersionHistoryItem(BaseModel):
    id: UUID
    version_number: int
    content_sha256: str
    source_filename: str
    source_mime_type: str
    status: str
    parser_name: str | None
    parser_version: str | None
    page_count: int | None
    block_count: int | None
    created_at: datetime
    is_current: bool


class DocumentVersionListResponse(BaseModel):
    items: list[DocumentVersionHistoryItem]


class DocumentLifecycleActionRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class DocumentLifecycleEventResponse(BaseModel):
    id: UUID
    document_version_id: UUID | None
    event_type: str
    from_state: str | None
    to_state: str
    actor: str
    reason: str | None
    details: dict[str, Any]
    occurred_at: datetime


class DocumentLifecycleResponse(BaseModel):
    document_id: UUID
    document_state: Literal["active", "archived"]
    current_version_id: UUID | None
    current_version_state: str | None
    events: list[DocumentLifecycleEventResponse]


class ClassificationSuggestionResponse(BaseModel):
    id: UUID
    rank: int
    subject_name: str
    course_name: str | None
    role: str
    confidence: float
    rationale: str
    classifier_name: str
    model_name: str
    status: str


class DocumentAssignmentResponse(BaseModel):
    id: UUID
    subject_id: UUID
    subject_name: str
    course_id: UUID | None
    course_name: str | None
    role: str
    confidence: float
    confirmed_by: str
    confirmed_at: datetime


class ClassificationReviewResponse(BaseModel):
    document_id: UUID
    document_version_id: UUID
    status: str
    suggestions: list[ClassificationSuggestionResponse]
    assignments: list[DocumentAssignmentResponse]


class ConfirmClassificationRequest(BaseModel):
    suggestion_id: UUID


class CourseResponse(BaseModel):
    id: UUID
    slug: str
    name: str


class SubjectResponse(BaseModel):
    id: UUID
    slug: str
    name: str
    courses: list[CourseResponse]


class SubjectListResponse(BaseModel):
    items: list[SubjectResponse]
