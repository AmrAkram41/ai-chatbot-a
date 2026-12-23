"""Service layer for managing conversations."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationAppError
from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository

DEFAULT_CONVERSATION_TITLE = "New conversation"


def normalize_conversation_title(title: str | None, max_length: int) -> str:
    """Normalize an explicit title or fall back to a safe default."""
    if title is None:
        return DEFAULT_CONVERSATION_TITLE
    cleaned = " ".join(title.split())
    if not cleaned:
        return DEFAULT_CONVERSATION_TITLE
    if len(cleaned) > max_length:
        raise ValidationAppError(
            code="VALIDATION_ERROR",
            message=f"Conversation title must not exceed {max_length} characters.",
            details=[
                {
                    "field": "body.title",
                    "message": f"Must be at most {max_length} characters.",
                }
            ],
        )
    return cleaned


class ConversationService:
    """Handles conversation CRUD operations and lifecycle rules."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._conversations = ConversationRepository(session)
        self._messages = MessageRepository(session)

    async def create_conversation(self, title: str | None = None) -> Conversation:
        """Create and persist a new conversation."""
        normalized_title = normalize_conversation_title(
            title,
            self._settings.max_conversation_title_chars,
        )
        conversation = self._conversations.add(title=normalized_title)
        await self._session.commit()
        await self._session.refresh(conversation)
        return conversation

    async def list_conversations(
        self,
        *,
        page: int,
        page_size: int,
    ) -> tuple[list[Conversation], int]:
        """Return paginated conversations ordered by `updated_at` descending."""
        return await self._conversations.list_paginated(page=page, page_size=page_size)

    async def get_conversation(
        self,
        conversation_id: uuid.UUID,
    ) -> tuple[Conversation, list[Message]]:
        """Retrieve a conversation and its non-system messages in chronological order."""
        conversation = await self._conversations.get_by_id(conversation_id)
        if conversation is None:
            raise NotFoundError(
                code="CONVERSATION_NOT_FOUND",
                message="Conversation not found.",
            )
        messages = await self._messages.list_by_conversation(
            conversation_id,
            include_system=False,
        )
        return conversation, messages

    async def rename_conversation(
        self,
        conversation_id: uuid.UUID,
        title: str,
    ) -> Conversation:
        """Rename an existing conversation."""
        cleaned = " ".join(title.split())
        if not cleaned:
            raise ValidationAppError(
                code="VALIDATION_ERROR",
                message="Conversation title must not be empty.",
                details=[{"field": "body.title", "message": "Title must not be empty."}],
            )
        if len(cleaned) > self._settings.max_conversation_title_chars:
            raise ValidationAppError(
                code="VALIDATION_ERROR",
                message=(
                    "Conversation title must not exceed "
                    f"{self._settings.max_conversation_title_chars} characters."
                ),
                details=[
                    {
                        "field": "body.title",
                        "message": (
                            f"Must be at most {self._settings.max_conversation_title_chars} "
                            "characters."
                        ),
                    }
                ],
            )

        conversation = await self._conversations.get_by_id(conversation_id)
        if conversation is None:
            raise NotFoundError(
                code="CONVERSATION_NOT_FOUND",
                message="Conversation not found.",
            )

        self._conversations.update_title(conversation, cleaned)
        await self._session.commit()
        await self._session.refresh(conversation)
        return conversation

    async def delete_conversation(self, conversation_id: uuid.UUID) -> None:
        """Delete a conversation and all associated messages."""
        conversation = await self._conversations.get_by_id(conversation_id)
        if conversation is None:
            raise NotFoundError(
                code="CONVERSATION_NOT_FOUND",
                message="Conversation not found.",
            )
        await self._conversations.delete(conversation)
        await self._session.commit()
