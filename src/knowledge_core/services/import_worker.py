from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from knowledge_core.models.document import (
    Document,
    DocumentSource,
    DocumentVersion,
    StoredFile,
)
from knowledge_core.models.import_record import ImportRecord
from knowledge_core.models.job import Job
from knowledge_core.services.jobs import mark_job_failed, mark_job_succeeded
from knowledge_core.services.lifecycle import record_current_version_selected, record_version_stored
from knowledge_core.storage.content_store import ContentAddressedStore, StoredContent


class ImportJobError(RuntimeError):
    """The import job is invalid or no longer processable."""


async def process_import_job(
    session: AsyncSession,
    store: ContentAddressedStore,
    job: Job,
) -> ImportRecord:
    import_id = _import_id(job)
    record = await session.get(ImportRecord, import_id, with_for_update=True)
    if record is None:
        raise ImportJobError("Import record no longer exists")
    if record.document_version_id is not None and (
        record.parse_job_id is not None or record.status in {"unchanged", "reused_version"}
    ):
        await mark_job_succeeded(session, job)
        return record

    record.status = "hashing"
    record.error = None
    await session.commit()
    content = store.ingest(Path(record.source_path))

    record = await session.get(ImportRecord, import_id, with_for_update=True)
    if record is None:
        raise ImportJobError("Import record disappeared during processing")
    canonical_path = os.path.normcase(record.source_path)
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"document-source:{canonical_path}"},
    )
    stored_file = await _get_or_create_stored_file(session, content)
    source = await session.scalar(
        select(DocumentSource)
        .where(DocumentSource.canonical_path == canonical_path)
        .with_for_update()
    )
    if source is None:
        source = await _recover_legacy_source(session, record, canonical_path, content)

    if source is None:
        document, version = await _create_document(session, record, stored_file, content)
        source = DocumentSource(
            source_type="local_path",
            canonical_path=canonical_path,
            document_id=document.id,
            last_content_sha256=content.sha256,
            last_size_bytes=content.size_bytes,
            last_modified_ns=content.source_mtime_ns,
            last_seen_at=datetime.now(UTC),
        )
        session.add(source)
        await session.flush()
        await _enqueue_parse(session, record, document, version)
    else:
        existing_document = await session.get(Document, source.document_id, with_for_update=True)
        if existing_document is None:
            raise ImportJobError("Document source points to a missing document")
        document = existing_document
        matched_version = await session.scalar(
            select(DocumentVersion).where(
                DocumentVersion.document_id == document.id,
                DocumentVersion.content_sha256 == content.sha256,
            )
        )
        if source.last_content_sha256 == content.sha256 and matched_version is not None:
            record.status = "unchanged"
            record.document_id = document.id
            record.document_version_id = matched_version.id
        elif matched_version is not None:
            previous_version_id = document.current_version_id
            document.current_version_id = matched_version.id
            record_current_version_selected(session, document, previous_version_id, matched_version)
            record.status = "reused_version"
            record.document_id = document.id
            record.document_version_id = matched_version.id
        else:
            version = await _create_next_version(session, document, stored_file, content)
            await _enqueue_parse(session, record, document, version)
        _apply_title_hint(document, record)
        _observe_source(source, content)

    await mark_job_succeeded(session, job)
    await session.refresh(record)
    return record


async def _get_or_create_stored_file(session: AsyncSession, content: StoredContent) -> StoredFile:
    stored_file = await session.scalar(
        select(StoredFile).where(StoredFile.sha256 == content.sha256)
    )
    if stored_file is None:
        stored_file = StoredFile(
            sha256=content.sha256,
            size_bytes=content.size_bytes,
            mime_type=content.mime_type,
            storage_path=str(content.storage_path),
            original_filename=content.original_filename,
            verified_at=datetime.now(UTC),
        )
        session.add(stored_file)
        await session.flush()
    return stored_file


async def _create_document(
    session: AsyncSession,
    record: ImportRecord,
    stored_file: StoredFile,
    content: StoredContent,
) -> tuple[Document, DocumentVersion]:
    source_path = Path(record.source_path)
    document = Document(
        title=_title_hint(record) or source_path.stem,
        document_kind=source_path.suffix.lower().lstrip(".") or "document",
        language_codes=[],
        document_metadata={"source_filename": source_path.name},
    )
    session.add(document)
    await session.flush()
    version = DocumentVersion(
        document_id=document.id,
        version_number=1,
        content_sha256=content.sha256,
        source_file_id=stored_file.id,
        source_filename=content.original_filename,
        source_mime_type=content.mime_type,
        status="stored",
    )
    session.add(version)
    await session.flush()
    record_version_stored(
        session,
        version,
        details={"source_filename": content.original_filename, "version_number": 1},
    )
    document.current_version_id = version.id
    return document, version


