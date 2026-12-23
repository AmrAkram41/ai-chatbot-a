"""Tests for chat endpoints, context ordering, provider errors, and OpenAI adapter."""

from __future__ import annotations

import json
import uuid

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.openai_compatible import OpenAICompatibleProvider
from app.core.config import Settings
from app.core.errors import (
    AIProviderAuthError,
    AIProviderBadResponseError,
    AIProviderNotConfiguredError,
    AIProviderRateLimitError,
    AIProviderTimeoutError,
    AIProviderUnavailableError,
)
from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.dependencies.providers import get_ai_provider, get_app_settings
from tests.conftest import RecordingAIProvider


@pytest.mark.asyncio
async def test_chat_with_mock_provider_persists_both_messages(client: httpx.AsyncClient) -> None:
    created = await client.post("/api/v1/conversations", json={"title": "Mock Chat"})
    conversation_id = created.json()["id"]

    response = await client.post(
        f"/api/v1/chat/{conversation_id}",
        json={"message": "  Explain what an API is  "},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["conversation_id"] == conversation_id
    assert body["user_message"]["role"] == "user"
    assert body["user_message"]["content"] == "Explain what an API is"
    assert body["assistant_message"]["role"] == "assistant"
    assert "[mock]" in body["assistant_message"]["content"]
    assert body["assistant_message"]["provider"] == "mock"
    assert body["assistant_message"]["model"] == "mock-test-v1"
    assert body["model"] == "mock-test-v1"

    detail = await client.get(f"/api/v1/conversations/{conversation_id}")
    assert detail.status_code == 200
    messages = detail.json()["messages"]
    assert len(messages) == 2
    assert [msg["role"] for msg in messages] == ["user", "assistant"]


@pytest.mark.asyncio
async def test_create_and_chat_endpoint_generates_title_and_persists(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post(
        "/api/v1/chat",
        json={"message": "Hello from the combined endpoint"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["conversation_id"] == body["conversation"]["id"]
    assert body["conversation"]["title"] == "Hello from the combined endpoint"
    assert body["user_message"]["content"] == "Hello from the combined endpoint"
    assert body["assistant_message"]["role"] == "assistant"


@pytest.mark.asyncio
async def test_chat_passes_chronological_bounded_context(
    app: FastAPI,
    client: httpx.AsyncClient,
    test_settings: Settings,
) -> None:
    recorder = RecordingAIProvider(reply="ok", model="recorder-v1")
    app.dependency_overrides[get_ai_provider] = lambda: recorder

    created = await client.post("/api/v1/conversations", json={"title": "Context Test"})
    conversation_id = created.json()["id"]

    # max_context_messages is 6 in test_settings, so after 4 full turns (8 stored messages),
    # the 5th turn must send: system + 5 most recent history messages + current user message.
    for turn in range(1, 6):
        resp = await client.post(
            f"/api/v1/chat/{conversation_id}",
            json={"message": f"User turn {turn}"},
        )
        assert resp.status_code == 200

    first_call = recorder.calls[0]
    assert first_call == [
        {"role": "system", "content": test_settings.system_prompt},
        {"role": "user", "content": "User turn 1"},
    ]

    last_call = recorder.calls[-1]
    assert last_call[0] == {"role": "system", "content": test_settings.system_prompt}
    # 1 system + 6 non-system (5 prior + 1 new user) = 7 entries
    assert len(last_call) == 1 + test_settings.max_context_messages
    assert last_call[-1] == {"role": "user", "content": "User turn 5"}
    # Confirm chronological order of retained history messages.
    history_contents = [msg["content"] for msg in last_call[1:]]
    assert history_contents[-1] == "User turn 5"
    assert "User turn 1" not in history_contents
    assert history_contents[-2] == "ok"


@pytest.mark.asyncio
async def test_chat_unknown_conversation_returns_404(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"/api/v1/chat/{uuid.uuid4()}",
        json={"message": "Hello"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"


@pytest.mark.asyncio
async def test_chat_validation_empty_and_oversized_messages(client: httpx.AsyncClient) -> None:
    created = await client.post("/api/v1/conversations", json={"title": "Validation"})
    conversation_id = created.json()["id"]

    empty = await client.post(f"/api/v1/chat/{conversation_id}", json={"message": "   "})
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "VALIDATION_ERROR"

    oversized = await client.post(f"/api/v1/chat/{conversation_id}", json={"message": "a" * 501})
    assert oversized.status_code == 422
    assert oversized.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_system_prompt_override_disabled_by_default_and_allowed_when_enabled(
    app: FastAPI,
    client: httpx.AsyncClient,
    test_settings: Settings,
) -> None:
    created = await client.post("/api/v1/conversations", json={"title": "Prompt Policy"})
    conversation_id = created.json()["id"]

    denied = await client.post(
        f"/api/v1/chat/{conversation_id}",
        json={"message": "Hi", "system_prompt": "Be a pirate."},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "SYSTEM_PROMPT_OVERRIDE_DISABLED"

    recorder = RecordingAIProvider()
    override_settings = test_settings.model_copy(update={"allow_system_prompt_override": True})
    app.dependency_overrides[get_app_settings] = lambda: override_settings
    app.dependency_overrides[get_ai_provider] = lambda: recorder

    allowed = await client.post(
        f"/api/v1/chat/{conversation_id}",
        json={"message": "Hi", "system_prompt": "Be a pirate."},
    )
    assert allowed.status_code == 200
    assert recorder.calls[0][0] == {"role": "system", "content": "Be a pirate."}


@pytest.mark.asyncio
async def test_provider_failure_maps_error_and_leaves_no_orphan_records(
    app: FastAPI,
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    created = await client.post("/api/v1/conversations", json={"title": "Failure Test"})
    conversation_id = created.json()["id"]

    recorder = RecordingAIProvider()
    recorder.error = AIProviderNotConfiguredError("AI provider is not configured.")
    app.dependency_overrides[get_ai_provider] = lambda: recorder

    resp_503 = await client.post(f"/api/v1/chat/{conversation_id}", json={"message": "Hello"})
    assert resp_503.status_code == 503
    assert resp_503.json()["error"]["code"] == "AI_PROVIDER_NOT_CONFIGURED"

    recorder.error = AIProviderTimeoutError()
    resp_504 = await client.post(f"/api/v1/chat/{conversation_id}", json={"message": "Hello"})
    assert resp_504.status_code == 504
    assert resp_504.json()["error"]["code"] == "AI_PROVIDER_TIMEOUT"

    recorder.error = AIProviderBadResponseError()
    resp_502 = await client.post(f"/api/v1/chat/{conversation_id}", json={"message": "Hello"})
    assert resp_502.status_code == 502
    assert resp_502.json()["error"]["code"] == "AI_PROVIDER_BAD_RESPONSE"

    # Also verify POST /api/v1/chat creates no orphan conversation on failure.
    failed_create = await client.post("/api/v1/chat", json={"message": "Should not persist"})
    assert failed_create.status_code == 502

    async with session_factory() as session:
        msg_count = (await session.execute(select(func.count()).select_from(Message))).scalar_one()
        conv_count = (
            await session.execute(select(func.count()).select_from(Conversation))
        ).scalar_one()
        assert msg_count == 0
        assert conv_count == 1


@pytest.mark.asyncio
async def test_openai_compatible_provider_missing_credentials() -> None:
    provider = OpenAICompatibleProvider(
        base_url="https://api.example.com/v1",
        api_key=None,
        model="",
    )
    with pytest.raises(AIProviderNotConfiguredError):
        await provider.generate_reply([{"role": "user", "content": "Hello"}])


@pytest.mark.asyncio
async def test_openai_compatible_provider_success_and_payload() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": "Hello from upstream"}}]
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        provider = OpenAICompatibleProvider(
            base_url="https://api.example.com/v1/",
            api_key="test-key",
            model="example-model",
            timeout_seconds=10.0,
            http_client=http_client,
        )
        reply = await provider.generate_reply([{"role": "user", "content": "Hi"}])

    assert reply == "Hello from upstream"
    assert captured["url"] == "https://api.example.com/v1/chat/completions"
    assert captured["auth"] == "Bearer test-key"
    assert captured["body"] == {
        "model": "example-model",
        "messages": [{"role": "user", "content": "Hi"}],
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "expected_exc"),
    [
        (401, AIProviderAuthError),
        (403, AIProviderAuthError),
        (429, AIProviderRateLimitError),
        (500, AIProviderUnavailableError),
        (503, AIProviderUnavailableError),
        (400, AIProviderBadResponseError),
    ],
)
async def test_openai_compatible_provider_http_error_mapping(
    status_code: int,
    expected_exc: type[Exception],
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json={"error": "upstream failure detail"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        provider = OpenAICompatibleProvider(
            base_url="https://api.example.com/v1",
            api_key="test-key",
            model="example-model",
            http_client=http_client,
        )
        with pytest.raises(expected_exc):
            await provider.generate_reply([{"role": "user", "content": "Hi"}])


@pytest.mark.asyncio
async def test_openai_compatible_provider_timeout_network_and_malformed_json() -> None:
    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as http_client:
        provider = OpenAICompatibleProvider(
            base_url="https://api.example.com/v1",
            api_key="test-key",
            model="example-model",
            http_client=http_client,
        )
        with pytest.raises(AIProviderTimeoutError):
            await provider.generate_reply([{"role": "user", "content": "Hi"}])

    def connect_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    async with httpx.AsyncClient(transport=httpx.MockTransport(connect_handler)) as http_client:
        provider = OpenAICompatibleProvider(
            base_url="https://api.example.com/v1",
            api_key="test-key",
            model="example-model",
            http_client=http_client,
        )
        with pytest.raises(AIProviderUnavailableError):
            await provider.generate_reply([{"role": "user", "content": "Hi"}])

    def invalid_json_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(invalid_json_handler),
    ) as http_client:
        provider = OpenAICompatibleProvider(
            base_url="https://api.example.com/v1",
            api_key="test-key",
            model="example-model",
            http_client=http_client,
        )
        with pytest.raises(AIProviderBadResponseError):
            await provider.generate_reply([{"role": "user", "content": "Hi"}])

    def empty_content_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": "   "}}]},
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(empty_content_handler),
    ) as http_client:
        provider = OpenAICompatibleProvider(
            base_url="https://api.example.com/v1",
            api_key="test-key",
            model="example-model",
            http_client=http_client,
        )
        with pytest.raises(AIProviderBadResponseError):
            await provider.generate_reply([{"role": "user", "content": "Hi"}])
