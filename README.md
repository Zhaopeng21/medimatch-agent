# MediMatch

MediMatch is an AI-assisted medical triage and healthcare navigation prototype
for New Zealand. It combines a React/Vinext web client, FastAPI, PostgreSQL,
Redis, LangGraph, RAG, Groq and Google Maps. It is a technical demonstration,
not a clinical diagnostic product.

## Requirements baseline

The authoritative product scope, requirement IDs, acceptance criteria, delivery
milestones and change process are defined in
[`docs/MediMatch-PRD-v1.md`](docs/MediMatch-PRD-v1.md). Historical day logs and
older roadmaps record development history but do not override that baseline.

## Docker Compose startup

The complete local stack is defined in `compose.yaml`:

- `postgres`: persistent ordinary business data.
- `redis`: non-persistent 30-minute AI sessions, locks and rate-limit counters.
- `migrate`: one-shot Alembic database migration.
- `backend`: FastAPI with two workers.
- `frontend`: the production Vinext build served by Wrangler.

Keep real API keys in the ignored root `.env` and authentication/database values
in the ignored `backend/.env`, then run:

```powershell
docker compose up --build
```

Open <http://127.0.0.1:3000>. API docs are available at
<http://127.0.0.1:8000/docs>. See [Docker Compose operation](docs/docker-compose.md)
for verification, shutdown and data-lifecycle details.

## Repository boundaries

```text
frontend/                 User interfaces only
  web/                    React + TypeScript client

backend/                  All Python server-side code
  medimatch/api/          FastAPI HTTP routes
  medimatch/services/     Application business orchestration
  medimatch/database/     PostgreSQL models and persistence
  medimatch/core/         Configuration and shared backend concerns
  medimatch/ai/           LangGraph, prompts, RAG, and AI tools
  data/                   Runtime and pipeline medicine data
  scripts/                Data and vector-index build scripts
  tests/                  Backend and AI tests

docs/                     Engineering journal and project documentation
```

The AI engine is part of the backend. The frontend accesses it through FastAPI
rather than importing Python AI modules directly.

## Current technology

- Python 3.11 and uv
- LangGraph and LangChain
- Groq LLM
- FAISS and Hugging Face embeddings
- FastAPI and PostgreSQL
- Redis temporary sessions and rate limiting
- React, TypeScript and Vinext
- Docker Compose

Historical experiments are kept outside the runtime application under
`experiments/`.

## Local setup

Create a root `.env` file based on `.env.example`, then work from the backend
directory:

```powershell
cd backend
uv sync
```

Run backend tests:

```powershell
uv run python -m pytest
```

Rebuild the NZ medicine catalog when its source data changes:

```powershell
uv run python scripts/build_ingredient_candidates.py
uv run python scripts/build_nz_medicine_catalog.py
```
