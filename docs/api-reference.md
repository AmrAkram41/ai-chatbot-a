# API Reference

All API responses use JSON. UUIDs are serialized as strings and timestamps are ISO-8601 UTC values ending in `Z` (for example `2026-01-01T12:00:00Z`).

Interactive documentation generated directly from the application OpenAPI schema is available at:
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`

## Standard headers

- `X-Request-ID`: Optional caller-supplied correlation ID (1–128 characters matching `[A-Za-z0-9._-]`). If omitted or invalid, the server generates a UUID4. Always echoed in the response header.

## Standard error envelope

All `4xx` and `5xx` error responses (except `/health/ready`, which returns its readiness check schema with HTTP `503`) follow this format:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Safe human-readable description.",
    "details": [
      {
        "field": "body.message",
        "message": "Message must not be empty."
      }
    ]
  }
}
```

`details` is included only for validation errors (`422`) and omits raw rejected input values.

### Common error codes

| HTTP Status | Code | Meaning |
| --- | --- | --- |
| `403` | `SYSTEM_PROMPT_OVERRIDE_DISABLED` | Caller sent `system_prompt` while `ALLOW_SYSTEM_PROMPT_OVERRIDE=false`. |
| `404` | `CONVERSATION_NOT_FOUND` | Conversation UUID does not exist. |
| `404` | `NOT_FOUND` | Requested route does not exist. |
| `422` | `VALIDATION_ERROR` | Schema or domain validation failed (invalid UUID, blank/oversized title or message, invalid pagination). |
| `502` | `AI_PROVIDER_BAD_RESPONSE` | Upstream AI provider returned non-JSON, unexpected HTTP status, or empty content. |
| `503` | `AI_PROVIDER_NOT_CONFIGURED` | Required AI provider environment variables are missing or unsupported provider name was set. |
| `503` | `AI_PROVIDER_AUTH_FAILED` | Upstream AI provider returned HTTP `401` or `403`. |
| `503` | `AI_PROVIDER_RATE_LIMITED` | Upstream AI provider returned HTTP `429`. |
| `503` | `AI_PROVIDER_UNAVAILABLE` | Upstream AI provider was unreachable or returned HTTP `5xx`. |
| `504` | `AI_PROVIDER_TIMEOUT` | Outbound AI provider request exceeded `AI_TIMEOUT_SECONDS`. |
| `500` | `INTERNAL_SERVER_ERROR` | Unhandled server error. |

---

## Health endpoints

### `GET /health`

Basic liveness probe. Does not expose configuration values or secrets.

**Response `200 OK`**
```json
{
  "status": "ok",
  "service": "ai-chatbot-api"
}
```

```bash
curl -s http://127.0.0.1:8000/health
```

### `GET /health/ready`

Readiness probe verifying database connectivity with `SELECT 1`. AI provider credentials are intentionally not checked here so readiness tracks infrastructure availability independently of upstream AI services.

**Response `200 OK`**
```json
{
  "status": "ready",
  "checks": {
    "database": "ok"
  }
}
```

**Response `503 Service Unavailable`**
```json
{
  "status": "not_ready",
  "checks": {
    "database": "unavailable"
  }
}
```

```bash
curl -s http://127.0.0.1:8000/health/ready
```

---

## Conversation endpoints

Prefix: `/api/v1` (configurable via `API_V1_PREFIX`).

### `POST /api/v1/conversations`

Create an empty conversation.

**Request body**
- `title` (`string | null`, optional): Whitespace is collapsed and trimmed. Defaults to `"New conversation"` when omitted or blank. Must not exceed `MAX_CONVERSATION_TITLE_CHARS` (default `120`).

```json
{
  "title": "Architecture Q&A"
}
```

**Response `201 Created`**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "title": "Architecture Q&A",
  "created_at": "2026-01-01T12:00:00Z",
  "updated_at": "2026-01-01T12:00:00Z"
}
```

**Errors:** `422 VALIDATION_ERROR`

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/conversations \
  -H "Content-Type: application/json" \
  -d '{"title": "Architecture Q&A"}'
```

### `GET /api/v1/conversations`

List conversations ordered by `updated_at` descending (tie-broken by `id` descending).

**Query parameters**
- `page` (`integer`, default `1`, minimum `1`): 1-based page number.
- `page_size` (`integer`, default `20`, range `1..100`): Number of items per page.

**Response `200 OK`**
```json
{
  "items": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "title": "Architecture Q&A",
      "created_at": "2026-01-01T12:00:00Z",
      "updated_at": "2026-01-01T12:01:02Z"
    }
  ],
  "page": 1,
  "page_size": 20,
  "total": 1
}
```

**Errors:** `422 VALIDATION_ERROR`

```bash
curl -s "http://127.0.0.1:8000/api/v1/conversations?page=1&page_size=20"
```

### `GET /api/v1/conversations/{conversation_id}`

