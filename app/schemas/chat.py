"""Schemas for chat endpoints."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field, field_validator

from app.schemas.conversation import ConversationResponse, MessageResponse


class ChatRequest(BaseModel):
    """Request body for sending a message inside an existing conversation."""

    message: str = Field(
        ...,
        min_length=1,
        description="Non-empty user message to send to the AI assistant.",
        examples=["Explain what a REST API is in two sentences."],
    )
    system_prompt: str | None = Field(
        default=None,
        description=(
            "Optional system prompt override. Disabled by default unless "
            "ALLOW_SYSTEM_PROMPT_OVERRIDE=true."
        ),
    )

    @field_validator("message")
    @classmethod
    def trim_and_validate_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message must not be empty.")
        return cleaned


class CreateAndChatRequest(BaseModel):
    """Request body for creating a conversation and sending its first message."""

    message: str = Field(
        ...,
        min_length=1,
        description="Non-empty initial user message.",
        examples=["Hello! What can you help me with?"],
    )
    title: str | None = Field(
        default=None,
        description="Optional title. Generated from the first message when omitted.",
        examples=["Getting Started"],
    )
    system_prompt: str | None = Field(
        default=None,
        description=(
            "Optional system prompt override. Disabled by default unless "
            "ALLOW_SYSTEM_PROMPT_OVERRIDE=true."
        ),
    )

    @field_validator("message")
    @classmethod
    def trim_and_validate_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message must not be empty.")
        return cleaned

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return " ".join(value.split())


class ChatResponse(BaseModel):
    """Response returned after sending a message in an existing conversation."""

    conversation_id: uuid.UUID
    user_message: MessageResponse
    assistant_message: MessageResponse
    model: str = Field(..., description="Model identifier used to generate the reply.")


class CreateAndChatResponse(ChatResponse):
    """Response returned when creating a conversation and sending its first message."""

    conversation: ConversationResponse
