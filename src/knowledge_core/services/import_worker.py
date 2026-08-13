from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from knowledge_core.models.document import Document, DocumentVersion, StoredFile
from knowledge_core.models.import_record import ImportRecord
from knowledge_core.models.job import Job
from knowledge_core.services.jobs import mark_job_failed, mark_job_succeeded
from knowledge_core.storage.content_store import ContentAddressedStore


class ImportJobError(RuntimeError):
    """The import job is invalid or no longer processable."""


async def process_import_job(
    session: AsyncSession,
    store: ContentAddressedStore,
    job: Job,
) -> ImportRecord:
    raw_import_id = job.input.get("import_id")
    if not isinstance(raw_import_id, str):
        raise ImportJobError("Job input does not contain a valid import_id")
    import_id = UUID(raw_import_id)
    record = await session.get(ImportRecord, import_id, with_for_update=True)
    if record is None:
        raise ImportJobError("Import record no longer exists")
    if record.document_version_id is not None and record.status in {
        "parsing",
        "awaiting_review",
    }:
        await mark_job_succeeded(session, job)
        return record

    record.status = "hashing"
    record.error = None
    await session.commit()

    content = store.ingest(Path(record.source_path))

    record = await session.get(ImportRecord, import_id, with_for_update=True)
    if record is None:
        raise ImportJobError("Import record disappeared during processing")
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

    title_hint = record.document_hint.get("title")
    title = title_hint.strip() if isinstance(title_hint, str) and title_hint.strip() else None
    source_path = Path(record.source_path)
    document = Document(
        title=title or source_path.stem,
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
        status="stored",
    )
    session.add(version)
    await session.flush()
    document.current_version_id = version.id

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

    await mark_job_succeeded(session, job)
    await session.refresh(record)
    return record


async def mark_import_failed(
    session: AsyncSession,
    job: Job,
    error_code: str,
    message: str,
) -> None:
    raw_import_id = job.input.get("import_id")
    if not isinstance(raw_import_id, str):
        return
    try:
        import_id = UUID(raw_import_id)
    except ValueError:
        return
    record = await session.get(ImportRecord, import_id, with_for_update=True)
    if record is not None and record.status != "stored":
        record.status = "failed"
        record.error = {"code": error_code, "message": message}
    await mark_job_failed(session, job, error_code, message)
