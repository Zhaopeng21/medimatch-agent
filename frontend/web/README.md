# MediMatch Web Client

React and TypeScript frontend for the MediMatch healthcare navigation service.

## Current account flow

- Create an account with an email, password, and optional display name.
- Sign in and receive a short-lived JWT access token.
- Restore the signed-in user through the protected `/api/v1/users/me` endpoint.
- Sign out by clearing the browser-session token.

The frontend stores the access token only in `sessionStorage`. It does not save
symptoms or raw medical conversations.

## Local development

Copy `.env.example` to `.env`, start the FastAPI backend on port 8000, then run:

```powershell
pnpm install
pnpm dev
```

Open `http://localhost:3000`.

## Quality checks

```powershell
pnpm lint
pnpm build
```
