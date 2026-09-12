# MediMatch historical development roadmap

> Status: historical execution record through the earlier engineering stages.
> Since 2026-09-12, the authoritative requirements and current delivery order are
> defined in [MediMatch-PRD-v1.md](../MediMatch-PRD-v1.md). This file no longer
> overrides the PRD.

This document records the previously agreed development sequence. Preserve it
for project history; use the current PRD for new scope and acceptance decisions.

## Fixed product boundary

- Keep the product focused on New Zealand healthcare navigation.
- Keep the current RAG dataset, catalogue build, FAISS index, and Agent knowledge
  pipeline frozen during the ordinary full-stack stages.
- Do not build an AI/RAG administration console unless the user explicitly
  changes this decision.
- Continue the privacy boundary: do not persist raw medical chats, symptoms, or
  inferred health profiles in PostgreSQL by default.

## Development order

### 1. Complete ordinary user CRUD

Status: completed on 2026-09-01.

- User profile update.
- Password change.
- Account deactivation/deletion flow.
- Medicine favourites: create, list/search, and remove.
- User feedback submission and personal feedback status.

### 2. Complete ordinary admin feedback operations

Status: completed on 2026-09-01.

- List and search feedback.
- Filter by status and type.
- Mark feedback as pending, in progress, or resolved.
- Remove spam or invalid feedback.
- Keep privileged actions auditable.

### 3. Add Redis for temporary sessions and rate limiting

Status: completed in code on 2026-09-02. The local Redis service will be
provisioned and persistence will be disabled in Docker Compose during stage 4.

- Move temporary Agent conversation state from one-process memory to Redis.
- Retain the 30-minute TTL and non-persistent privacy model.
- Add request rate limiting and appropriate short-lived caching.
- Do not move raw medical conversations into PostgreSQL.

### 4. Add Docker Compose

Status: completed and verified with Docker Desktop on 2026-09-02.

- PostgreSQL.
- Redis.
- FastAPI backend.
- Web frontend.
- Environment configuration, health checks, networking, and persistent database
  volume.

### 5. Improve logs, timeouts, retries, and Agent reliability

Status: completed in code on 2026-09-03. Request correlation, privacy-safe JSON
logs, stage timings, bounded provider retries and Redis-backed chat idempotency
are covered by automated tests.

- Request IDs and structured logs without raw medical text.
- Per-stage latency for memory, triage, routing, RAG, model, and map tools.
- Timeouts, bounded retries, and safe fallbacks.
- Prevent duplicate submissions and accidental context loss.

### 6. Add frozen-system RAG and Agent evaluation

- Evaluate the current fixed dataset and index without expanding the knowledge
  source first.
- Test retrieval relevance, no-match behaviour, red-flag routing, citation
  support, unsafe output rate, and latency.
- Maintain a reproducible evaluation dataset and report.

### 7. Add CI automation

- Backend tests.
- Frontend tests and lint.
- Frontend production build.
- Migration consistency checks.
- Run on every relevant GitHub push or pull request.

### 8. Finish README and interview/demo materials

- Architecture diagram and database ER diagram.
- User and admin screenshots.
- Agent and RAG workflow explanation.
- Privacy and safety boundaries.
- One-command startup instructions.
- API examples, test results, known limitations, and future work.
- A short end-to-end demonstration script/video.

## Explicitly deferred

- Model fine-tuning or SFT.
- Multi-Agent collaboration for its own sake.
- Kubernetes.
- Complex message queues.
- Large-scale medical dataset expansion.
- RAG data import/review/rebuild administration.
- Permanent storage of medical conversations.
