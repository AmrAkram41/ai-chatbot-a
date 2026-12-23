# RFC-001: Layered Architecture and Pluggable AI Provider

- **Status:** Accepted
- **Date:** 2026-12-22

## Context / Problem

The AI Chatbot REST API needs to support multiple AI backends (starting with an OpenAI-compatible HTTP API and a deterministic local mock) while remaining easy to test, maintain, and extend. Tightly coupling FastAPI route handlers to SQLAlchemy queries or vendor-specific HTTP SDKs would make switching providers, enforcing consistent safety limits, and writing isolated tests unnecessarily difficult.

## Goals

- Enforce clear separation across API, service, repository, database, and AI provider layers.
- Support switching AI providers purely through environment configuration.
- Allow the application to boot even when external AI credentials are missing, returning a clear `503` error only on chat requests.
- Keep automated tests fast, deterministic, and completely offline.
- Ensure provider failures never persist orphan user messages or empty conversations.

## Non-Goals

- Building a web frontend.
- Implementing user authentication, multi-tenancy, or distributed rate limiting in this initial version.
- Implementing streaming SSE/WebSocket responses in v1.
- Adding a heavy vendor SDK (we use `httpx` directly against the OpenAI-compatible REST contract).

## Decision

Adopt a layered FastAPI architecture wired via dependency injection (`app/dependencies/providers.py`):

1. **API layer (`app/api/`):** Routing, Pydantic validation/serialization, OpenAPI metadata, and calling services. Zero SQL or outbound HTTP calls.
2. **Service layer (`app/services/`):** Business rules (`MAX_MESSAGE_CHARS`, `MAX_CONTEXT_MESSAGES`, `ALLOW_SYSTEM_PROMPT_OVERRIDE`), title generation, and atomic transaction management.
3. **Repository layer (`app/repositories/`):** All SQLAlchemy 2.x queries for `conversations` and `messages`.
4. **AI layer (`app/ai/`):** Structural `AIProvider` `Protocol` implemented by `MockAIProvider` and `OpenAICompatibleProvider`, selected via `create_ai_provider(settings)`.
5. **Call-provider-before-write transaction strategy:** `ChatService._execute_turn()` validates inputs, loads bounded recent history, invokes `AIProvider.generate_reply()`, and commits the user message, assistant message (and new conversation for `POST /api/v1/chat`) only after a valid non-empty reply is returned.

## Alternatives Considered

- **Put database and HTTPX logic directly inside route handlers:** Faster to prototype initially, but hard to test, reuse between `POST /api/v1/chat` and `POST /api/v1/chat/{conversation_id}`, or swap providers later.
- **Depend on the official `openai` Python SDK:** Convenient for OpenAI alone, but adds heavier dependencies and abstracts away error mapping and base-URL/transport injection compared to `httpx`.
- **Save user message before calling the AI provider:** Preserves failed user prompts, but risks leaving dangling unanswered user turns (or empty conversations on `POST /api/v1/chat`) and complicates retry semantics.

## Consequences / Trade-offs

- **Pros:** High testability via `app.dependency_overrides` and `httpx.MockTransport`; zero vendor lock-in; clean single-transaction persistence; no orphan records on provider failure.
- **Cons:** Slightly more files and boilerplate than a single-module FastAPI app; if a user wants failed prompts recorded for audit/retry later, the persistence flow will need an explicit message `status` field.
