"""Schemas for health and readiness endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Response returned by the liveness endpoint."""

    status: Literal["ok"] = Field(default="ok", examples=["ok"])
    service: str = Field(default="ai-chatbot-api", examples=["ai-chatbot-api"])


class ReadinessChecks(BaseModel):
    """Dependency readiness status flags."""

    database: Literal["ok", "unavailable"] = Field(..., examples=["ok"])


class ReadinessResponse(BaseModel):
    """Response returned by the readiness endpoint."""

    status: Literal["ready", "not_ready"] = Field(..., examples=["ready"])
    checks: ReadinessChecks
