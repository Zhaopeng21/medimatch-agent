# MediMatch Backend

This directory contains all Python server-side code, including the AI engine.

The FastAPI application includes registration, JWT login, current-user lookup,
and a protected chat adapter to the existing LangGraph engine. From this directory:

```powershell
uv run uvicorn medimatch.server:app --reload --host 127.0.0.1 --port 8000
```

Start the React client separately in ../frontend/web. See
[web chat startup and acceptance](../docs/web-ai-chat.md) for instructions and
known AI limitations. Keep the existing .env settings.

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

From the repository root, Docker Compose builds this backend once and reuses the
same image for the one-shot Alembic migration and the FastAPI service. Compose
enables Redis sessions and rate limiting automatically:

```powershell
docker compose up --build
```

The legacy Streamlit prototype remains available independently:

```powershell
uv sync
uv run streamlit run ../frontend/legacy_streamlit/app.py
```

Run the existing tests with:

```powershell
uv run python -m pytest
```

The web adapter does not change the AI workflow, prompts, retrieval or tools.
