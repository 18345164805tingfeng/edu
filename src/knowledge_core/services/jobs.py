from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from knowledge_core.models.document import DocumentVersion
from knowledge_core.models.import_record import ImportRecord
from knowledge_core.models.job import Job, JobAttempt
from knowledge_core.services.lifecycle import transition_version


class JobNotRetryableError(ValueError):
    """The requested job cannot be manually retried in its current state."""


async def claim_next_job(
    session: AsyncSession,
    worker_id: str,
    lease_seconds: int,
) -> Job | None:
    now = datetime.now(UTC)
    await _dead_letter_exhausted_lease(session, now)
    claimable = or_(
        and_(
            Job.status == "pending",
            Job.available_at <= now,
            Job.attempt_count < Job.max_attempts,
        ),
        and_(
            Job.status == "running",
            Job.lease_expires_at < now,
            Job.attempt_count < Job.max_attempts,
        ),
    )
    statement = (
        select(Job)
        .where(claimable)
        .order_by(Job.priority.desc(), Job.available_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    job = await session.scalar(statement)
    if job is None:
        await session.rollback()
        return None

    previous_attempt = await session.scalar(
        select(JobAttempt)
        .where(JobAttempt.job_id == job.id, JobAttempt.status == "running")
        .with_for_update()
    )
    if previous_attempt is not None:
        previous_attempt.status = "lease_expired"
        previous_attempt.finished_at = now
        previous_attempt.error = {
            "code": "WorkerLeaseExpired",
            "message": "Worker lease expired before the attempt completed",
        }

    job.status = "running"
    job.lease_owner = worker_id
    job.lease_expires_at = now + timedelta(seconds=lease_seconds)
    job.attempt_count += 1
    job.error = None
    session.add(
        JobAttempt(
            job_id=job.id,
            attempt_number=job.attempt_count,
            status="running",
            worker_id=worker_id,
            started_at=now,
        )
    )
    await session.commit()
    await session.refresh(job)
    return job


async def mark_job_failed(
    session: AsyncSession,
    job: Job,
    error_code: str,
    message: str,
) -> None:
    current = await session.get(Job, job.id, with_for_update=True)
    if current is None:
        return
    if not _owns_current_attempt(current, job):
        await session.rollback()
        return
    retry = current.attempt_count < current.max_attempts
    current.status = "pending" if retry else "dead_letter"
    current.available_at = datetime.now(UTC) + timedelta(seconds=5)
    current.lease_owner = None
    current.lease_expires_at = None
    current.error = {"code": error_code, "message": message}
    attempt = await _attempt(session, current.id, job.attempt_count)
    if attempt is not None:
        attempt.status = "failed"
        attempt.finished_at = datetime.now(UTC)
        attempt.error = current.error
    await session.commit()


async def mark_job_succeeded(session: AsyncSession, job: Job) -> None:
    current = await session.get(Job, job.id, with_for_update=True)
    if current is None:
        return
    if not _owns_current_attempt(current, job):
        await session.rollback()
        return
    current.status = "succeeded"
    current.lease_owner = None
    current.lease_expires_at = None
    current.error = None
    attempt = await _attempt(session, current.id, job.attempt_count)
    if attempt is not None:
        attempt.status = "succeeded"
        attempt.finished_at = datetime.now(UTC)
        attempt.error = None
    await session.commit()


async def retry_dead_letter_job(
    session: AsyncSession,
    job_id: UUID,
    additional_attempts: int,
) -> Job:
    if additional_attempts < 1:
        raise ValueError("additional_attempts must be positive")
    job = await session.get(Job, job_id, with_for_update=True)
    if job is None:
        raise LookupError("Job not found")
    if job.status != "dead_letter":
        raise JobNotRetryableError("Only dead-letter jobs can be manually retried")

    job.max_attempts += additional_attempts
    job.status = "pending"
    job.available_at = datetime.now(UTC)
    job.lease_owner = None
    job.lease_expires_at = None
    job.error = None
    await _restore_domain_state(session, job)
    await session.commit()
    await session.refresh(job)
    return job


def _owns_current_attempt(current: Job, claimed: Job) -> bool:
    return (
        current.status == "running"
        and current.attempt_count == claimed.attempt_count
        and current.lease_owner == claimed.lease_owner
        and claimed.lease_owner is not None
    )


async def _attempt(session: AsyncSession, job_id: UUID, attempt_number: int) -> JobAttempt | None:
    if attempt_number == 0:
        return None
    attempt: JobAttempt | None = await session.scalar(
        select(JobAttempt)
        .where(
            JobAttempt.job_id == job_id,
            JobAttempt.attempt_number == attempt_number,
        )
        .with_for_update()
    )
    return attempt


async def _restore_domain_state(session: AsyncSession, job: Job) -> None:
    raw_import_id = job.input.get("import_id")
    if not isinstance(raw_import_id, str):
        return
    try:
        import_id = UUID(raw_import_id)
    except ValueError:
        return
    record = await session.get(ImportRecord, import_id, with_for_update=True)
    if record is None:
        return

    record.error = None
    if job.job_type == "import_local_file":
        record.status = "pending"
        return
    if job.job_type == "classify_document":
        record.status = "classifying"
        raw_version_id = job.input.get("document_version_id")
        if isinstance(raw_version_id, str):
            try:
                version_id = UUID(raw_version_id)
            except ValueError:
                return
            version = await session.get(DocumentVersion, version_id, with_for_update=True)
            if version is not None:
                transition_version(
                    session,
                    version,
                    "classifying",
                    "classification_retry_started",
                    actor="local_owner",
                )
                version.classification_error = None
        return
    if job.job_type != "parse_document":
        return

    record.status = "parsing"
    raw_version_id = job.input.get("document_version_id")
    if not isinstance(raw_version_id, str):
        return
    try:
        version_id = UUID(raw_version_id)
    except ValueError:
        return
    version = await session.get(DocumentVersion, version_id, with_for_update=True)
    if version is not None:
        transition_version(
            session,
            version,
            "parsing",
            "version_parse_retry_started",
            actor="local_owner",
        )
        version.parse_error = None


async def _dead_letter_exhausted_lease(session: AsyncSession, now: datetime) -> None:
    job = await session.scalar(
        select(Job)
        .where(
            Job.status == "running",
            Job.lease_expires_at < now,
            Job.attempt_count >= Job.max_attempts,
        )
        .order_by(Job.lease_expires_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if job is None:
        return

    error = {
        "code": "WorkerLeaseExpired",
        "message": "Final allowed worker attempt expired before completion",
    }
    attempt = await _attempt(session, job.id, job.attempt_count)
    if attempt is not None:
        attempt.status = "lease_expired"
        attempt.finished_at = now
        attempt.error = error
    job.status = "dead_letter"
    job.lease_owner = None
    job.lease_expires_at = None
    job.error = error
    await _mark_domain_failed(session, job, error)
    await session.commit()


async def _mark_domain_failed(session: AsyncSession, job: Job, error: dict[str, str]) -> None:
    raw_import_id = job.input.get("import_id")
    if not isinstance(raw_import_id, str):
        return
    try:
        import_id = UUID(raw_import_id)
    except ValueError:
        return
    record = await session.get(ImportRecord, import_id, with_for_update=True)
    if record is None:
        return
    record.error = error
    if job.job_type == "import_local_file":
        record.status = "failed"
        return
    if job.job_type == "classify_document":
        record.status = "failed_classification"
    elif job.job_type == "parse_document":
        record.status = "failed_parse"
    else:
        return
    raw_version_id = job.input.get("document_version_id")
    if not isinstance(raw_version_id, str):
        return
    try:
        version_id = UUID(raw_version_id)
    except ValueError:
        return
    version = await session.get(DocumentVersion, version_id, with_for_update=True)
    if version is not None:
        failed_state = (
            "failed_classification" if job.job_type == "classify_document" else "failed_parse"
        )
        transition_version(
            session,
            version,
            failed_state,
            "classification_failed"
            if job.job_type == "classify_document"
            else "version_parse_failed",
            reason=error["message"],
            details={"error_code": error["code"], "dead_letter": True},
        )
        if job.job_type == "classify_document":
            version.classification_error = error
        else:
            version.parse_error = error
