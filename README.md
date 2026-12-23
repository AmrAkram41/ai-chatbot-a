# AI Chatbot API

A modular, production-minded **AI Chatbot REST API** built with **Python**, **FastAPI**, **SQLAlchemy 2.x**, **Alembic**, and **HTTPX**. It provides conversation management, persistent chat history, pluggable AI providers (a deterministic local mock provider and an OpenAI-compatible HTTP adapter), consistent error handling, structured JSON logging, and automated tests.

> **Backend-only API.** This repository does not include a web frontend.

---

## Features

- **Conversation management:** Create, list (paginated, sorted by `updated_at` descending), retrieve with ordered history, rename, and delete conversations (with cascade deletion of messages).
- **Chat endpoints:** Send messages in existing conversations (`POST /api/v1/chat/{conversation_id}`) or atomically create a conversation and send its first message (`POST /api/v1/chat`).
- **Pluggable AI provider layer:** Protocol-based adapter with a built-in deterministic `mock` provider (zero network/API key required) and an `openai_compatible` provider supporting any `/chat/completions` endpoint.
- **Safe failure handling:** Calls the AI provider before writing DB records so timeouts or errors never persist orphan user messages or empty conversations. Starts cleanly even when real provider credentials are absent.
- **Context & input limits:** Enforces configurable character limits (`MAX_MESSAGE_CHARS`, `MAX_CONVERSATION_TITLE_CHARS`) and bounded recent conversation history (`MAX_CONTEXT_MESSAGES`).
- **System prompt protection:** Configured `SYSTEM_PROMPT` is never stored or exposed in history responses; caller overrides are disabled by default (`ALLOW_SYSTEM_PROMPT_OVERRIDE=false`).
- **Health & readiness probes:** `/health` (liveness) and `/health/ready` (database connectivity check).
- **Observability & error consistency:** Structured JSON stdout logs with `X-Request-ID` correlation IDs and a uniform `{"error": {"code", "message"}}` error envelope without leaking secrets or stack traces.
- **Interactive API docs:** Auto-generated Swagger UI (`/docs`) and ReDoc (`/redoc`).

---

## Technology stack

- **Runtime:** Python 3.11+
- **Web framework & server:** FastAPI, Uvicorn
- **Validation & settings:** Pydantic v2, pydantic-settings
- **Database & migrations:** SQLAlchemy 2.x (async), `aiosqlite` (SQLite default), Alembic; PostgreSQL supported via optional `asyncpg`
- **HTTP client:** HTTPX (outbound AI provider calls and ASGI API tests)
- **Testing & quality:** Pytest, `pytest-asyncio`, Ruff
- **Containerization:** Docker, Docker Compose

---

## Architecture overview

The codebase separates concerns into clear layers:

1. **API layer (`app/api/`):** HTTP routing, Pydantic validation, OpenAPI documentation, and dependency injection. No SQL or provider logic inside route handlers.
2. **Service layer (`app/services/`):** Business rules, limits, system prompt policy, context assembly, title generation, and atomic DB commits.
3. **Repository layer (`app/repositories/`):** Encapsulated SQLAlchemy queries for `Conversation` and `Message`.
4. **AI layer (`app/ai/`):** `AIProvider` protocol, factory, `MockAIProvider`, and `OpenAICompatibleProvider`.
5. **Core (`app/core/`):** Environment configuration, JSON logging with `request_id`, and centralized exception handlers.

See [docs/architecture.md](docs/architecture.md) and [rfcs/RFC-001-architecture.md](rfcs/RFC-001-architecture.md) for details and request-lifecycle diagrams.

---

## Project directory tree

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

---

## Prerequisites

- **Python 3.11 or newer**
- `pip`
- Optional: **Docker** and **Docker Compose**

---

## Installation and setup

### Windows (PowerShell)

```powershell
cd ai-chatbot-api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

### Linux / macOS

```bash
cd ai-chatbot-api
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

