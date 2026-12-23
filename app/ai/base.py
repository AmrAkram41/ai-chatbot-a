"""Provider-agnostic interface for AI chat completion backends."""

from __future__ import annotations

from typing import Protocol


class AIProvider(Protocol):
    """Contract implemented by all AI chat completion providers."""

    @property
    def provider_name(self) -> str:
        """Return the short provider identifier (e.g. `mock`, `openai_compatible`)."""
        ...

    @property
    def model_name(self) -> str:
        """Return the configured model identifier."""
        ...

    async def generate_reply(self, messages: list[dict[str, str]]) -> str:
        """Generate an assistant reply from an ordered list of chat messages.

        Each item in `messages` contains `role` (`system`, `user`, or `assistant`)
        and `content`.
        """
        ...
