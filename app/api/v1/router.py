"""API v1 router aggregating versioned endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import chat, conversations

api_v1_router = APIRouter()
api_v1_router.include_router(conversations.router)
api_v1_router.include_router(chat.router)
