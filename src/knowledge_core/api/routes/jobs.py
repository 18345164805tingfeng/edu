from uuid import UUID

from fastapi import APIRouter, HTTPException

from knowledge_core.api.dependencies import SessionDep
from knowledge_core.api.schemas import JobResponse
from knowledge_core.models.job import Job

router = APIRouter(prefix="/jobs")


@router.get("/{job_id}", response_model=JobResponse)
async def get_job_route(
    job_id: UUID,
    session: SessionDep,
) -> JobResponse:
    job = await session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobResponse(
        id=job.id,
        job_type=job.job_type,
        status=job.status,
        attempt_count=job.attempt_count,
        max_attempts=job.max_attempts,
        available_at=job.available_at,
        error=job.error,
    )
