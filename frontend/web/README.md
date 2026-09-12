# MediMatch Web Client

React and TypeScript frontend for the MediMatch healthcare navigation service.

## Docker

The production Vinext build is containerized with Node 24, pnpm 11.19.0 and the
existing Wrangler runtime. Start it together with the backend, PostgreSQL and
Redis from the repository root:

```powershell
docker compose up --build
```

The browser-facing API URL is compiled from `FRONTEND_API_URL` and defaults to
`http://127.0.0.1:8000` for local Compose use.

## Current account flow

- Create an account with an email, password, and optional display name.
- Sign in and receive a short-lived JWT access token.
- Restore the signed-in user through the protected `/api/v1/users/me` endpoint.
- Sign out by clearing the browser-session token.

The frontend stores the access token only in `sessionStorage`. After sign-in,
Open health navigator connects to the existing LangGraph engine through the
JWT-protected FastAPI chat endpoint. It supports follow-up questions, triage
state, safe map/medicine links and clearing the conversation.

Chat and symptom context are temporary rather than permanently stored in
PostgreSQL. The backend uses owner-scoped Redis sessions with a 30-minute idle
expiry. See [the archived web chat implementation notes](../../docs/history/web-ai-chat.md)
for the original acceptance steps and historical design decisions.

## Local development

Copy `.env.example` to `.env`, start the FastAPI backend on port 8000, then run:

```powershell
pnpm.cmd install
pnpm.cmd dev
```

Open `http://localhost:3000`.

## Quality checks

```powershell
pnpm.cmd lint
pnpm.cmd test
pnpm.cmd build
```