> Dependencies are managed through `requirements.txt` as the single installation path. `pyproject.toml` holds Pytest and Ruff tool configuration only.

---

## Environment configuration

Copy `.env.example` to `.env` and adjust as needed. Never commit `.env`.

| Variable | Default | Description |
| --- | --- | --- |
| `APP_NAME` | `AI Chatbot API` | Display name in OpenAPI docs and logs. |
| `APP_ENV` | `development` | `development`, `staging`, `production`, or `test`. Disallows wildcard CORS in `production`. |
| `DEBUG` | `false` | FastAPI debug mode. Keep `false` in production. |
| `API_V1_PREFIX` | `/api/v1` | URL prefix for conversation and chat endpoints. |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated origins or JSON array. |
| `DATABASE_URL` | `sqlite+aiosqlite:///./chatbot.db` | Async SQLAlchemy connection URL. |
| `AI_PROVIDER` | `mock` | `mock` or `openai_compatible`. |
| `AI_BASE_URL` | `https://api.openai.com/v1` | Base URL for OpenAI-compatible API (`/chat/completions` is appended). |
| `AI_API_KEY` | _(empty)_ | Bearer API key (`SecretStr`; never logged). Required for `openai_compatible`. |
| `AI_MODEL` | _(empty)_ | Model ID. Required for `openai_compatible`; defaults to `mock-chatbot-v1` for `mock`. |
| `AI_TIMEOUT_SECONDS` | `30` | HTTPX timeout in seconds (`0 < x <= 300`). |
| `SYSTEM_PROMPT` | `You are a helpful, clear, and accurate AI assistant.` | Server-side system prompt prepended to provider calls. |
| `ALLOW_SYSTEM_PROMPT_OVERRIDE` | `false` | Allow callers to pass `system_prompt` in chat requests when `true`. |
| `MAX_MESSAGE_CHARS` | `10000` | Maximum characters per user message (`1..100000`). |
| `MAX_CONTEXT_MESSAGES` | `20` | Maximum non-system messages sent to the AI provider per turn (`1..200`). |
| `MAX_CONVERSATION_TITLE_CHARS` | `120` | Maximum characters in conversation titles (`10..255`). |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`. |

Full reference: [docs/configuration.md](docs/configuration.md).

---

## Database initialization and migrations

Apply the initial Alembic schema before starting the server:

```bash
alembic upgrade head
```

Common migration commands:

```bash
alembic current
alembic history
alembic revision --autogenerate -m "describe_change"
alembic downgrade -1
```

For PostgreSQL, install the optional driver (`pip install "asyncpg>=0.30.0,<1.0.0"`), set `DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/chatbot`, and run `alembic upgrade head`. See [docs/database.md](docs/database.md) for schema details and indexes.

---

## Running the API locally

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### API documentation URLs

- **Swagger UI:** http://127.0.0.1:8000/docs
- **ReDoc:** http://127.0.0.1:8000/redoc
- **OpenAPI JSON:** http://127.0.0.1:8000/openapi.json

---

## API endpoints summary

| Method | Path | Purpose | Success Status |
| --- | --- | --- | --- |
| `GET` | `/health` | Basic liveness check | `200 OK` |
| `GET` | `/health/ready` | Readiness check (database connectivity) | `200 OK` |
| `POST` | `/api/v1/conversations` | Create a new conversation | `201 Created` |
| `GET` | `/api/v1/conversations` | List conversations with pagination (`page`, `page_size`) | `200 OK` |
| `GET` | `/api/v1/conversations/{conversation_id}` | Retrieve a conversation and its messages | `200 OK` |
| `PATCH` | `/api/v1/conversations/{conversation_id}` | Rename a conversation | `200 OK` |
| `DELETE` | `/api/v1/conversations/{conversation_id}` | Delete a conversation and cascade-delete messages | `204 No Content` |
| `POST` | `/api/v1/chat/{conversation_id}` | Send a message in an existing conversation | `200 OK` |
| `POST` | `/api/v1/chat` | Create a conversation and send its first message | `201 Created` |

Complete schemas, query constraints, and error examples: [docs/api-reference.md](docs/api-reference.md).

---

## Example `curl` requests

### 1. Create a conversation

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/conversations \
  -H "Content-Type: application/json" \
  -d '{"title": "API Basics"}'
```

