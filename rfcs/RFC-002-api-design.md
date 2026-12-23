# RFC-002: REST API Contract, Versioning, and Error Envelope

- **Status:** Accepted
- **Date:** 2026-12-22

## Context / Problem

Clients integrating with the API need predictable URL structure, consistent JSON serialization for IDs and timestamps, safe error reporting that never leaks secrets or stack traces, clear pagination semantics, and explicit policy around caller-supplied system prompts.

## Goals

- Version resource endpoints cleanly under `/api/v1` while keeping infrastructure health probes at `/health` and `/health/ready`.
- Standardize all error responses under a single JSON envelope.
- Map upstream AI provider failures to accurate HTTP status codes (`502`, `503`, `504`).
- Prevent untrusted callers from overriding the server's configured system prompt by default.
- Document every route, schema, and error response directly in OpenAPI/Swagger/ReDoc.

## Non-Goals

- GraphQL or gRPC interfaces.
- Cursor-based pagination (offset/page pagination is sufficient for this initial version).
- Backward-compatibility adapters for non-existent earlier API versions.

## Decision

1. **Versioning:** Resource routes live under `API_V1_PREFIX` (default `/api/v1`). Health endpoints live at `/health` and `/health/ready` so container orchestrators and load balancers can probe fixed paths.
2. **Serialization:** UUIDs are serialized as strings and timestamps as ISO-8601 UTC ending in `Z` via the `UTCTimestamp` Pydantic serializer.
3. **Pagination:** `GET /api/v1/conversations` uses `page` (default `1`, min `1`) and `page_size` (default `20`, range `1..100`), returning `{items, page, page_size, total}` sorted by `updated_at DESC, id DESC`.
4. **Error envelope:** Centralized handlers in `app/core/errors.py` format `AppError`, `StarletteHTTPException`, `RequestValidationError`, and unhandled exceptions as:
   ```json
   {
     "error": {
       "code": "MACHINE_READABLE_CODE",
       "message": "Safe human-readable message."
     }
   }
   ```
   Validation errors (`422`) add sanitized `details: [{field, message}]` without echoing raw rejected payload values.
5. **System prompt policy:** `ChatRequest.system_prompt` and `CreateAndChatRequest.system_prompt` are accepted by schema but rejected with `403 SYSTEM_PROMPT_OVERRIDE_DISABLED` when non-empty unless `ALLOW_SYSTEM_PROMPT_OVERRIDE=true`.
6. **Provider error mapping:**
   - Missing configuration, auth failures (`401`/`403`), rate limits (`429`), network errors, and upstream `5xx` → `503 Service Unavailable`.
   - Timeouts → `504 Gateway Timeout`.
   - Invalid JSON, unexpected `4xx`, or empty content → `502 Bad Gateway`.
7. **Readiness semantics:** `GET /health/ready` checks database connectivity (`SELECT 1`) and returns `503` if unavailable. It intentionally does not validate AI provider credentials so local/mock and degraded-provider environments remain cleanly observable.
8. **Correlation IDs:** Middleware accepts a validated `X-Request-ID` header or generates a UUID4 and echoes it on every response.

## Alternatives Considered

- **Returning FastAPI's default `{"detail": ...}` format:** Works out of the box but is inconsistent across validation errors vs HTTP exceptions and lacks stable machine-readable error `code` fields.
- **Allowing `system_prompt` overrides by default:** Flexible for power users, but unsafe for public or semi-trusted clients because it lets callers bypass application instructions.
- **Mapping upstream `429` directly to HTTP `429`:** Reasonable, but the brief specifies `503` for temporary upstream unavailability; returning `503` with `code: "AI_PROVIDER_RATE_LIMITED"` clearly distinguishes upstream throttling from client-side rate limiting added later.

## Consequences / Trade-offs

- **Pros:** Predictable client error handling; safe defaults; full agreement between handlers, Pydantic models, and OpenAPI schema.
- **Cons:** Offset pagination slows down at very deep page numbers (can migrate to cursor pagination in a future `/api/v2` or additive query parameter if needed).
