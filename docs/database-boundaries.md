# MediMatch database boundaries

## PostgreSQL: ordinary application data

PostgreSQL is the system of record for accounts and ordinary back-office data.

- `users`: login identity, password hash, display name, active status, and role.
- `admin_audit_logs`: privileged account status changes.
- Future ordinary-business tables: favourites and user feedback.

MediMatch does not store raw symptom messages, medical conversations, or inferred
health profiles in PostgreSQL by default.

## Frozen AI data pipeline

The current NZ catalogue JSON and FAISS index remain unchanged. The admin API has
no endpoint for adding, editing, deleting, importing, reviewing, or rebuilding AI
knowledge. The medicine count on the dashboard is read-only.

## Admin v1 scope

- View account totals.
- Search and list users.
- Deactivate or reactivate another user.
- View an audit trail of those actions.
- View the current read-only medicine-record count.

Administrator accounts are promoted from the local terminal. Public registration
always creates an ordinary `user` role.
