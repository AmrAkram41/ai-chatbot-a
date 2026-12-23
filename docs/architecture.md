# Architecture

## System overview

`ai-chatbot-api` is a modular, layered **FastAPI** backend that exposes REST endpoints for managing chat conversations and exchanging messages with a pluggable AI provider. It persists conversations and messages in a relational database (SQLite by default via `aiosqlite`, PostgreSQL-ready via `asyncpg`).

Key design goals:
- Keep HTTP concerns, business logic, database queries, and AI provider integrations strictly separated.
- Allow swapping AI providers via configuration without modifying routes or services.
- Fail safely when the AI provider is unconfigured, slow, or unavailable—never leaving orphan records or leaking secrets.
- Stay simple to run locally while maintaining clean extension points for authentication, rate limiting, and token-aware context truncation.

## Layer responsibilities

| Layer | Directory / Modules | Responsibility |
| --- | --- | --- |
| **Entrypoint & Middleware** | `app/main.py` | App factory (`create_app`), lifespan hooks, CORS configuration, request correlation ID (`X-Request-ID`) and structured request logging middleware, exception handler registration. |
| **Core** | `app/core/` | Environment-backed settings (`config.py`), JSON structured logging (`logging.py`), centralized exception hierarchy and HTTP error envelope handlers (`errors.py`). |
| **API Layer** | `app/api/` | Routing, query/path/body validation via Pydantic schemas, response serialization, and dependency injection. Contains no SQL queries or AI provider logic. |
| **Schemas** | `app/schemas/` | Request and response Pydantic v2 models, UTC ISO-8601 timestamp serialization, standardized `ErrorResponse`. |
| **Dependencies** | `app/dependencies/providers.py` | FastAPI dependency factories for settings, database sessions, AI providers, and services. Overrideable in automated tests. |
| **Service Layer** | `app/services/` | Business rules, input/limit enforcement, system prompt override policy, bounded context assembly, atomic transaction coordination, and title generation. |
| **Repository Layer** | `app/repositories/` | All SQLAlchemy 2.x queries and persistence operations for `Conversation` and `Message`. |
| **Database Layer** | `app/db/` | Declarative `Base`, constraint naming conventions, `UTCDateTime` type decorator, ORM models, and async engine/session lifecycle. |
| **AI Layer** | `app/ai/` | `AIProvider` protocol, provider factory, deterministic `MockAIProvider`, and HTTPX-based `OpenAICompatibleProvider`. |

## Request lifecycle

### Chat turn (`POST /api/v1/chat/{conversation_id}`)

```text
HTTP Client
   │
   ▼
request_logging_middleware (assigns/echoes X-Request-ID, starts timer)
   │
   ▼
FastAPI Router → app/api/v1/endpoints/chat.py
   │  (validates UUID & ChatRequest via Pydantic; injects ChatService)
   ▼
ChatService.send_message()
   ├── Validates message length against MAX_MESSAGE_CHARS
   ├── Enforces ALLOW_SYSTEM_PROMPT_OVERRIDE policy
   ├── ConversationRepository.get_by_id()  ──► 404 if missing
   ├── MessageRepository.list_recent_for_context(limit = MAX_CONTEXT_MESSAGES - 1)
   ├── Builds message list: [system_prompt, ...recent_history, new_user_message]
   ├── Calls AIProvider.generate_reply(context_messages)
   │      ├── On timeout/network/auth/rate-limit/bad JSON → raises AIProviderError
   │      └── Transaction untouched: no orphan user message saved
   ├── Stages user message, assistant message (with provider/model), updates conversation.updated_at
   └── Commits single DB transaction & refreshes records
   │
   ▼
ChatResponse (HTTP 200 JSON with UTC timestamps and UUID strings)
```

### Create and chat (`POST /api/v1/chat`)

Reuses `ChatService._execute_turn()`. The conversation is created **only after** the AI provider returns a valid reply, so a provider failure never leaves an empty orphan conversation in the database.

## Dependency injection and provider abstraction

- `get_app_settings()` returns cached `Settings`.
- `get_ai_provider()` calls `create_ai_provider(settings)` which returns either `MockAIProvider` or `OpenAICompatibleProvider` satisfying the `AIProvider` protocol (`app/ai/base.py`).
- `get_conversation_service()` and `get_chat_service()` wire the request-scoped `AsyncSession` and injected `AIProvider` into service instances.
- Automated tests override `get_db_session`, `get_app_settings`, and `get_ai_provider` using `app.dependency_overrides`—zero real network calls or paid APIs are ever touched.

## Transaction and error strategy

1. **No partial writes on provider failure:** The AI provider call executes before staging or committing the user message, assistant message, or new conversation.
2. **Strict chronological ordering:** If an ultra-fast mock reply completes in the same clock tick as the user message timestamp, the assistant timestamp is bumped by 1 microsecond so ordering is always deterministic.
3. **Hidden system prompts:** The configured `SYSTEM_PROMPT` is injected into the outbound provider payload in memory only. It is never persisted to the `messages` table and any `role='system'` rows present in the database are excluded from history responses.
4. **Centralized error envelope:** All `AppError`, `StarletteHTTPException`, `RequestValidationError`, and unhandled exceptions return:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Safe human-readable description."
  }
}
```

## Directory structure

```text
ai-chatbot-api/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── api/
│   │   ├── __init__.py
│   │   ├── router.py
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── router.py
│   │       └── endpoints/
│   │           ├── __init__.py
│   │           ├── health.py
│   │           ├── conversations.py
│   │           └── chat.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── logging.py
│   │   └── errors.py
│   ├── db/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── session.py
│   │   └── models/
│   │       ├── __init__.py
│   │       ├── conversation.py
│   │       └── message.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── common.py
│   │   ├── health.py
│   │   ├── conversation.py
│   │   └── chat.py
│   ├── repositories/
│   │   ├── __init__.py
│   │   ├── conversation_repository.py
│   │   └── message_repository.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── conversation_service.py
│   │   └── chat_service.py
│   ├── ai/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── factory.py
│   │   ├── openai_compatible.py
│   │   └── mock.py
│   └── dependencies/
│       ├── __init__.py
│       └── providers.py
├── migrations/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── 20261222_0001_initial_schema.py
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_health.py
│   ├── test_conversations.py
│   └── test_chat.py
├── docs/
│   ├── architecture.md
│   ├── api-reference.md
│   ├── database.md
│   ├── configuration.md
│   ├── development.md
│   ├── deployment.md
│   └── troubleshooting.md
├── rfcs/
│   ├── README.md
│   ├── RFC-001-architecture.md
│   ├── RFC-002-api-design.md
│   └── RFC-003-data-model.md
├── .dockerignore
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── alembic.ini
├── pyproject.toml
├── requirements.txt
└── README.md
```

## Future evolution

- **Authentication & multi-tenancy:** Add a `users` table and `owner_id` foreign key on `conversations`, scoped inside `ConversationRepository` and injected via FastAPI auth dependencies.
- **Token-aware context truncation:** Replace count-based truncation (`MAX_CONTEXT_MESSAGES`) in `ChatService` with a token counter tailored to the active model while keeping the same repository/service interface.
- **Streaming responses:** Add a dedicated SSE endpoint without breaking the existing JSON REST contract.
