"""Tests for conversation CRUD, pagination, cascade deletion, and validation."""

from __future__ import annotations

import uuid

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models.message import Message, MessageRole


@pytest.mark.asyncio
async def test_create_conversation_with_and_without_title(client: httpx.AsyncClient) -> None:
    titled = await client.post("/api/v1/conversations", json={"title": "  My   Project Chat  "})
    assert titled.status_code == 201
    titled_body = titled.json()
    uuid.UUID(titled_body["id"])
    assert titled_body["title"] == "My Project Chat"
    assert titled_body["created_at"].endswith("Z")
    assert titled_body["updated_at"].endswith("Z")

    untitled = await client.post("/api/v1/conversations", json={})
    assert untitled.status_code == 201
    assert untitled.json()["title"] == "New conversation"


@pytest.mark.asyncio
async def test_list_conversations_pagination_and_ordering(client: httpx.AsyncClient) -> None:
    created_ids: list[str] = []
    for index in range(5):
        resp = await client.post("/api/v1/conversations", json={"title": f"Chat {index}"})
        assert resp.status_code == 201
        created_ids.append(resp.json()["id"])

    page_1 = await client.get("/api/v1/conversations?page=1&page_size=2")
    assert page_1.status_code == 200
    body_1 = page_1.json()
    assert body_1["page"] == 1
    assert body_1["page_size"] == 2
    assert body_1["total"] == 5
    assert len(body_1["items"]) == 2

    page_3 = await client.get("/api/v1/conversations?page=3&page_size=2")
    assert page_3.status_code == 200
    body_3 = page_3.json()
    assert len(body_3["items"]) == 1

    # Most recently updated/created conversations appear first.
    all_items = (await client.get("/api/v1/conversations?page=1&page_size=10")).json()["items"]
    assert all_items[0]["id"] == created_ids[-1]
    assert all_items[-1]["id"] == created_ids[0]


@pytest.mark.asyncio
async def test_get_conversation_returns_messages_and_hides_system_role(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    created = await client.post("/api/v1/conversations", json={"title": "History Test"})
    conversation_id = created.json()["id"]

    # Insert an internal system message directly to verify it is excluded from API responses.
    async with session_factory() as session:
        session.add(
            Message(
                id=uuid.uuid4(),
                conversation_id=uuid.UUID(conversation_id),
                role=MessageRole.SYSTEM.value,
                content="Secret internal instruction",
            )
        )
        await session.commit()

    chat_resp = await client.post(
        f"/api/v1/chat/{conversation_id}",
        json={"message": "First question"},
    )
    assert chat_resp.status_code == 200

    detail = await client.get(f"/api/v1/conversations/{conversation_id}")
    assert detail.status_code == 200
    messages = detail.json()["messages"]
    assert [msg["role"] for msg in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "First question"
    assert all("Secret internal instruction" not in msg["content"] for msg in messages)


@pytest.mark.asyncio
async def test_rename_conversation(client: httpx.AsyncClient) -> None:
    created = await client.post("/api/v1/conversations", json={"title": "Old Title"})
    conversation_id = created.json()["id"]

    renamed = await client.patch(
        f"/api/v1/conversations/{conversation_id}",
        json={"title": "  New   Title  "},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "New Title"

    fetched = await client.get(f"/api/v1/conversations/{conversation_id}")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "New Title"


@pytest.mark.asyncio
async def test_delete_conversation_cascades_messages(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    created = await client.post("/api/v1/conversations", json={"title": "To Delete"})
    conversation_id = created.json()["id"]

    chat_resp = await client.post(
        f"/api/v1/chat/{conversation_id}",
        json={"message": "Remember me"},
    )
    assert chat_resp.status_code == 200

    deleted = await client.delete(f"/api/v1/conversations/{conversation_id}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    missing = await client.get(f"/api/v1/conversations/{conversation_id}")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"

    async with session_factory() as session:
        count = (
            await session.execute(
                select(func.count())
                .select_from(Message)
                .where(Message.conversation_id == uuid.UUID(conversation_id))
            )
        ).scalar_one()
        assert count == 0


@pytest.mark.asyncio
async def test_unknown_conversation_returns_404(client: httpx.AsyncClient) -> None:
    unknown_id = str(uuid.uuid4())

    assert (await client.get(f"/api/v1/conversations/{unknown_id}")).status_code == 404
    assert (
        await client.patch(f"/api/v1/conversations/{unknown_id}", json={"title": "Valid"})
    ).status_code == 404
    assert (await client.delete(f"/api/v1/conversations/{unknown_id}")).status_code == 404


@pytest.mark.asyncio
async def test_invalid_title_and_pagination_return_422(client: httpx.AsyncClient) -> None:
    created = await client.post("/api/v1/conversations", json={"title": "Valid"})
    conversation_id = created.json()["id"]

    empty_patch = await client.patch(
        f"/api/v1/conversations/{conversation_id}",
        json={"title": "   "},
    )
    assert empty_patch.status_code == 422
    assert empty_patch.json()["error"]["code"] == "VALIDATION_ERROR"

    oversized_patch = await client.patch(
        f"/api/v1/conversations/{conversation_id}",
        json={"title": "x" * 100},
    )
    assert oversized_patch.status_code == 422
    assert oversized_patch.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_pagination = await client.get("/api/v1/conversations?page=0&page_size=200")
    assert bad_pagination.status_code == 422
    assert bad_pagination.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_uuid = await client.get("/api/v1/conversations/not-a-uuid")
    assert bad_uuid.status_code == 422
    assert bad_uuid.json()["error"]["code"] == "VALIDATION_ERROR"
