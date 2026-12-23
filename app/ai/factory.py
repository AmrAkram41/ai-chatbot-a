"""Factory for selecting the configured AI provider implementation."""

from __future__ import annotations

from app.ai.base import AIProvider
from app.ai.mock import MockAIProvider
from app.ai.openai_compatible import OpenAICompatibleProvider
from app.core.config import Settings
from app.core.errors import AIProviderNotConfiguredError


def create_ai_provider(settings: Settings) -> AIProvider:
    """Instantiate an AI provider matching `settings.ai_provider`."""
    provider_name = settings.ai_provider.strip().lower()

    if provider_name == "mock":
        return MockAIProvider(model=settings.ai_model or None)

    if provider_name == "openai_compatible":
        api_key = settings.ai_api_key.get_secret_value() if settings.ai_api_key else None
        return OpenAICompatibleProvider(
            base_url=settings.ai_base_url,
            api_key=api_key,
            model=settings.ai_model,
            timeout_seconds=settings.ai_timeout_seconds,
        )

    raise AIProviderNotConfiguredError(f"Unsupported AI provider configured: {provider_name}.")
