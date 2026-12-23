# RFC-003: Conversation and Message Data Model

- **Status:** Accepted
- **Date:** 2026-12-22

## Context / Problem

The API must persist chat conversations and ordered message histories across restarts while supporting SQLite out of the box for local development and PostgreSQL for production deployments. Schema changes must be versioned and reproducible via migrations.

## Goals

- Support SQLite (`sqlite+aiosqlite`) and PostgreSQL (`postgresql+asyncpg`) from a single set of SQLAlchemy 2.x models and Alembic migrations.
- Guarantee referential integrity and cascade deletion of messages when a conversation is deleted.
- Return timestamps reliably as timezone-aware UTC values across both database engines.
- Index the primary read access patterns: paginated conversation listing and chronological/recent message queries.
- Leave clean room for adding user ownership (`owner_id`) later.

## Non-Goals

- Storing internal `SYSTEM_PROMPT` strings or provider credentials in the database.
- Storing token usage billing tables or embeddings/vector columns in v1.
- Soft-deletion / archival workflows.

## Decision

1. **Two normalized tables:**
   - `conversations`: `id` (UUID PK), `title` (`String(255)`), `created_at` (UTC), `updated_at` (UTC).
   - `messages`: `id` (UUID PK), `conversation_id` (UUID FK → `conversations.id ON DELETE CASCADE`), `role` (`String(20)` with CHECK constraint `IN ('system', 'user', 'assistant')`), `content` (`Text` with CHECK constraint `length(content) > 0`), `provider` (`String(64)`, nullable), `model` (`String(128)`, nullable), `created_at` (UTC).
2. **Primary keys:** UUIDv4 generated in Python via SQLAlchemy's portable `sa.Uuid(as_uuid=True)` type (native `UUID` on PostgreSQL, `CHAR(32)` on SQLite).
3. **Indexes:**
   - `ix_conversations_updated_at` on `conversations (updated_at)` for paginated listing sorted descending.
   - `ix_messages_conversation_id_created_at` on `messages (conversation_id, created_at)` for full chronological retrieval and bounded recent-context window queries.
4. **SQLite fidelity:**
   - Enable `PRAGMA foreign_keys=ON` on every SQLite connection via SQLAlchemy `connect` event listener so `ON DELETE CASCADE` is enforced at the database engine level.
   - Normalize timestamps through a custom `UTCDateTime` `TypeDecorator` so SQLite reads always return timezone-aware UTC datetimes.
   - Configure `render_as_batch=True` in `migrations/env.py` for SQLite compatibility during future schema alterations.
5. **Async Alembic migrations:** `migrations/env.py` executes migrations through `async_engine_from_config` using `DATABASE_URL` from `app.core.config.get_settings()`, with explicit constraint naming conventions on `Base.metadata`.

## Alternatives Considered

- **Auto-increment integer primary keys:** Slightly smaller indexes, but UUIDs avoid leaking conversation volume, work safely across distributed nodes, and match the API contract.
- **Database-level PostgreSQL `ENUM` for `messages.role`:** Adds migration friction across PostgreSQL and SQLite; a `String(20)` column with a `CHECK` constraint is portable and simple to extend.
- **Calling `Base.metadata.create_all()` at app startup:** Convenient for quick scripts, but unsafe for evolving production schemas; Alembic migrations are the single source of truth (tests still use `create_all()` on ephemeral `tmp_path` SQLite DBs for speed).

## Consequences / Trade-offs

- **Pros:** Portable across SQLite and PostgreSQL; deterministic constraint names; reliable cascade deletes and UTC timestamps; easy to extend with `owner_id` on `conversations` for multi-user auth later.
- **Cons:** SQLite does not support concurrent multi-writer workloads at production scale, so PostgreSQL is required for production deployments. Count-based context slicing (`MAX_CONTEXT_MESSAGES`) does not account for token length; token tracking columns can be added in a future migration.
