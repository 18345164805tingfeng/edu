from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from knowledge_core.models.document import DocumentVersion, StoredFile
from knowledge_core.models.import_record import ImportRecord
from knowledge_core.models.job import Job
from knowledge_core.parsing.registry import ParserRegistry
from knowledge_core.services.jobs import mark_job_failed, mark_job_succeeded
from knowledge_core.services.lifecycle import transition_version
from knowledge_core.storage.normalized_store import NormalizedDocumentStore


class ParseJobError(RuntimeError):
    """The parse job is invalid or no longer processable."""


async def process_parse_job(
    session: AsyncSession,
    registry: ParserRegistry,
    normalized_store: NormalizedDocumentStore,
    job: Job,
    max_file_size: int,
    max_num_pages: int,
) -> ImportRecord:
    import_id = _uuid_input(job, "import_id")
    version_id = _uuid_input(job, "document_version_id")
    record = await session.get(ImportRecord, import_id, with_for_update=True)
    version = await session.get(DocumentVersion, version_id, with_for_update=True)
    if record is None or version is None:
        raise ParseJobError("Import record or document version no longer exists")
    if version.normalized_manifest_path and version.status in {
        "parsed",
        "classifying",
        "awaiting_review",
        "ready_for_indexing",
        "indexing",
        "published",
    }:
        if version.status == "parsed" and record.classification_job_id is None:
            await _enqueue_classification(session, record, version)
        await mark_job_succeeded(session, job)
        return record

    transition_version(session, version, "parsing", "version_parsing_started")
    version.parse_error = None
    record.status = "parsing"
    record.error = None
    await session.commit()

    source_file = await session.get(StoredFile, version.source_file_id)
    if source_file is None:
        raise ParseJobError("Source file record no longer exists")
    parser = registry.select(version.source_filename)
    parsed = await asyncio.to_thread(
        parser.parse,
        Path(source_file.storage_path),
        max_file_size,
        max_num_pages,
    )
    artifact = await asyncio.to_thread(
        normalized_store.write,
        version.id,
        version.content_sha256,
        parser,
        parsed,
        {"max_file_size": max_file_size, "max_num_pages": max_num_pages},
    )

    record = await session.get(ImportRecord, import_id, with_for_update=True)
    version = await session.get(DocumentVersion, version_id, with_for_update=True)
    if record is None or version is None:
        raise ParseJobError("Import record or document version disappeared during parsing")
    version.parser_name = parser.name
    version.parser_version = parser.version
    version.parser_config_hash = artifact.parser_config_hash
    version.normalized_manifest_path = str(artifact.manifest_path)
    version.normalized_manifest_sha256 = artifact.manifest_sha256
    version.page_count = artifact.page_count
    version.block_count = artifact.block_count
    version.parsed_at = datetime.now(UTC)
    version.parse_error = None
    await _enqueue_classification(session, record, version)
    record.error = None
    await mark_job_succeeded(session, job)
    await session.refresh(record)
    return record


async def mark_parse_failed(
    session: AsyncSession,
    job: Job,
    error_code: str,
    message: str,
) -> None:
    try:
        import_id = _uuid_input(job, "import_id")
        version_id = _uuid_input(job, "document_version_id")
    except ParseJobError:
        return
    record = await session.get(ImportRecord, import_id, with_for_update=True)
    version = await session.get(DocumentVersion, version_id, with_for_update=True)
    error = {"code": error_code, "message": message}
    if record is not None and record.status not in {
        "awaiting_review",
        "ready_for_indexing",
        "indexing",
        "published",
    }:
        record.status = "failed_parse"
        record.error = error
    if version is not None and version.status == "parsing":
        transition_version(
            session,
            version,
            "failed_parse",
            "version_parse_failed",
            reason=message,
            details={"error_code": error_code},
        )
        version.parse_error = error
    await mark_job_failed(session, job, error_code, message)


def _uuid_input(job: Job, key: str) -> UUID:
    value = job.input.get(key)
    if not isinstance(value, str):
        raise ParseJobError(f"Job input does not contain a valid {key}")
    try:
        return UUID(value)
    except ValueError as exc:
        raise ParseJobError(f"Job input contains an invalid {key}") from exc


async def _enqueue_classification(
    session: AsyncSession,
    record: ImportRecord,
    version: DocumentVersion,
) -> None:
    classification_job = Job(
        job_type="classify_document",
        status="pending",
        priority=0,
        attempt_count=0,
        max_attempts=3,
        available_at=datetime.now(UTC),
        input={
            "import_id": str(record.id),
            "document_version_id": str(version.id),
        },
    )
    session.add(classification_job)
    await session.flush()
    record.classification_job_id = classification_job.id
    record.status = "classifying"
    transition_version(session, version, "classifying", "version_classifying")
