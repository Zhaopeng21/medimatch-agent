# MediMatch Backend

This directory contains all Python server-side code, including the AI engine.

The FastAPI application includes registration, JWT login, current-user lookup,
and a protected chat adapter to the existing LangGraph engine. From this directory:

```powershell
uv run uvicorn medimatch.server:app --reload --host 127.0.0.1 --port 8000
```

Start the React client separately in ../frontend/web. See
the [product requirements baseline](../docs/MediMatch-PRD-v1.md) for the current
scope and acceptance criteria. Keep real local secrets in the ignored `.env`.

The default development mode keeps temporary chat state in one FastAPI process.
When a Redis service is available, enable shared 30-minute sessions and request
rate limiting in `.env`:

```dotenv
REDIS_URL=redis://127.0.0.1:6379/0
CHAT_SESSION_BACKEND=redis
RATE_LIMIT_ENABLED=true
```

Redis mode supports multiple FastAPI workers. Raw medical conversations remain
outside PostgreSQL and expire automatically. The Redis deployment must be private
and configured without disk persistence; the local Compose Redis service enforces
that boundary.

Every HTTP response includes `X-Request-ID` and `X-Process-Time`. Application logs
are structured JSON and record only operational metadata such as routes, status,
stage names, durations and error types. Agent messages, symptoms, prompts, tokens
and provider error text are deliberately excluded. Chat clients send a stable
`message_id`; Redis keeps its short-lived processing/result state so an interrupted
browser request can be retried without invoking the Agent twice. See
[reliability and observability](../docs/reliability.md).

From the repository root, Docker Compose builds this backend once and reuses the
same image for the one-shot Alembic migration and the FastAPI service. Compose
enables Redis sessions and rate limiting automatically:

```powershell
docker compose up --build
```

Run the existing tests with:

```powershell
uv run python -m pytest
```

The React client uses the FastAPI chat adapter; the backend owns the Agent,
retrieval, tools and short-lived conversation state.
