# MediMatch Backend

This directory contains all Python server-side code, including the AI engine.

The FastAPI application includes registration, JWT login, current-user lookup,
and a protected chat adapter to the existing LangGraph engine. From this directory:

```powershell
uv run uvicorn medimatch.server:app --reload --host 127.0.0.1 --port 8000
```

Start the React client separately in ../frontend/web. See
[web chat startup and acceptance](../docs/web-ai-chat.md) for instructions and
known AI limitations. Keep the existing .env settings. Chat state is temporary,
owner-scoped process memory, so use one worker.

The legacy Streamlit prototype remains available independently:

```powershell
uv sync
uv run streamlit run ../frontend/legacy_streamlit/app.py
```

Run the existing tests with:

```powershell
uv run python -m unittest discover -s tests -v
```

The web adapter does not change the AI workflow, prompts, retrieval or tools.