Response (`201 Created`):
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "title": "API Basics",
  "created_at": "2026-01-01T12:00:00Z",
  "updated_at": "2026-01-01T12:00:00Z"
}
```

### 2. Send a message

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/chat/550e8400-e29b-41d4-a716-446655440000 \
  -H "Content-Type: application/json" \
  -d '{"message": "Explain what an API is"}'
```

Response (`200 OK`):
```json
{
  "conversation_id": "550e8400-e29b-41d4-a716-446655440000",
  "user_message": {
    "id": "550e8400-e29b-41d4-a716-446655440001",
    "role": "user",
    "content": "Explain what an API is",
    "created_at": "2026-01-01T12:01:00Z",
    "provider": null,
    "model": null
  },
  "assistant_message": {
    "id": "550e8400-e29b-41d4-a716-446655440002",
    "role": "assistant",
    "content": "[mock] You said: Explain what an API is (turn context messages: 1)",
    "created_at": "2026-01-01T12:01:00.000001Z",
    "provider": "mock",
    "model": "mock-chatbot-v1"
  },
  "model": "mock-chatbot-v1"
}
```

### 3. List conversations

```bash
curl -s "http://127.0.0.1:8000/api/v1/conversations?page=1&page_size=20"
```

Response (`200 OK`):
```json
{
  "items": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "title": "API Basics",
      "created_at": "2026-01-01T12:00:00Z",
      "updated_at": "2026-01-01T12:01:00.000001Z"
    }
  ],
  "page": 1,
  "page_size": 20,
  "total": 1
}
```

### 4. Retrieve conversation history

```bash
curl -s http://127.0.0.1:8000/api/v1/conversations/550e8400-e29b-41d4-a716-446655440000
```

Response (`200 OK`):
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "title": "API Basics",
  "created_at": "2026-01-01T12:00:00Z",
  "updated_at": "2026-01-01T12:01:00.000001Z",
  "messages": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440001",
      "role": "user",
      "content": "Explain what an API is",
      "created_at": "2026-01-01T12:01:00Z",
      "provider": null,
      "model": null
    },
    {
      "id": "550e8400-e29b-41d4-a716-446655440002",
      "role": "assistant",
      "content": "[mock] You said: Explain what an API is (turn context messages: 1)",
      "created_at": "2026-01-01T12:01:00.000001Z",
      "provider": "mock",
      "model": "mock-chatbot-v1"
    }
  ]
}
```

### 5. Delete a conversation

```bash
curl -i -X DELETE http://127.0.0.1:8000/api/v1/conversations/550e8400-e29b-41d4-a716-446655440000
```

Returns `204 No Content`.

---

## Using the mock vs real AI provider

### Mock provider (default)

No API key or network access is needed:

```dotenv
AI_PROVIDER=mock
```

### OpenAI-compatible provider

Configure any API supporting `POST {AI_BASE_URL}/chat/completions`:

```dotenv
AI_PROVIDER=openai_compatible
AI_BASE_URL=https://api.openai.com/v1
AI_API_KEY=your-api-key
AI_MODEL=gpt-4o-mini
AI_TIMEOUT_SECONDS=30
```

If `AI_API_KEY` or `AI_MODEL` is missing, the application still starts, and chat calls safely return HTTP `503` with `AI_PROVIDER_NOT_CONFIGURED`.

---

## Tests, linting, and formatting

Tests run against an isolated temporary SQLite database with injected mock/recording providers and never call a real paid AI API.

```bash
pytest
ruff check .
ruff format --check .
```

To auto-format:

```bash
ruff format .
```

---

## Docker

### Using Docker Compose

```bash
docker compose up --build
```

Runs `alembic upgrade head` automatically, persists SQLite data in the `sqlite_data` volume, runs as a non-root user, and exposes the API on `http://127.0.0.1:8000`. An optional PostgreSQL service block is included (commented out) in `docker-compose.yml`.