Retrieve a single conversation together with its messages in chronological order (`created_at ASC, id ASC`). Internal `system` messages are excluded.

**Path parameters**
- `conversation_id` (`UUID`, required)

**Response `200 OK`**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "title": "Architecture Q&A",
  "created_at": "2026-01-01T12:00:00Z",
  "updated_at": "2026-01-01T12:01:02Z",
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
      "created_at": "2026-01-01T12:01:02Z",
      "provider": "mock",
      "model": "mock-chatbot-v1"
    }
  ]
}
```

**Errors:** `404 CONVERSATION_NOT_FOUND`, `422 VALIDATION_ERROR`

```bash
curl -s http://127.0.0.1:8000/api/v1/conversations/550e8400-e29b-41d4-a716-446655440000
```

### `PATCH /api/v1/conversations/{conversation_id}`

Rename an existing conversation.

**Path parameters**
- `conversation_id` (`UUID`, required)

**Request body**
- `title` (`string`, required): Non-empty after trimming/collapsing whitespace; max length `MAX_CONVERSATION_TITLE_CHARS`.

```json
{
  "title": "Updated Title"
}
```

**Response `200 OK`**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "title": "Updated Title",
  "created_at": "2026-01-01T12:00:00Z",
  "updated_at": "2026-01-01T12:05:00Z"
}
```

**Errors:** `404 CONVERSATION_NOT_FOUND`, `422 VALIDATION_ERROR`

```bash
curl -s -X PATCH http://127.0.0.1:8000/api/v1/conversations/550e8400-e29b-41d4-a716-446655440000 \
  -H "Content-Type: application/json" \
  -d '{"title": "Updated Title"}'
```

### `DELETE /api/v1/conversations/{conversation_id}`

Delete a conversation and cascade-delete all of its messages.

**Path parameters**
- `conversation_id` (`UUID`, required)

**Response:** `204 No Content` (empty body)

**Errors:** `404 CONVERSATION_NOT_FOUND`, `422 VALIDATION_ERROR`

```bash
curl -i -X DELETE http://127.0.0.1:8000/api/v1/conversations/550e8400-e29b-41d4-a716-446655440000
```

---

## Chat endpoints

### `POST /api/v1/chat/{conversation_id}`

Send a user message inside an existing conversation and return the assistant reply.

**Path parameters**
- `conversation_id` (`UUID`, required)

**Request body**
- `message` (`string`, required): Trimmed, non-empty, max length `MAX_MESSAGE_CHARS` (default `10000`).
- `system_prompt` (`string | null`, optional): Disabled by default (`ALLOW_SYSTEM_PROMPT_OVERRIDE=false`). Sending a non-empty value while disabled returns `403 SYSTEM_PROMPT_OVERRIDE_DISABLED`.

```json
{
  "message": "Explain what an API is",
  "system_prompt": null
}
```

**Response `200 OK`**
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
    "created_at": "2026-01-01T12:01:02Z",
    "provider": "mock",
    "model": "mock-chatbot-v1"
  },
  "model": "mock-chatbot-v1"
}
```

**Errors:** `403`, `404`, `422`, `502`, `503`, `504`

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/chat/550e8400-e29b-41d4-a716-446655440000 \
  -H "Content-Type: application/json" \
  -d '{"message": "Explain what an API is"}'
```

### `POST /api/v1/chat`

Convenience endpoint that calls the AI provider first and then atomically creates a conversation along with its first user and assistant messages.

**Request body**
- `message` (`string`, required): Trimmed, non-empty, max length `MAX_MESSAGE_CHARS`.
- `title` (`string | null`, optional): Generated from the first message (truncated cleanly to `MAX_CONVERSATION_TITLE_CHARS`) when omitted or blank.
- `system_prompt` (`string | null`, optional): Subject to `ALLOW_SYSTEM_PROMPT_OVERRIDE`.

```json
{
  "message": "Hello",
  "title": null
}
```

**Response `201 Created`**
```json
{
  "conversation_id": "550e8400-e29b-41d4-a716-446655440000",
  "conversation": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "title": "Hello",
    "created_at": "2026-01-01T12:01:00Z",
    "updated_at": "2026-01-01T12:01:02Z"
  },
  "user_message": {
    "id": "550e8400-e29b-41d4-a716-446655440001",
    "role": "user",
    "content": "Hello",
    "created_at": "2026-01-01T12:01:00Z",
    "provider": null,
    "model": null
  },
  "assistant_message": {
    "id": "550e8400-e29b-41d4-a716-446655440002",
    "role": "assistant",
    "content": "[mock] You said: Hello (turn context messages: 1)",
    "created_at": "2026-01-01T12:01:02Z",
    "provider": "mock",
    "model": "mock-chatbot-v1"
  },
  "model": "mock-chatbot-v1"
}
```

**Errors:** `403`, `422`, `502`, `503`, `504`

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello", "title": null}'
```
