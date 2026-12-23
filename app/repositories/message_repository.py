"""Repository for message persistence operations."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utc_now
from app.db.models.message import Message, MessageRole


class MessageRepository:
    """Encapsulates SQLAlchemy queries for `Message` records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(
        self,
        *,
        conversation_id: uuid.UUID,
        role: MessageRole,
        content: str,
        provider: str | None = None,
        model: str | None = None,
        created_at: datetime | None = None,
    ) -> Message:
        """Stage a new message in the current session without committing."""
        message = Message(
            id=uuid.uuid4(),
            conversation_id=conversation_id,
            role=role.value,
            content=content,
            provider=provider,
            model=model,
            created_at=created_at or utc_now(),
        )
        self._session.add(message)
        return message

    async def list_by_conversation(
        self,
        conversation_id: uuid.UUID,
        *,
        include_system: bool = False,
    ) -> list[Message]:
        """List all messages for a conversation in chronological order."""
        stmt = select(Message).where(Message.conversation_id == conversation_id)
        if not include_system:
            stmt = stmt.where(Message.role != MessageRole.SYSTEM.value)
        stmt = stmt.order_by(Message.created_at.asc(), Message.id.asc())
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_recent_for_context(
        self,
        conversation_id: uuid.UUID,
        *,
        limit: int,
    ) -> list[Message]:
        """Return the most recent non-system messages in chronological order."""
        if limit <= 0:
            return []

        stmt = (
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.role != MessageRole.SYSTEM.value,
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        recent_desc = list(result.scalars().all())
        recent_desc.reverse()
        return recent_desc
