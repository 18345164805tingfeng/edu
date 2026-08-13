from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from knowledge_core.services.readiness import check_dependencies

router = APIRouter()


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, bool]


@router.get("/health", response_model=HealthResponse, operation_id="getHealth")
async def get_health() -> HealthResponse:
    return HealthResponse()


@router.get("/readiness", response_model=ReadinessResponse, operation_id="getReadiness")
async def get_readiness(response: Response) -> ReadinessResponse:
    checks = await check_dependencies()
    ready = all(checks.values())
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="ready" if ready else "not_ready", checks=checks)
