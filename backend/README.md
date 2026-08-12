# MediMatch Backend

This directory contains all Python server-side code, including the AI engine.

The current runnable application is the legacy Streamlit prototype. From this
directory, install dependencies and run it with:

```powershell
uv sync
uv run streamlit run ../frontend/legacy_streamlit/app.py
```

Run the existing tests with:

```powershell
uv run python -m unittest discover -s tests -v
```

`medimatch/server.py` is reserved for the future FastAPI entry point. The HTTP
API has intentionally not been introduced during this structure-only migration.
