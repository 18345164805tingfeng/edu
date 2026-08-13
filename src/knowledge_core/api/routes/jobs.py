from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from knowledge_core.api.dependencies import SessionDep
from knowledge_core.api.schemas import (
    JobAttemptListResponse,
    JobAttemptResponse,
    JobListResponse,
    JobResponse,
    RetryJobRequest,
)
from knowledge_core.models.job import Job, JobAttempt
from knowledge_core.services.jobs import JobNotRetryableError, retry_dead_letter_job

router = APIRouter(prefix="/jobs")
JobStatus = Literal["pending", "running", "succeeded", "failed", "cancelled", "dead_letter"]


def _response(job: Job) -> JobResponse:
    return JobResponse(
        id=job.id,
        job_type=job.job_type,
        status=job.status,
        attempt_count=job.attempt_count,
        max_attempts=job.max_attempts,
        available_at=job.available_at,
        error=job.error,
    )


@router.get("", response_model=JobListResponse)
async def list_jobs_route(
    session: SessionDep,
    status_filter: Annotated[JobStatus | None, Query(alias="status")] = None,
    job_type: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> JobListResponse:
    statement = select(Job)
    if status_filter is not None:
        statement = statement.where(Job.status == status_filter)
    if job_type is not None:
        statement = statement.where(Job.job_type == job_type)
    jobs = await session.scalars(
        statement.order_by(Job.created_at.desc(), Job.id.desc()).limit(limit)
    )
    return JobListResponse(items=[_response(job) for job in jobs])


@router.get("/{job_id}", response_model=JobResponse)
async def get_job_route(
    job_id: UUID,
    session: SessionDep,
) -> JobResponse:
    job = await session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return _response(job)


@router.get("/{job_id}/attempts", response_model=JobAttemptListResponse)
async def list_job_attempts_route(
    job_id: UUID,
    session: SessionDep,
) -> JobAttemptListResponse:
    if await session.get(Job, job_id) is None:
        raise HTTPException(status_code=404, detail="Job not found")
    attempts = await session.scalars(
        select(JobAttempt)
        .where(JobAttempt.job_id == job_id)
        .order_by(JobAttempt.attempt_number.desc())
    )
    return JobAttemptListResponse(
        items=[
            JobAttemptResponse(
                id=attempt.id,
                attempt_number=attempt.attempt_number,
                status=attempt.status,
                worker_id=attempt.worker_id,
                started_at=attempt.started_at,
                finished_at=attempt.finished_at,
                error=attempt.error,
            )
            for attempt in attempts
        ]
    )


@router.post(
    "/{job_id}/retry",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_job_route(
    job_id: UUID,
    body: RetryJobRequest,
    session: SessionDep,
) -> JobResponse:
    try:
        job = await retry_dead_letter_job(session, job_id, body.additional_attempts)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except JobNotRetryableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _response(job)
