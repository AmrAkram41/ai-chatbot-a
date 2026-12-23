# Configuration

All runtime configuration is managed through `app/core/config.py` using **pydantic-settings**. Settings are read from process environment variables first, falling back to a local `.env` file in the repository root. Never commit a real `.env` file.

## Environment variables

| Variable | Type | Default | Required | Description / Example |
| --- | --- | --- | --- | --- |
| `APP_NAME` | `str` | `AI Chatbot API` | No | Display title used in OpenAPI/Swagger docs and startup logs. |
| `APP_ENV` | `development \| staging \| production \| test` | `development` | No | Runtime environment. Disallows `*` in `CORS_ORIGINS` when set to `production`. |
| `DEBUG` | `bool` | `false` | No | Enables FastAPI debug mode. Keep `false` in production. |
| `API_V1_PREFIX` | `str` | `/api/v1` | No | Prefix mounted for conversation and chat routes. Normalized to start with `/` and omit trailing `/`. |
| `CORS_ORIGINS` | `list[str]` (CSV or JSON array) | `http://localhost:3000,http://127.0.0.1:3000` | No | Allowed browser origins for CORS. Example: `https://app.example.com,https://admin.example.com` or `["https://app.example.com"]`. Empty disables CORS middleware. |
| `DATABASE_URL` | `str` | `sqlite+aiosqlite:///./chatbot.db` | No | Async SQLAlchemy URL. PostgreSQL example: `postgresql+asyncpg://user:pass@localhost:5432/chatbot`. |
| `AI_PROVIDER` | `mock \| openai_compatible` | `mock` | No | Active AI backend selected by `app/ai/factory.py`. |
| `AI_BASE_URL` | `str` | `https://api.openai.com/v1` | When `AI_PROVIDER=openai_compatible` | Base URL for OpenAI-compatible REST API. Provider posts to `{AI_BASE_URL}/chat/completions`. |
| `AI_API_KEY` | `SecretStr \| None` | `None` | When `AI_PROVIDER=openai_compatible` | Bearer API key. Wrapped in `SecretStr` so it is masked in representations and never logged. |
| `AI_MODEL` | `str` | `""` | When `AI_PROVIDER=openai_compatible` | Model identifier sent to the upstream provider (e.g. `gpt-4o-mini`). For `mock`, defaults to `mock-chatbot-v1` when empty. |
| `AI_TIMEOUT_SECONDS` | `float` (`> 0`, `<= 300`) | `30.0` | No | Explicit HTTPX request timeout in seconds for outbound AI provider requests. |
| `SYSTEM_PROMPT` | `str` | `You are a helpful, clear, and accurate AI assistant.` | No | Default system instruction prepended to every AI provider request. Never persisted or returned by history endpoints. |
| `ALLOW_SYSTEM_PROMPT_OVERRIDE` | `bool` | `false` | No | Controls whether callers may pass a non-empty `system_prompt` in chat requests. Disabled by default for safety and predictability. |
| `MAX_MESSAGE_CHARS` | `int` (`1..100000`) | `10000` | No | Maximum character count for user messages (and `system_prompt` if overrides are enabled). |
| `MAX_CONTEXT_MESSAGES` | `int` (`1..200`) | `20` | No | Maximum total non-system messages (prior history + current user message) sent per AI provider call. |
| `MAX_CONVERSATION_TITLE_CHARS` | `int` (`10..255`) | `120` | No | Maximum character count allowed for conversation titles (and auto-generated titles). |
| `LOG_LEVEL` | `DEBUG \| INFO \| WARNING \| ERROR \| CRITICAL` | `INFO` | No | Minimum severity for structured JSON logs on stdout. |

## Mock vs real provider configuration

### Mock provider (default)

No API key or internet connection is required:

```dotenv
AI_PROVIDER=mock
AI_MODEL=
```

`MockAIProvider` returns deterministic replies of the form:
`[mock] You said: <message> (turn context messages: <count>)`

### OpenAI-compatible provider

Configure any endpoint implementing `POST {AI_BASE_URL}/chat/completions`:

```dotenv
AI_PROVIDER=openai_compatible
AI_BASE_URL=https://api.openai.com/v1
AI_API_KEY=your-api-key-here
AI_MODEL=gpt-4o-mini
AI_TIMEOUT_SECONDS=30
```

> **Startup behavior when credentials are missing:** The application intentionally starts even if `AI_PROVIDER=openai_compatible` and `AI_API_KEY` or `AI_MODEL` is empty. When a chat endpoint is called, it returns HTTP `503` with error code `AI_PROVIDER_NOT_CONFIGURED` rather than crashing at boot.

## Security notes

- `AI_API_KEY` is never logged or echoed in error responses.
- `ALLOW_SYSTEM_PROMPT_OVERRIDE=false` prevents untrusted clients from overriding server instructions.
- When `APP_ENV=production`, configuring `CORS_ORIGINS=*` fails fast at startup with a validation error.
