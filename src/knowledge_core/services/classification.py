from __future__ import annotations

import asyncio
import hashlib
import json
import re
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from knowledge_core.classification.base import DocumentClassifier
from knowledge_core.models.document import Document, DocumentVersion
from knowledge_core.models.import_record import ImportRecord
from knowledge_core.models.job import Job
from knowledge_core.models.taxonomy import (
    Course,
    DocumentAssignment,
    DocumentClassificationSuggestion,
    Subject,
)
from knowledge_core.services.jobs import mark_job_failed, mark_job_succeeded
from knowledge_core.services.lifecycle import LOCAL_OWNER, transition_version
from knowledge_core.storage.normalized_store import NormalizedDocumentStore


class ClassificationJobError(RuntimeError):
    """The classification job cannot be processed."""


class ClassificationConfirmationError(ValueError):
    """The suggested classification cannot be confirmed."""


async def process_classification_job(
    session: AsyncSession,
    classifier: DocumentClassifier,
    normalized_store: NormalizedDocumentStore,
    job: Job,
    max_chars: int,
) -> ImportRecord:
    import_id = _uuid_input(job, "import_id")
    version_id = _uuid_input(job, "document_version_id")
    record = await session.get(ImportRecord, import_id, with_for_update=True)
    version = await session.get(DocumentVersion, version_id, with_for_update=True)
    if record is None or version is None:
        raise ClassificationJobError("Import record or document version no longer exists")
    existing = await session.scalar(
        select(DocumentClassificationSuggestion.id).where(
            DocumentClassificationSuggestion.document_version_id == version_id
        )
    )
    if existing is not None and version.status in {
        "awaiting_review",
        "ready_for_indexing",
        "indexing",
        "published",
    }:
        record.status = version.status
        await mark_job_succeeded(session, job)
        return record
    if not version.normalized_manifest_path or not version.normalized_manifest_sha256:
        raise ClassificationJobError("Document version has no verified normalized artifact")

    document = await session.get(Document, version.document_id)
    if document is None:
        raise ClassificationJobError("Document no longer exists")
    record.status = "classifying"
    transition_version(session, version, "classifying", "version_classifying")
    version.classification_error = None
    record.error = None
    await session.commit()

    markdown = await asyncio.to_thread(
        normalized_store.read_markdown,
        Path(version.normalized_manifest_path),
        version.normalized_manifest_sha256,
        max_chars,
    )
    taxonomy = await _taxonomy_snapshot(session)
    result = await asyncio.to_thread(
        classifier.classify,
        document.title,
        markdown,
        taxonomy,
    )
    canonical = json.dumps(result.model_dump(mode="json"), ensure_ascii=False, sort_keys=True)
    result_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    record = await session.get(ImportRecord, import_id, with_for_update=True)
    version = await session.get(DocumentVersion, version_id, with_for_update=True)
    if record is None or version is None:
        raise ClassificationJobError("Classification target disappeared during inference")
    document = await session.get(Document, version.document_id)
    if document is None:
        raise ClassificationJobError("Classification target disappeared during inference")
    existing = await session.scalar(
        select(DocumentClassificationSuggestion.id).where(
            DocumentClassificationSuggestion.document_version_id == version_id
        )
    )
    if existing is None:
        for rank, candidate in enumerate(result.candidates, start=1):
            session.add(
                DocumentClassificationSuggestion(
                    document_version_id=version.id,
                    rank=rank,
                    subject_name=candidate.subject_name.strip(),
                    course_name=(candidate.course_name.strip() if candidate.course_name else None),
                    role=candidate.role,
                    confidence=candidate.confidence,
                    rationale=candidate.rationale.strip(),
                    classifier_name=classifier.name,
                    model_name=classifier.model_name,
                    result_hash=result_hash,
                    status="pending",
                )
            )
    document.language_codes = list(dict.fromkeys(result.language_codes))
    record.status = "awaiting_review"
    transition_version(
        session,
        version,
        "awaiting_review",
        "classification_awaiting_review",
        details={"classifier_name": classifier.name, "model_name": classifier.model_name},
    )
    version.classification_error = None
    record.error = None
    await mark_job_succeeded(session, job)
    await session.refresh(record)
    return record


async def mark_classification_failed(
    session: AsyncSession,
    job: Job,
    error_code: str,
    message: str,
) -> None:
    error = {"code": error_code, "message": message}
    try:
        import_id = _uuid_input(job, "import_id")
        version_id = _uuid_input(job, "document_version_id")
    except ClassificationJobError:
        await mark_job_failed(session, job, error_code, message)
        return
    record = await session.get(ImportRecord, import_id, with_for_update=True)
    version = await session.get(DocumentVersion, version_id, with_for_update=True)
    if record is not None and record.status not in {
        "ready_for_indexing",
        "indexing",
        "published",
    }:
        record.status = "failed_classification"
        record.error = error
    if version is not None and version.status == "classifying":
        transition_version(
            session,
            version,
            "failed_classification",
            "classification_failed",
            reason=message,
            details={"error_code": error_code},
        )
        version.classification_error = error
    await mark_job_failed(session, job, error_code, message)


