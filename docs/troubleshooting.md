# Troubleshooting

## Python command opens the Microsoft Store or is not found (Windows)

**Symptom:** Running `python --version` fails with an access error or opens the Microsoft Store.

**Fix:** Install Python 3.11+ from [python.org](https://www.python.org/downloads/) or via `winget install Python.Python.3.12`, ensure **Add python.exe to PATH** is checked, and restart your terminal.

## `alembic upgrade head` fails with `No module named 'app'`

**Symptom:** Running Alembic outside the project root cannot import `app.core.config`.

**Fix:** Run `alembic upgrade head` from inside the `ai-chatbot-api/` directory with the virtual environment activated (`alembic.ini` sets `prepend_sys_path = .`).

## `sqlalchemy.exc.InvalidRequestError` or missing `aiosqlite` / `asyncpg`

**Symptom:** Engine initialization fails when loading `DATABASE_URL`.

**Fix:**
- Ensure `DATABASE_URL` uses an async driver prefix (`sqlite+aiosqlite:///` or `postgresql+asyncpg://`).
- For SQLite, verify `pip install -r requirements.txt` succeeded.
- For PostgreSQL, install the optional driver: `pip install "asyncpg>=0.30.0,<1.0.0"`.

## `GET /health/ready` returns `503` with `"database": "unavailable"`

**Fix:**
- Check that `DATABASE_URL` is valid and the target database directory exists and is writable (for SQLite).
- Confirm the database server is running and reachable (for PostgreSQL).
- Run `alembic upgrade head` if the database has not been initialized yet.

## Deleting a conversation leaves orphaned messages in SQLite

**Symptom:** Direct SQLite tools deleting rows do not cascade.

**Fix:** The API enables `PRAGMA foreign_keys=ON` on every SQLite connection in `app/db/session.py`, so deletions through the API cascade automatically. If deleting rows manually via `sqlite3`, run `PRAGMA foreign_keys = ON;` first.

## Chat endpoint returns `503 AI_PROVIDER_NOT_CONFIGURED`

**Symptom:** Application starts cleanly, but `POST /api/v1/chat` or `POST /api/v1/chat/{conversation_id}` returns `503`.

**Fix:**
- For local testing without credentials, set `AI_PROVIDER=mock` in `.env`.
- For a real provider, set all three required values: `AI_BASE_URL`, `AI_API_KEY`, and `AI_MODEL`.

## Chat endpoint returns `503 AI_PROVIDER_AUTH_FAILED`

**Fix:**
- Verify `AI_API_KEY` is valid, active, and has no stray quotes or whitespace.
- Confirm `AI_BASE_URL` points to the right provider endpoint and account.

## Chat endpoint returns `503 AI_PROVIDER_RATE_LIMITED`

**Fix:** Your upstream provider returned HTTP `429`. Wait and retry, or check your provider quota/rate-limit tier.

## Chat endpoint returns `504 AI_PROVIDER_TIMEOUT`

**Fix:**
- Increase `AI_TIMEOUT_SECONDS` (up to `300`).
- Verify network connectivity to `AI_BASE_URL`.
- Check whether `MAX_CONTEXT_MESSAGES` is sending larger prompts than needed.

## Chat endpoint returns `502 AI_PROVIDER_BAD_RESPONSE`

**Fix:**
- Ensure `AI_BASE_URL` ends at the API base path (e.g. `https://api.openai.com/v1`), **not** `/chat/completions`, since the adapter appends `/chat/completions`.
- Ensure the upstream server returns OpenAI-compatible JSON containing `choices[0].message.content`.

## Chat endpoint returns `403 SYSTEM_PROMPT_OVERRIDE_DISABLED`

**Fix:** By default, callers cannot override `SYSTEM_PROMPT`. Omit `system_prompt` (or pass `null`), or set `ALLOW_SYSTEM_PROMPT_OVERRIDE=true` only in trusted environments.

## Startup fails with `Wildcard '*' in CORS_ORIGINS is not allowed when APP_ENV=production`

**Fix:** Replace `*` with explicit trusted origin URLs in `CORS_ORIGINS` (for example `CORS_ORIGINS=https://app.example.com`).

## `pytest` fails with async fixture errors

**Fix:** Ensure `pytest-asyncio` is installed from `requirements.txt` and `pyproject.toml` contains `asyncio_mode = "auto"`.
