"""Tests for health and readiness endpoints."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session


@pytest.mark.asyncio
async def test_liveness_returns_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "ai-chatbot-api",
    }
    assert "X-Request-ID" in response.headers


@pytest.mark.asyncio
async def test_readiness_returns_ready_with_working_db(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {
            "database": "ok",
        },
    }


@pytest.mark.asyncio
async def test_readiness_returns_503_when_db_unavailable(app: FastAPI) -> None:
    broken_session = AsyncMock(spec=AsyncSession)
    broken_session.execute.side_effect = RuntimeError("Database connection lost")

    async def override_broken_session() -> AsyncGenerator[AsyncSession, None]:
        yield broken_session

    app.dependency_overrides[get_db_session] = override_broken_session

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {
            "database": "unavailable",
        },
    }


@pytest.mark.asyncio
async def test_unknown_route_uses_standard_error_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get("/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert "error" in body
    assert body["error"]["code"] == "NOT_FOUND"
    assert isinstance(body["error"]["message"], str)


@pytest.mark.asyncio
async def test_openapi_schema_loads(client: httpx.AsyncClient) -> None:
    response = await client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    paths = schema["paths"]
    assert "/health" in paths
    assert "/health/ready" in paths
    assert "/api/v1/conversations" in paths
    assert "/api/v1/conversations/{conversation_id}" in paths
    assert "/api/v1/chat" in paths
    assert "/api/v1/chat/{conversation_id}" in paths