async def confirm_classification(
    session: AsyncSession,
    document_id: UUID,
    suggestion_id: UUID,
) -> DocumentAssignment:
    document = await session.get(Document, document_id, with_for_update=True)
    if document is None or document.current_version_id is None:
        raise LookupError("Document not found")
    version = await session.get(DocumentVersion, document.current_version_id, with_for_update=True)
    suggestion = await session.get(
        DocumentClassificationSuggestion, suggestion_id, with_for_update=True
    )
    if version is None or suggestion is None or suggestion.document_version_id != version.id:
        raise ClassificationConfirmationError("Suggestion does not belong to the current version")
    if suggestion.status == "accepted":
        assignment = await session.scalar(
            select(DocumentAssignment).where(
                DocumentAssignment.source_suggestion_id == suggestion.id
            )
        )
        if assignment is None:
            raise ClassificationConfirmationError("Accepted suggestion has no assignment")
        if version.status == "classified":
            transition_version(
                session,
                version,
                "ready_for_indexing",
                "classification_confirmed",
                actor=LOCAL_OWNER,
            )
            await session.commit()
        return assignment
    if suggestion.status != "pending":
        raise ClassificationConfirmationError("Suggestion is no longer pending")

    subject = await _get_or_create_subject(session, suggestion.subject_name)
    course = (
        await _get_or_create_course(session, subject, suggestion.course_name)
        if suggestion.course_name
        else None
    )
    course_condition = (
        DocumentAssignment.course_id == course.id
        if course is not None
        else DocumentAssignment.course_id.is_(None)
    )
    assignment = await session.scalar(
        select(DocumentAssignment)
        .where(
            DocumentAssignment.document_id == document.id,
            DocumentAssignment.subject_id == subject.id,
            course_condition,
            DocumentAssignment.role == suggestion.role,
        )
        .with_for_update()
    )
    if assignment is None:
        assignment = DocumentAssignment(
            document_id=document.id,
            document_version_id=version.id,
            subject_id=subject.id,
            course_id=course.id if course else None,
            role=suggestion.role,
            confidence=suggestion.confidence,
            source_suggestion_id=suggestion.id,
            confirmed_by=LOCAL_OWNER,
            confirmed_at=datetime.now(UTC),
        )
        session.add(assignment)
    else:
        assignment.document_version_id = version.id
        assignment.confidence = suggestion.confidence
        assignment.source_suggestion_id = suggestion.id
        assignment.confirmed_by = LOCAL_OWNER
        assignment.confirmed_at = datetime.now(UTC)
    suggestion.status = "accepted"
    other_suggestions = await session.scalars(
        select(DocumentClassificationSuggestion).where(
            DocumentClassificationSuggestion.document_version_id == version.id,
            DocumentClassificationSuggestion.id != suggestion.id,
            DocumentClassificationSuggestion.status == "pending",
        )
    )
    for other in other_suggestions:
        other.status = "rejected"
    transition_version(
        session,
        version,
        "ready_for_indexing",
        "classification_confirmed",
        actor=LOCAL_OWNER,
        details={"suggestion_id": str(suggestion.id)},
    )
    version.classification_error = None
    record = await session.scalar(
        select(ImportRecord).where(ImportRecord.document_version_id == version.id).with_for_update()
    )
    if record is not None:
        record.status = "ready_for_indexing"
        record.error = None
    await session.commit()
    await session.refresh(assignment)
    return assignment


async def _taxonomy_snapshot(session: AsyncSession) -> list[dict[str, object]]:
    subjects = list(await session.scalars(select(Subject).where(Subject.archived_at.is_(None))))
    courses = list(await session.scalars(select(Course).where(Course.archived_at.is_(None))))
    courses_by_subject: dict[UUID, list[str]] = {}
    for course in courses:
        courses_by_subject.setdefault(course.subject_id, []).append(course.name)
    return [
        {"subject": subject.name, "courses": courses_by_subject.get(subject.id, [])}
        for subject in subjects
    ]


async def _get_or_create_subject(session: AsyncSession, name: str) -> Subject:
    normalized = name.strip()
    subject = await session.scalar(
        select(Subject).where(func.lower(Subject.name) == normalized.lower()).with_for_update()
    )
    if subject is None:
        subject = Subject(slug=_slug("subject", normalized), name=normalized)
        session.add(subject)
        await session.flush()
    return subject


async def _get_or_create_course(session: AsyncSession, subject: Subject, name: str) -> Course:
    normalized = name.strip()
    course = await session.scalar(
        select(Course)
        .where(Course.subject_id == subject.id, func.lower(Course.name) == normalized.lower())
        .with_for_update()
    )
    if course is None:
        course = Course(
            subject_id=subject.id,
            slug=_slug("course", normalized),
            name=normalized,
        )
        session.add(course)
        await session.flush()
    return course


def _slug(prefix: str, name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    readable = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    digest = hashlib.sha256(name.strip().lower().encode("utf-8")).hexdigest()[:10]
    return f"{readable[:70]}-{digest}" if readable else f"{prefix}-{digest}"


def _uuid_input(job: Job, key: str) -> UUID:
    value = job.input.get(key)
    if not isinstance(value, str):
        raise ClassificationJobError(f"Job input does not contain a valid {key}")
    try:
        return UUID(value)
    except ValueError as exc:
        raise ClassificationJobError(f"Job input contains an invalid {key}") from exc
