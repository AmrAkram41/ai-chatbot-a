"""Service layer orchestrating chat turns, context limits, and persistence."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base import AIProvider
from app.core.config import Settings
from app.core.errors import (
    AIProviderBadResponseError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.db.base import utc_now
from app.db.models.conversation import Conversation
from app.db.models.message import Message, MessageRole
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository
from app.services.conversation_service import normalize_conversation_title

logger = logging.getLogger(__name__)


def generate_title_from_message(message: str, max_length: int) -> str:
    """Derive a concise conversation title from the first user message."""
    collapsed = " ".join(message.split())
    if len(collapsed) <= max_length:
        return collapsed

    cutoff = max_length - 3
    truncated = collapsed[:cutoff].rstrip()
    last_space = truncated.rfind(" ")
    if last_space > cutoff // 2:
        truncated = truncated[:last_space].rstrip()
    return f"{truncated}..."


@dataclass(frozen=True, slots=True)
class ChatTurnResult:
    """Result returned after a successful chat turn."""

    conversation: Conversation
    user_message: Message
    assistant_message: Message
    model: str


class ChatService:
    """Coordinates validation, context building, AI calls, and atomic persistence."""

    def __init__(
        self,
        session: AsyncSession,
        ai_provider: AIProvider,
        settings: Settings,
    ) -> None:
        self._session = session
        self._ai_provider = ai_provider
        self._settings = settings
        self._conversations = ConversationRepository(session)
        self._messages = MessageRepository(session)

    def _validate_message(self, message: str) -> str:
        """Trim and validate message content against configured size limits."""
        cleaned = message.strip()
        if not cleaned:
            raise ValidationAppError(
                code="VALIDATION_ERROR",
                message="Message must not be empty.",
                details=[{"field": "body.message", "message": "Message must not be empty."}],
            )
        if len(cleaned) > self._settings.max_message_chars:
            raise ValidationAppError(
                code="VALIDATION_ERROR",
                message=f"Message must not exceed {self._settings.max_message_chars} characters.",
                details=[
                    {
                        "field": "body.message",
                        "message": (
                            f"Must be at most {self._settings.max_message_chars} characters."
                        ),
                    }
                ],
            )
        return cleaned

    def _resolve_system_prompt(self, requested_prompt: str | None) -> str:
        """Return the effective system prompt according to override policy."""
        if requested_prompt is not None:
            cleaned_prompt = requested_prompt.strip()
            if cleaned_prompt:
                if not self._settings.allow_system_prompt_override:
                    raise ForbiddenError(
                        code="SYSTEM_PROMPT_OVERRIDE_DISABLED",
                        message=(
                            "Custom system_prompt overrides are disabled on this server."
                        ),
                    )
                if len(cleaned_prompt) > self._settings.max_message_chars:
                    raise ValidationAppError(
                        code="VALIDATION_ERROR",
                        message=(
                            "system_prompt must not exceed "
                            f"{self._settings.max_message_chars} characters."
                        ),
                        details=[
                            {
                                "field": "body.system_prompt",
                                "message": (
                                    f"Must be at most {self._settings.max_message_chars} "
                                    "characters."
                                ),
                            }
                        ],
                    )
                return cleaned_prompt
        return self._settings.system_prompt.strip()

    def _build_provider_messages(
        self,
        *,
        system_prompt: str,
        history: list[Message],
        user_content: str,
    ) -> list[dict[str, str]]:
        """Assemble system prompt, bounded recent history, and new user message."""
        payload: list[dict[str, str]] = []
        if system_prompt:
            payload.append({"role": MessageRole.SYSTEM.value, "content": system_prompt})
        for msg in history:
            payload.append({"role": msg.role, "content": msg.content})
        payload.append({"role": MessageRole.USER.value, "content": user_content})
        return payload

    async def _call_provider(self, context_messages: list[dict[str, str]]) -> str:
        """Invoke the configured AI provider and ensure a non-empty reply."""
        reply = await self._ai_provider.generate_reply(context_messages)
        if not isinstance(reply, str) or not reply.strip():
            logger.warning(
                "AI provider returned an empty reply",
                extra={"provider": self._ai_provider.provider_name},
            )
            raise AIProviderBadResponseError()
        return reply.strip()

    async def _execute_turn(
        self,
        *,
        conversation: Conversation | None,
        new_conversation_title: str | None,
        message: str,
        system_prompt: str | None,
    ) -> ChatTurnResult:
        """Run a full chat turn, persisting database state only after provider success.

        If the AI provider fails or times out, no orphan user message, fabricated
        assistant response, or empty new conversation is written to the database.
        """
        cleaned_message = self._validate_message(message)
        effective_system_prompt = self._resolve_system_prompt(system_prompt)

        history: list[Message] = []
        if conversation is not None:
            prior_limit = max(self._settings.max_context_messages - 1, 0)
            history = await self._messages.list_recent_for_context(
                conversation.id,
                limit=prior_limit,
            )

        context_messages = self._build_provider_messages(
            system_prompt=effective_system_prompt,
            history=history,
            user_content=cleaned_message,
        )

        user_timestamp = utc_now()
        assistant_reply = await self._call_provider(context_messages)
        assistant_timestamp = utc_now()
        if assistant_timestamp <= user_timestamp:
            # Preserve strict chronological order even with ultra-fast mock replies.
            assistant_timestamp = user_timestamp + timedelta(microseconds=1)

        if conversation is None:
            resolved_title = (
                normalize_conversation_title(
                    new_conversation_title,
                    self._settings.max_conversation_title_chars,
                )
                if new_conversation_title and new_conversation_title.strip()
                else generate_title_from_message(
                    cleaned_message,
                    self._settings.max_conversation_title_chars,
                )
            )
            conversation = self._conversations.add(
                title=resolved_title,
                timestamp=user_timestamp,
            )
            await self._session.flush()

        user_message = self._messages.add(
            conversation_id=conversation.id,
            role=MessageRole.USER,
            content=cleaned_message,
            created_at=user_timestamp,
        )
        assistant_message = self._messages.add(
            conversation_id=conversation.id,
            role=MessageRole.ASSISTANT,
            content=assistant_reply,
            provider=self._ai_provider.provider_name,
            model=self._ai_provider.model_name,
            created_at=assistant_timestamp,
        )
        self._conversations.touch(conversation, timestamp=assistant_timestamp)

        await self._session.commit()
        await self._session.refresh(conversation)
        await self._session.refresh(user_message)
        await self._session.refresh(assistant_message)

        return ChatTurnResult(
            conversation=conversation,
            user_message=user_message,
            assistant_message=assistant_message,
            model=self._ai_provider.model_name,
        )

    async def send_message(
        self,
        *,
        conversation_id: uuid.UUID,
        message: str,
        system_prompt: str | None = None,
    ) -> ChatTurnResult:
        """Send a user message inside an existing conversation."""
        conversation = await self._conversations.get_by_id(conversation_id)
        if conversation is None:
            raise NotFoundError(
                code="CONVERSATION_NOT_FOUND",
                message="Conversation not found.",
            )
        return await self._execute_turn(
            conversation=conversation,
            new_conversation_title=None,
            message=message,
            system_prompt=system_prompt,
        )

    async def create_and_send_message(
        self,
        *,
        message: str,
        title: str | None = None,
        system_prompt: str | None = None,
    ) -> ChatTurnResult:
        """Create a new conversation and send its first message atomically."""
        return await self._execute_turn(
            conversation=None,
            new_conversation_title=title,
            message=message,
            system_prompt=system_prompt,
        )