async def _create_next_version(
    session: AsyncSession,
    document: Document,
    stored_file: StoredFile,
    content: StoredContent,
) -> DocumentVersion:
    highest = await session.scalar(
        select(func.max(DocumentVersion.version_number)).where(
            DocumentVersion.document_id == document.id
        )
    )
    version = DocumentVersion(
        document_id=document.id,
        version_number=(highest or 0) + 1,
        content_sha256=content.sha256,
        source_file_id=stored_file.id,
        source_filename=content.original_filename,
        source_mime_type=content.mime_type,
        status="stored",
    )
    session.add(version)
    await session.flush()
    record_version_stored(
        session,
        version,
        details={
            "source_filename": content.original_filename,
            "version_number": version.version_number,
        },
    )
    document.current_version_id = version.id
    return version


async def _enqueue_parse(
    session: AsyncSession,
    record: ImportRecord,
    document: Document,
    version: DocumentVersion,
) -> None:
    record.status = "stored"
    record.document_id = document.id
    record.document_version_id = version.id
    parse_job = Job(
        job_type="parse_document",
        status="pending",
        priority=0,
        attempt_count=0,
        max_attempts=3,
        available_at=datetime.now(UTC),
        input={"import_id": str(record.id), "document_version_id": str(version.id)},
    )
    session.add(parse_job)
    await session.flush()
    record.parse_job_id = parse_job.id
    record.status = "parsing"


async def _recover_legacy_source(
    session: AsyncSession,
    record: ImportRecord,
    canonical_path: str,
    content: StoredContent,
) -> DocumentSource | None:
    previous = await session.scalar(
        select(ImportRecord)
        .where(
            ImportRecord.id != record.id,
            ImportRecord.source_path == record.source_path,
            ImportRecord.document_id.is_not(None),
        )
        .order_by(ImportRecord.created_at.desc())
        .limit(1)
    )
    if previous is None or previous.document_id is None:
        return None
    previous_version = (
        await session.get(DocumentVersion, previous.document_version_id)
        if previous.document_version_id
        else None
    )
    source = DocumentSource(
        source_type="local_path",
        canonical_path=canonical_path,
        document_id=previous.document_id,
        last_content_sha256=(
            previous_version.content_sha256 if previous_version else content.sha256
        ),
        last_size_bytes=content.size_bytes,
        last_modified_ns=content.source_mtime_ns,
        last_seen_at=datetime.now(UTC),
    )
    session.add(source)
    await session.flush()
    return source


def _observe_source(source: DocumentSource, content: StoredContent) -> None:
    source.last_content_sha256 = content.sha256
    source.last_size_bytes = content.size_bytes
    source.last_modified_ns = content.source_mtime_ns
    source.last_seen_at = datetime.now(UTC)


def _title_hint(record: ImportRecord) -> str | None:
    value = record.document_hint.get("title")
    return value.strip() if isinstance(value, str) and value.strip() else None


def _apply_title_hint(document: Document, record: ImportRecord) -> None:
    if title := _title_hint(record):
        document.title = title


def _import_id(job: Job) -> UUID:
    raw_import_id = job.input.get("import_id")
    if not isinstance(raw_import_id, str):
        raise ImportJobError("Job input does not contain a valid import_id")
    try:
        return UUID(raw_import_id)
    except ValueError as exc:
        raise ImportJobError("Job input contains an invalid import_id") from exc


async def mark_import_failed(
    session: AsyncSession,
    job: Job,
    error_code: str,
    message: str,
) -> None:
    try:
        import_id = _import_id(job)
    except ImportJobError:
        await mark_job_failed(session, job, error_code, message)
        return
    record = await session.get(ImportRecord, import_id, with_for_update=True)
    if record is not None and record.status not in {"unchanged", "reused_version"}:
        record.status = "failed"
        record.error = {"code": error_code, "message": message}
    await mark_job_failed(session, job, error_code, message)
