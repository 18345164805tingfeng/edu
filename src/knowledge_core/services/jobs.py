from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from knowledge_core.models.job import Job


async def claim_next_job(
    session: AsyncSession,
    worker_id: str,
    lease_seconds: int,
) -> Job | None:
    now = datetime.now(UTC)
    claimable = or_(
        and_(Job.status == "pending", Job.available_at <= now),
        and_(Job.status == "running", Job.lease_expires_at < now),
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

    job.status = "running"
    job.lease_owner = worker_id
    job.lease_expires_at = now + timedelta(seconds=lease_seconds)
    job.attempt_count += 1
    job.error = None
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
    retry = current.attempt_count < current.max_attempts
    current.status = "pending" if retry else "dead_letter"
    current.available_at = datetime.now(UTC) + timedelta(seconds=5)
    current.lease_owner = None
    current.lease_expires_at = None
    current.error = {"code": error_code, "message": message}
    await session.commit()


async def mark_job_succeeded(session: AsyncSession, job_id: UUID) -> None:
    current = await session.get(Job, job_id, with_for_update=True)
    if current is None:
        return
    current.status = "succeeded"
    current.lease_owner = None
    current.lease_expires_at = None
    current.error = None
    await session.commit()
