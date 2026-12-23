"""Schemas for conversations and messages."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import UTCTimestamp


class MessageResponse(BaseModel):
    """Serialized conversation message returned in history and chat responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    created_at: UTCTimestamp
    provider: str | None = Field(
        default=None,
        description="AI provider identifier for assistant messages.",
    )
    model: str | None = Field(
        default=None,
        description="Model identifier for assistant messages.",
    )


class ConversationCreateRequest(BaseModel):
    """Request body for creating a new conversation."""

    title: str | None = Field(
        default=None,
        description="Optional conversation title. Defaults to 'New conversation' when omitted.",
        examples=["Architecture Q&A"],
    )

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return " ".join(value.split())


class ConversationUpdateRequest(BaseModel):
    """Request body for renaming an existing conversation."""

    title: str = Field(
        ...,
        min_length=1,
        description="Updated non-empty conversation title.",
        examples=["API Design Discussion"],
    )

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Title must not be empty.")
        return cleaned


class ConversationResponse(BaseModel):
    """Summary representation of a conversation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: UTCTimestamp
    updated_at: UTCTimestamp


class ConversationDetailResponse(ConversationResponse):
    """Conversation metadata together with its chronologically ordered messages."""

    messages: list[MessageResponse] = Field(default_factory=list)


class ConversationListResponse(BaseModel):
    """Paginated list of conversations."""

    items: list[ConversationResponse]
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1, le=100)
    total: int = Field(..., ge=0)
