# Reliability and observability

## Request correlation

Every response carries `X-Request-ID` and `X-Process-Time`. A client may provide
an `X-Request-ID` containing 1-64 letters, digits, underscores or hyphens;
otherwise the API generates one. Error reports can reference this ID without
copying medical text into tickets or logs.

## Privacy-safe structured logs

MediMatch application logs are JSON events. Allowed operational fields include
the route, method, status code, stage name, duration, retry attempt, result count
and exception class. Never add message text, patient context, prompts, model
output, credentials, tokens or third-party exception messages to these events.

Agent timing events cover memory, triage, tool routing, medicine handling, map
tools and general fallback. RAG retrieval and medicine-selection model calls also
emit their own duration events.

## Bounded external calls

Groq model calls use configured timeouts and bounded SDK retries. Google Places
retries only connection errors, timeouts, HTTP 429 and HTTP 5xx responses. Other
provider failures return a safe user-facing fallback. Urgent-care fallbacks always
retain the instruction to call 111 for life-threatening emergencies.

Configuration defaults:

```dotenv
AI_MODEL_TIMEOUT_SECONDS=45
AI_MODEL_MAX_RETRIES=1
GOOGLE_MAPS_TIMEOUT_SECONDS=10
GOOGLE_MAPS_MAX_RETRIES=1
LOG_LEVEL=INFO
```

## Chat idempotency

The web client sends one UUID `message_id` for each user message and reuses that
ID when retrying an interrupted request. Redis atomically claims a short-lived
key before Agent execution and caches the completed response for five minutes.
Another worker receiving the same message returns the cached result rather than
calling the model again. Reusing an ID with different text is rejected.

Idempotency keys contain a SHA-256 digest instead of raw user or message IDs. The
temporary cached response has the same non-persistent privacy boundary as the
Redis conversation and never enters PostgreSQL.

```dotenv
CHAT_IDEMPOTENCY_TTL_SECONDS=300
```

## Verification

Run the complete backend and frontend checks:

```powershell
cd "D:\AI project\Medimatch\backend"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider

cd "D:\AI project\Medimatch\frontend\web"
pnpm.cmd test
pnpm.cmd lint
pnpm.cmd build
```

With Docker running, send one chat message and inspect only metadata logs:

```powershell
cd "D:\AI project\Medimatch"
docker compose logs --tail 100 backend
```

Do not print Redis session or idempotency values because they temporarily contain
medical responses and structured patient context.
