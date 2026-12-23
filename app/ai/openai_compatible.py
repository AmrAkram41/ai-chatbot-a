"""OpenAI-compatible chat completions provider powered by HTTPX."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.errors import (
    AIProviderAuthError,
    AIProviderBadResponseError,
    AIProviderNotConfiguredError,
    AIProviderRateLimitError,
    AIProviderTimeoutError,
    AIProviderUnavailableError,
)

logger = logging.getLogger(__name__)


class OpenAICompatibleProvider:
    """Calls any OpenAI-compatible `/chat/completions` REST endpoint."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None,
        model: str,
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.strip().rstrip("/")
        self._api_key = (api_key or "").strip()
        self._model = model.strip()
        self._timeout_seconds = timeout_seconds
        self._http_client = http_client

    @property
    def provider_name(self) -> str:
        return "openai_compatible"

    @property
    def model_name(self) -> str:
        return self._model

    def _validate_configuration(self) -> None:
        """Fail lazily on request when credentials or required settings are missing."""
        missing: list[str] = []
        if not self._base_url:
            missing.append("AI_BASE_URL")
        if not self._api_key:
            missing.append("AI_API_KEY")
        if not self._model:
            missing.append("AI_MODEL")

        if missing:
            logger.warning(
                "AI provider call rejected due to missing configuration",
                extra={"provider": self.provider_name, "missing_fields": missing},
            )
            raise AIProviderNotConfiguredError(
                f"AI provider is not configured. Missing: {', '.join(missing)}."
            )

    def _map_http_status_error(self, status_code: int) -> Exception:
        """Map an upstream HTTP error status to a safe application error."""
        if status_code in {401, 403}:
            logger.warning(
                "AI provider authentication failed",
                extra={"provider": self.provider_name, "upstream_status": status_code},
            )
            return AIProviderAuthError()

        if status_code == 429:
            logger.warning(
                "AI provider rate limit reached",
                extra={"provider": self.provider_name, "upstream_status": status_code},
            )
            return AIProviderRateLimitError()

        if 500 <= status_code <= 599:
            logger.warning(
                "AI provider upstream server error",
                extra={"provider": self.provider_name, "upstream_status": status_code},
            )
            return AIProviderUnavailableError()

        logger.warning(
            "AI provider returned unexpected HTTP status",
            extra={"provider": self.provider_name, "upstream_status": status_code},
        )
        return AIProviderBadResponseError()

    def _extract_reply(self, payload: Any) -> str:
        """Validate the OpenAI-compatible JSON payload and extract assistant content."""
        if not isinstance(payload, dict):
            logger.warning(
                "AI provider returned non-object JSON payload",
                extra={"provider": self.provider_name},
            )
            raise AIProviderBadResponseError()

        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            logger.warning(
                "AI provider response missing choices",
                extra={"provider": self.provider_name},
            )
            raise AIProviderBadResponseError()

        first_choice = choices[0]
        if not isinstance(first_choice, dict):
            raise AIProviderBadResponseError()

        message = first_choice.get("message")
        if not isinstance(message, dict):
            raise AIProviderBadResponseError()

        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            logger.warning(
                "AI provider returned empty message content",
                extra={"provider": self.provider_name},
            )
            raise AIProviderBadResponseError()

        return content.strip()

    async def generate_reply(self, messages: list[dict[str, str]]) -> str:
        """Send chat completion request to the configured upstream endpoint."""
        self._validate_configuration()

        endpoint = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        body: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
        }
        timeout = httpx.Timeout(self._timeout_seconds)

        try:
            if self._http_client is not None:
                response = await self._http_client.post(
                    endpoint,
                    headers=headers,
                    json=body,
                    timeout=timeout,
                )
            else:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.post(endpoint, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            logger.warning(
                "AI provider request timed out",
                extra={"provider": self.provider_name, "timeout_seconds": self._timeout_seconds},
            )
            raise AIProviderTimeoutError() from exc
        except httpx.RequestError as exc:
            logger.warning(
                "AI provider network error",
                extra={"provider": self.provider_name, "error_type": type(exc).__name__},
            )
            raise AIProviderUnavailableError() from exc

        if not (200 <= response.status_code < 300):
            raise self._map_http_status_error(response.status_code)

        try:
            payload = response.json()
        except ValueError as exc:
            logger.warning(
                "AI provider returned invalid JSON",
                extra={"provider": self.provider_name},
            )
            raise AIProviderBadResponseError() from exc

        return self._extract_reply(payload)
