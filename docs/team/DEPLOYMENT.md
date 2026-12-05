# Deployment Role Guide

## Your area

Own production environment values and secrets, proxy/TLS/secret-manager
configuration, staging and production migration execution, and
`docs/DEPLOYMENT_HANDOFF.md`.

## How it works now

The deployment requirements and environment-variable source of truth are in
[deployment handoff section A](../DEPLOYMENT_HANDOFF.md#a-backend-environment-variables).
That handoff also covers same-origin routing, cookies, My-SUKA registration,
startup guards, warnings, rollback, and smoke tests.

## What changed in this release

Migration 007 adds `sessions.last_central_attempt_at`. The new backend version
expects that column. `.github/workflows/test.yml` adds a step running
`node --test frontend/tests` and needs deployment-owner review as CI
configuration.

## Your next actions

### Go-live prerequisites

1. Rehearse the full migration sequence on a copy of the real Supabase database
   and confirm a restorable backup before production changes.
2. Apply migrations through `007_central_attempt_throttle` before starting the
   new backend version.
3. Set `SESSION_COOKIE_PATH` to `/campusfix` for production.
4. Change `API_BASE_URL` to the same-origin `/campusfix` API route and align the
   proxy path, `CORS_ORIGINS`, and cookie path.
5. Configure proxy and Uvicorn access-log redaction for callback query strings
   containing `code=` or `state=`.
6. Store production credentials in the secret manager; do not put secret
   values in source or documentation.
7. Enable `SSO_ENABLED` only after My-SUKA client registration, secure secret
   delivery, routing, and the agreed smoke checks are ready.
8. Review `.github/workflows/test.yml` for deployment-team CI ownership.

The PostgreSQL migration test in `backend/tests/test_migrations_postgres.py` is
opt-in and checks migrations with local auth/storage stubs. It does not replace
rehearsal against a copy of the real Supabase database. See
[development instructions](../DEVELOPMENT.md).

## Do not touch

Do not edit application code, frontend files, tests, migrations, or
`backend/.env.example` directly. Request technical changes from the owning role.
Do not enable SSO before the registration and secret-delivery prerequisites
are confirmed.

## Where to ask

Use [OWNERSHIP_AND_RULES.md](OWNERSHIP_AND_RULES.md) for cross-role requests.
Request migration or application details from Backend; ownership disagreements
go to the Project leader.
