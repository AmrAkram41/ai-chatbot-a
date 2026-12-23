"""Dependency factories for settings, database sessions, AI providers, and services."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base import AIProvider
from app.ai.factory import create_ai_provider
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.services.chat_service import ChatService
from app.services.conversation_service import ConversationService


def get_app_settings() -> Settings:
    """Return the active application settings (overrideable in tests)."""
    return get_settings()


def get_ai_provider(settings: Settings = Depends(get_app_settings)) -> AIProvider:
    """Return the configured AI provider implementation (overrideable in tests)."""
    return create_ai_provider(settings)


def get_conversation_service(
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> ConversationService:
    """Provide a ConversationService bound to the request database session."""
    return ConversationService(session=session, settings=settings)


def get_chat_service(
    session: AsyncSession = Depends(get_db_session),
    ai_provider: AIProvider = Depends(get_ai_provider),
    settings: Settings = Depends(get_app_settings),
) -> ChatService:
    """Provide a ChatService bound to the request session and AI provider."""
    return ChatService(session=session, ai_provider=ai_provider, settings=settings)
