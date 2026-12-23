"""Async SQLAlchemy engine and session management."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None
_engine_url: str | None = None


def _attach_sqlite_foreign_keys_pragma(engine: AsyncEngine) -> None:
    """Ensure SQLite enforces foreign keys and ON DELETE CASCADE per connection."""

    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_engine_for_url(database_url: str, *, echo: bool = False) -> AsyncEngine:
    """Create a configured AsyncEngine for SQLite or PostgreSQL URLs."""
    engine_kwargs: dict[str, Any] = {"echo": echo}
    if not database_url.startswith("sqlite"):
        engine_kwargs["pool_pre_ping"] = True

    engine = create_async_engine(database_url, **engine_kwargs)
    if database_url.startswith("sqlite"):
        _attach_sqlite_foreign_keys_pragma(engine)
    return engine


def get_engine() -> AsyncEngine:
    """Return the shared AsyncEngine, initializing it lazily from settings."""
    global _engine, _session_factory, _engine_url
    settings = get_settings()
    if _engine is None or _engine_url != settings.database_url:
        _engine = create_engine_for_url(settings.database_url, echo=False)
        _session_factory = async_sessionmaker(
            bind=_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        _engine_url = settings.database_url
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the shared async session factory."""
    if _session_factory is None or _engine_url != get_settings().database_url:
        get_engine()
    assert _session_factory is not None
    return _session_factory


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an AsyncSession with rollback on error."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_database_connectivity(session: AsyncSession) -> bool:
    """Verify the database responds to a lightweight query."""
    try:
        await session.execute(text("SELECT 1"))
        return True
    except Exception:
        logger.warning("Database readiness check failed")
        return False


async def dispose_engine() -> None:
    """Dispose the shared database engine on application shutdown."""
    global _engine, _session_factory, _engine_url
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
        _engine_url = None
