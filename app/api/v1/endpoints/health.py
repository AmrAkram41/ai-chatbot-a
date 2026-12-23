"""Health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import check_database_connectivity, get_db_session
from app.schemas.health import HealthResponse, ReadinessChecks, ReadinessResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Service liveness check",
    description="Returns basic liveness status without exposing configuration or secrets.",
)
async def liveness_check() -> HealthResponse:
    """Confirm that the API process is alive and responding."""
    return HealthResponse(status="ok", service="ai-chatbot-api")


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    status_code=status.HTTP_200_OK,
    summary="Service readiness check",
    description=(
        "Verifies database connectivity. Returns 503 if the database is unavailable. "
        "AI provider credentials are intentionally not checked here so the service can "
        "report readiness independently of upstream provider availability."
    ),
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "One or more required dependencies are unavailable.",
        }
    },
)
async def readiness_check(
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ReadinessResponse:
    """Confirm that required dependencies (database) are reachable."""
    db_ok = await check_database_connectivity(session)
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="not_ready",
            checks=ReadinessChecks(database="unavailable"),
        )
    return ReadinessResponse(
        status="ready",
        checks=ReadinessChecks(database="ok"),
    )
