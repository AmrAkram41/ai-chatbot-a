# Deployment Guide

> **Important security warning:** This repository implements a single-user/local backend foundation. It is **not safe to expose directly to the public internet** until authentication, authorization, ownership isolation, rate limiting, HTTPS termination, monitoring, and deployment hardening are added.

## Docker deployment (local / single-node)

### Build and run with Docker Compose

```bash
docker compose up --build
```

By default, `docker-compose.yml`:
- Builds the non-root `python:3.12-slim` image defined in `Dockerfile`.
- Mounts a persistent named volume `sqlite_data` at `/app/data` (`DATABASE_URL=sqlite+aiosqlite:////app/data/chatbot.db`).
- Runs `alembic upgrade head` automatically before starting Uvicorn.
- Configures a container health check against `GET /health/ready`.
- Uses `AI_PROVIDER=mock` unless overridden via environment variables or `.env`.

### Build and run with plain Docker

```bash
docker build -t ai-chatbot-api:local .
docker run --rm -p 8000:8000 \
  -e AI_PROVIDER=mock \
  -e DATABASE_URL=sqlite+aiosqlite:////app/data/chatbot.db \
  -v ai_chatbot_data:/app/data \
  ai-chatbot-api:local
```

### Passing a real AI provider to Docker

Never bake API keys into the `Dockerfile` or image layers. Pass them at runtime:

```bash
docker run --rm -p 8000:8000 \
  -e APP_ENV=production \
  -e AI_PROVIDER=openai_compatible \
  -e AI_BASE_URL=https://api.openai.com/v1 \
  -e AI_API_KEY="your-secret-key" \
  -e AI_MODEL=gpt-4o-mini \
  -e CORS_ORIGINS="https://your-frontend.example.com" \
  -e DATABASE_URL="postgresql+asyncpg://user:pass@db-host:5432/chatbot" \
  ai-chatbot-api:local
```

## Production environment variables

| Variable | Recommended production value |
| --- | --- |
| `APP_ENV` | `production` |
| `DEBUG` | `false` |
| `CORS_ORIGINS` | Explicit trusted frontend origin(s), never `*` (startup rejects `*` in production). |
| `DATABASE_URL` | Managed PostgreSQL (`postgresql+asyncpg://...`) with TLS enabled. |
| `AI_PROVIDER` | `openai_compatible` |
| `AI_BASE_URL` | Verified HTTPS provider endpoint. |
| `AI_API_KEY` | Injected via secret manager (AWS Secrets Manager, GCP Secret Manager, Vault, etc.). |
| `AI_MODEL` | Explicit pinned model ID. |
| `AI_TIMEOUT_SECONDS` | Explicit bounded timeout (e.g. `20`–`45`). |
| `ALLOW_SYSTEM_PROMPT_OVERRIDE` | `false` |
| `LOG_LEVEL` | `INFO` |

## Database migrations in production

Run migrations as a dedicated release/init step before rolling out new application replicas rather than concurrently inside every replica container:

```bash
alembic upgrade head
```

## Production readiness checklist

- [ ] **Authentication & authorization** (JWT/OAuth2/API keys) added — **not implemented**
- [ ] **Per-user conversation ownership isolation** enforced in repositories — **not implemented**
- [ ] **Rate limiting & request quotas** (per IP/user/token) at gateway or app layer — **not implemented**
- [ ] **HTTPS / TLS termination** via reverse proxy (Nginx, Caddy, cloud load balancer) — **external infra**
- [ ] **Secrets management** (never `.env` files committed or secrets in container images)
- [ ] **Restricted `CORS_ORIGINS`** (no wildcards; startup validation already enforces this in `production`)
- [ ] **PostgreSQL with automated backups & tested restore procedure**
- [ ] **Centralized log aggregation & PII redaction review** (JSON stdout logs with `request_id` are already implemented)
- [ ] **Metrics & alerting** (latency, error rate, provider timeout/429 rate) — **not implemented**
- [ ] **Multi-worker / Gunicorn + UvicornWorker or container autoscaling tuning** — **not configured**
