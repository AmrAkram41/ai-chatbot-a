# Development Guide

## Prerequisites

- Python **3.11** or newer
- `pip`
- Optional: Docker Desktop / Docker Engine for container builds

## Local setup

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
alembic upgrade head
```

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
```

## Running the API locally

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## Testing, linting, and formatting

All checks are configured in `pyproject.toml`:

```bash
# Run automated tests (isolated temporary SQLite DB, no real AI API calls)
pytest

# Run tests with verbose output
pytest -v

# Lint with Ruff
ruff check .

# Check formatting without modifying files
ruff format --check .

# Auto-format code
ruff format .
```

## Database migrations

```bash
# Apply migrations to an empty or outdated database
alembic upgrade head

# Create a new migration after updating models in app/db/models/
alembic revision --autogenerate -m "add_example_column"

# Inspect current schema version
alembic current
```

## How to add a new AI provider

1. Create a module under `app/ai/` (for example `app/ai/custom_provider.py`).
2. Implement the `AIProvider` protocol from `app/ai/base.py`:
   - `provider_name` property returning a short identifier string.
   - `model_name` property returning the active model name.
   - `async def generate_reply(self, messages: list[dict[str, str]]) -> str`.
3. Map provider-specific errors to the existing exceptions in `app/core/errors.py` (`AIProviderNotConfiguredError`, `AIProviderAuthError`, `AIProviderRateLimitError`, `AIProviderTimeoutError`, `AIProviderUnavailableError`, `AIProviderBadResponseError`). Never log API keys, auth headers, or raw sensitive payloads.
4. Register the provider name in:
   - `Settings.ai_provider` Literal type in `app/core/config.py`
   - `create_ai_provider()` in `app/ai/factory.py`
5. Add unit tests using a mocked transport (no real network calls) in `tests/`.
6. Update `.env.example`, `docs/configuration.md`, and `README.md`.

## How to add a new endpoint

1. Define request/response Pydantic v2 schemas in `app/schemas/`.
2. Add or extend repository queries in `app/repositories/` (keep SQL out of routes).
3. Implement orchestration/business logic in `app/services/`.
4. Add the FastAPI route handler in `app/api/v1/endpoints/` with `summary`, `description`, `response_model`, `status_code`, and documented `responses`.
5. Include the router in `app/api/v1/router.py` if it is a new module.
6. Add integration tests in `tests/`.
7. Update `docs/api-reference.md` and `README.md` to match the generated `/openapi.json` schema.

## Debugging tips

- Pass a custom `X-Request-ID` header (e.g., `curl -H "X-Request-ID: debug-001" ...`) and filter stdout JSON logs by `"request_id": "debug-001"`.
- Set `LOG_LEVEL=DEBUG` locally for additional diagnostics (`httpx`/`httpcore` remain at `WARNING` to avoid leaking outbound headers).
- Inspect `GET /openapi.json` to verify generated schemas and error responses.
