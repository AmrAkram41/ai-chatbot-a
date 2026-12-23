"""Shared pytest fixtures providing isolated database and injected AI providers."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.ai.mock import MockAIProvider
from app.core.config import Settings
from app.db.base import Base
from app.db.session import create_engine_for_url, get_db_session
from app.dependencies.providers import get_ai_provider, get_app_settings
from app.main import create_app


class RecordingAIProvider:
    """Test double that records incoming context messages and returns scripted replies."""

    def __init__(self, reply: str = "Recorded assistant reply.", model: str = "test-model") -> None:
        self.reply = reply
        self._model = model
        self.calls: list[list[dict[str, str]]] = []
        self.error: Exception | None = None

    @property
    def provider_name(self) -> str:
        return "recording"

    @property
    def model_name(self) -> str:
        return self._model

    async def generate_reply(self, messages: list[dict[str, str]]) -> str:
        self.calls.append([dict(item) for item in messages])
        if self.error is not None:
            raise self.error
        return self.reply


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Return isolated test settings pointing at a temporary SQLite database."""
    db_file = tmp_path / "test_chatbot.db"
    return Settings(
        app_name="AI Chatbot API Test",
        app_env="test",
        debug=False,
        api_v1_prefix="/api/v1",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        ai_provider="mock",
        ai_model="mock-test-v1",
        system_prompt="You are a concise test assistant.",
        allow_system_prompt_override=False,
        max_message_chars=500,
        max_context_messages=6,
        max_conversation_title_chars=80,
        log_level="WARNING",
        cors_origins=["http://testserver"],
    )


@pytest_asyncio.fixture
async def db_engine(test_settings: Settings) -> AsyncGenerator[AsyncEngine, None]:
    """Create a fresh SQLite schema for each test function."""
    engine = create_engine_for_url(test_settings.database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Build an async session maker bound to the isolated test engine."""
    return async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


@pytest.fixture
def app(
    test_settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> FastAPI:
    """Construct a FastAPI app wired to the isolated test DB and mock provider."""
    application = create_app(test_settings)

    async def override_db_session() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    def override_settings() -> Settings:
        return test_settings

    def override_ai_provider() -> MockAIProvider:
        return MockAIProvider(model=test_settings.ai_model)

    application.dependency_overrides[get_db_session] = override_db_session
    application.dependency_overrides[get_app_settings] = override_settings
    application.dependency_overrides[get_ai_provider] = override_ai_provider
    return application


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Provide an AsyncClient speaking directly to the FastAPI ASGI app."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
