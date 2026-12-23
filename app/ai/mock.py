"""Deterministic mock AI provider for local development and automated tests."""

from __future__ import annotations


class MockAIProvider:
    """Returns deterministic replies without network access or API keys."""

    def __init__(self, *, model: str | None = None) -> None:
        self._model = (model or "").strip() or "mock-chatbot-v1"

    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def model_name(self) -> str:
        return self._model

    async def generate_reply(self, messages: list[dict[str, str]]) -> str:
        """Produce a repeatable response derived from the latest user message."""
        last_user_message = ""
        history_count = 0

        for item in messages:
            role = item.get("role")
            if role in {"user", "assistant"}:
                history_count += 1
            if role == "user":
                last_user_message = item.get("content", "").strip()

        if not last_user_message:
            return "[mock] Hello! Send me a message to start our conversation."

        return (
            f"[mock] You said: {last_user_message} "
            f"(turn context messages: {history_count})"
        )
