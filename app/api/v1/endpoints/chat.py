"""Chat interaction endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.dependencies.providers import get_chat_service
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    CreateAndChatRequest,
    CreateAndChatResponse,
)
from app.schemas.common import ErrorResponse
from app.schemas.conversation import ConversationResponse, MessageResponse
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["Chat"])

_CHAT_ERROR_RESPONSES = {
    status.HTTP_403_FORBIDDEN: {
        "model": ErrorResponse,
        "description": "Custom system_prompt overrides are disabled.",
    },
    status.HTTP_422_UNPROCESSABLE_ENTITY: {
        "model": ErrorResponse,
        "description": "Validation error (empty/oversized message or invalid parameters).",
    },
    status.HTTP_502_BAD_GATEWAY: {
        "model": ErrorResponse,
        "description": "Upstream AI provider returned an invalid or unexpected response.",
    },
    status.HTTP_503_SERVICE_UNAVAILABLE: {
        "model": ErrorResponse,
        "description": (
            "AI provider is not configured, rejected auth, rate-limited, or unavailable."
        ),
    },
    status.HTTP_504_GATEWAY_TIMEOUT: {
        "model": ErrorResponse,
        "description": "AI provider request timed out.",
    },
}


@router.post(
    "",
    response_model=CreateAndChatResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a conversation and send its first message",
    description=(
        "Convenience endpoint that calls the AI provider first and then atomically creates "
        "the conversation, user message, and assistant message. If the provider fails, no "
        "empty conversation or orphaned message is persisted."
    ),
    responses=_CHAT_ERROR_RESPONSES,
)
async def create_and_chat(
    payload: CreateAndChatRequest,
    service: ChatService = Depends(get_chat_service),
) -> CreateAndChatResponse:
    """Create a new conversation and process its initial message."""
    result = await service.create_and_send_message(
        message=payload.message,
        title=payload.title,
        system_prompt=payload.system_prompt,
    )
    return CreateAndChatResponse(
        conversation_id=result.conversation.id,
        conversation=ConversationResponse.model_validate(result.conversation),
        user_message=MessageResponse.model_validate(result.user_message),
        assistant_message=MessageResponse.model_validate(result.assistant_message),
        model=result.model,
    )


@router.post(
    "/{conversation_id}",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Send a message in an existing conversation",
    description=(
        "Sends a user message using bounded recent conversation history and the configured "
        "system prompt. Both messages are persisted only after a valid assistant reply is "
        "received so provider failures do not leave inconsistent records."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Conversation not found.",
        },
        **_CHAT_ERROR_RESPONSES,
    },
)
async def send_chat_message(
    conversation_id: uuid.UUID,
    payload: ChatRequest,
    service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    """Send a message inside an existing conversation and return the AI reply."""
    result = await service.send_message(
        conversation_id=conversation_id,
        message=payload.message,
        system_prompt=payload.system_prompt,
    )
    return ChatResponse(
        conversation_id=result.conversation.id,
        user_message=MessageResponse.model_validate(result.user_message),
        assistant_message=MessageResponse.model_validate(result.assistant_message),
        model=result.model,
    )
