"""Top-level API router factory mounting health and versioned routes."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import health
from app.api.v1.router import api_v1_router


def build_api_router(api_v1_prefix: str = "/api/v1") -> APIRouter:
    """Construct the root router with health checks and versioned API routes."""
    root_router = APIRouter()
    root_router.include_router(health.router)
    root_router.include_router(api_v1_router, prefix=api_v1_prefix)
    return root_router
