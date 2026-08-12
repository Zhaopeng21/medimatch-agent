# MediMatch

MediMatch is an AI-assisted medical triage and healthcare navigation prototype
for New Zealand. It is currently a technical demonstration, not a clinical
diagnostic product.

## Repository boundaries

```text
frontend/                 User interfaces only
  legacy_streamlit/       Current Streamlit prototype
  web/                    Future React + TypeScript client

backend/                  All Python server-side code
  medimatch/api/          Future FastAPI HTTP routes
  medimatch/services/     Application business orchestration
  medimatch/database/     Future persistence layer
  medimatch/core/         Configuration and shared backend concerns
  medimatch/ai/           LangGraph, prompts, RAG, and AI tools
  data/                   Runtime and pipeline medicine data
  scripts/                Data and vector-index build scripts
  tests/                  Backend and AI tests

docs/                     Engineering journal and project documentation
```

The AI engine is part of the backend. The frontend must access it through the
future FastAPI HTTP API rather than importing Python AI modules directly.

## Current technology

- Python 3.11 and uv
- LangGraph and LangChain
- Groq LLM
- FAISS and Hugging Face embeddings
- Streamlit legacy UI

FastAPI, PostgreSQL, and React have not been introduced yet.

## Local setup

Create a root `.env` file based on `.env.example`, then work from the backend
directory:

```powershell
cd backend
uv sync
```

Run the current Streamlit prototype:

```powershell
uv run streamlit run ../frontend/legacy_streamlit/app.py
```

Run tests:

```powershell
uv run python -m unittest discover -s tests -v
```

Rebuild the NZ medicine catalog when its source data changes:

```powershell
uv run python scripts/build_ingredient_candidates.py
uv run python scripts/build_nz_medicine_catalog.py
```
