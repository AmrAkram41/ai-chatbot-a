"""Repository for conversation persistence operations."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utc_now
from app.db.models.conversation import Conversation


class ConversationRepository:
    """Encapsulates SQLAlchemy queries for `Conversation` records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(
        self,
        *,
        title: str,
        timestamp: datetime | None = None,
    ) -> Conversation:
        """Stage a new conversation in the current session without committing."""
        now = timestamp or utc_now()
        conversation = Conversation(
            id=uuid.uuid4(),
            title=title,
            created_at=now,
            updated_at=now,
        )
        self._session.add(conversation)
        return conversation

    async def get_by_id(self, conversation_id: uuid.UUID) -> Conversation | None:
        """Fetch a single conversation by UUID."""
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_paginated(
        self,
        *,
        page: int,
        page_size: int,
    ) -> tuple[list[Conversation], int]:
        """Return a page of conversations ordered by `updated_at` descending."""
        count_stmt = select(func.count()).select_from(Conversation)
        total = int((await self._session.execute(count_stmt)).scalar_one())

        offset = (page - 1) * page_size
        items_stmt = (
            select(Conversation)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = list((await self._session.execute(items_stmt)).scalars().all())
        return items, total

    def update_title(self, conversation: Conversation, title: str) -> Conversation:
        """Update a conversation's title and `updated_at` timestamp."""
        conversation.title = title
        conversation.updated_at = utc_now()
        return conversation

    def touch(self, conversation: Conversation, timestamp: datetime | None = None) -> None:
        """Update a conversation's `updated_at` timestamp."""
        conversation.updated_at = timestamp or utc_now()

    async def delete(self, conversation: Conversation) -> None:
        """Delete a conversation and cascade-delete its messages."""
        await self._session.delete(conversation)
