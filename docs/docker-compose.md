# MediMatch Docker Compose operation

## What the stack contains

`compose.yaml` creates one private project network and five services:

```text
Browser -> frontend:3000 -> backend:8000
                              |-> postgres:5432
                              |-> redis:6379
                 migrate ----|
```

Only ports 3000 and 8000 are published, and only on the local loopback address.
PostgreSQL and Redis are reachable only by containers on the private Compose
network.

## Configuration

Keep secrets out of Git. Compose reads the existing ignored files in this order:

1. `backend/.env` for JWT and backend-local configuration.
2. Root `.env` for Groq and Google API keys.
3. Explicit Compose values override database and Redis hostnames inside containers.

The root `.env.example` documents optional local database names and the browser
API URL. The checked-in examples contain placeholders only.

## Start and inspect

Docker Desktop must be installed and running. From the repository root:

```powershell
cd "D:\AI project\Medimatch"
docker compose up --build
```

The first backend build can be large because the frozen AI stack includes
PyTorch, FAISS and sentence-transformer dependencies. Later builds reuse Docker
layers and the named Hugging Face model cache.

Open:

- Web application: <http://127.0.0.1:3000>
- FastAPI documentation: <http://127.0.0.1:8000/docs>
- FastAPI liveness: <http://127.0.0.1:8000/health>

In a second terminal, inspect service health:

```powershell
docker compose ps
docker compose logs --tail 100 migrate backend frontend
```

`migrate` should finish successfully and exit with code 0. It is not expected to
remain running. The other four services should become healthy.

## Verify Redis is active

After logging in and sending an AI message:

```powershell
docker compose exec redis redis-cli --scan --pattern "medimatch:*"
docker compose exec redis redis-cli CONFIG GET save
docker compose exec redis redis-cli CONFIG GET appendonly
```

The scan should show temporary session, owner or rate-limit keys. Do not print
session values because they may contain medical text. `save` should be empty and
`appendonly` should be `no`.

The backend receives these Compose-only settings:

```dotenv
REDIS_URL=redis://redis:6379/0
CHAT_SESSION_BACKEND=redis
RATE_LIMIT_ENABLED=true
```

## Data lifecycle

- `postgres_data` is a named volume. Users, favourites, feedback and audit logs
  survive ordinary container recreation.
- Redis uses a 128 MB memory limit, TTL eviction, a temporary filesystem and no
  RDB/AOF persistence. Raw AI conversation state is not written to a Docker
  volume and expires after 30 minutes of inactivity.
- `huggingface_cache` stores downloaded public model files only; it does not store
  user conversations.

Ordinary shutdown preserves PostgreSQL:

```powershell
docker compose down
```

The following command is destructive and should not be used for normal shutdown:

```powershell
docker compose down --volumes
```

It deletes the PostgreSQL and model-cache volumes. Recovering PostgreSQL data then
requires a backup.

## Startup guarantees

Compose waits for PostgreSQL and Redis health checks. The one-shot migration then
runs `alembic upgrade head`; FastAPI starts only after it exits successfully, and
the frontend starts only after FastAPI passes its health check. This prevents a
usable-looking web page from appearing while its dependencies are still missing.

## Troubleshooting

- If `docker` is not recognized, install or start Docker Desktop and open a new
  PowerShell window.
- If port 3000 or 8000 is occupied, stop the earlier local frontend or backend
  before starting Compose.
- If `migrate` exits non-zero, inspect `docker compose logs migrate`; do not bypass
  the migration by starting the backend alone.
- If the first AI request is slow, inspect backend logs and allow the public
  embedding model to finish downloading into `huggingface_cache`.
- Never publish PostgreSQL port 5432 or Redis port 6379 to the public internet.