### Using plain Docker

```bash
docker build -t ai-chatbot-api:local .
docker run --rm -p 8000:8000 -v ai_chatbot_data:/app/data ai-chatbot-api:local
```

---

## Database notes

- Default database: SQLite (`sqlite+aiosqlite:///./chatbot.db`).
- SQLite foreign keys (`PRAGMA foreign_keys=ON`) are enabled on every connection so `ON DELETE CASCADE` works consistently.
- Timestamps are normalized to timezone-aware UTC via `UTCDateTime`.
- Tables: `conversations` (indexed on `updated_at`) and `messages` (indexed on `(conversation_id, created_at)`).
- PostgreSQL is supported through `DATABASE_URL=postgresql+asyncpg://...` with the optional `asyncpg` package.

---

## Error handling and HTTP status codes

All errors (except `/health/ready` returning `503` with its readiness schema) return:

```json
{
  "error": {
    "code": "AI_PROVIDER_UNAVAILABLE",
    "message": "The AI service is currently unavailable."
  }
}
```

| Status | Typical cause |
| --- | --- |
| `403` | `system_prompt` override attempted while `ALLOW_SYSTEM_PROMPT_OVERRIDE=false`. |
| `404` | Conversation or route not found. |
| `422` | Invalid UUID, empty/oversized message or title, or invalid pagination parameters. |
| `500` | Unexpected internal error (generic safe message; traceback logged server-side only). |
| `502` | Invalid or unexpected upstream AI response. |
| `503` | AI provider not configured, auth failure, rate limit, network error, upstream `5xx`, or DB unavailable. |
| `504` | AI provider request timed out. |

No stack traces, SQL statements, API keys, authorization headers, or internal system prompts are returned in error responses.

---

## Security limitations and production checklist

> **Warning:** This initial version has **no authentication, authorization, ownership isolation, or rate limiting**. Do **not** expose it publicly without adding these controls.

Before production deployment:
- Add user authentication, authorization, and per-user conversation ownership isolation.
- Enforce rate limiting and usage quotas.
- Terminate HTTPS/TLS via a reverse proxy or load balancer.
- Store secrets in a secret manager and configure explicit `CORS_ORIGINS`.
- Switch from SQLite to managed PostgreSQL with backups and monitoring.
- Run `alembic upgrade head` as a dedicated deployment step.

See [docs/deployment.md](docs/deployment.md) for the full checklist.

---

## Documentation and RFCs

- [docs/architecture.md](docs/architecture.md) — system architecture, layers, and request lifecycle
- [docs/api-reference.md](docs/api-reference.md) — complete endpoint and schema reference
- [docs/database.md](docs/database.md) — schema, ER diagram, indexes, and migrations
- [docs/configuration.md](docs/configuration.md) — environment variables and provider configuration
- [docs/development.md](docs/development.md) — local workflow, testing, and extension guides
- [docs/deployment.md](docs/deployment.md) — Docker usage and production checklist
- [docs/troubleshooting.md](docs/troubleshooting.md) — common issues and fixes
- [rfcs/README.md](rfcs/README.md) — project decision records ([RFC-001](rfcs/RFC-001-architecture.md), [RFC-002](rfcs/RFC-002-api-design.md), [RFC-003](rfcs/RFC-003-data-model.md))

---

## Development notes and license

- Follow the layered architecture rules in [docs/architecture.md](docs/architecture.md).
- Run `pytest`, `ruff check .`, and `ruff format --check .` before opening a pull request.
- Update `docs/` and `rfcs/` whenever endpoints, config variables, or schema decisions change.
- **License:** Undecided (no license file has been selected yet).
