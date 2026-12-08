# Backend Role Guide

## Your area

Own `backend/app/**`, `backend/alembic/**`, `backend/tests/**`, and backend
configuration names/defaults in `backend/.env.example`. Own the technical
contracts in `docs/API.md`, `docs/DATABASE.md`, and `docs/AI_INTEGRATION.md`.
Production environment values and migration execution belong to Deployment.

## How it works now

The SSO entry point is `GET /campusfix/sso/login`. It creates a short-lived
state/PKCE transaction and browser-binding cookie. My-SUKA returns the browser
to `GET /campusfix/sso-callback`; the backend checks state, exchanges the code,
loads signing keys from JWKS, verifies the handoff JWT, then provisions or
retrieves a profile using the My-SUKA subject. Ambiguous local-account matches
are recorded in `account_link_reviews` for reconciliation rather than silently
merged.

Sessions are stored in the `sessions` table. The backend sets the HttpOnly
session cookie and a CSRF cookie; unsafe requests require `X-CSRF-Token`.
`auth_source` is set by the backend. Idle expiry is extended by meaningful
requests, while `/api/auth/me` polling does not extend it; absolute expiry is
also enforced.

For My-SUKA sessions, `MYSUKA_STATUS_URL` enables central status checks.
`SESSION_CENTRAL_GRACE_SECONDS` bounds outages from the last successful check,
and `SESSION_CENTRAL_RETRY_SECONDS` throttles failed-check retries across
workers using `sessions.last_central_attempt_at` from migration 007. An
inactive status revokes immediately.

`POST /campusfix/sso/backchannel-logout` verifies a signed logout JWT. The
logout `jti` record and session revocation are committed together; replayed
`jti` values are idempotent and do not revoke newer sessions. If a logout JWT
contains `sid`, current matching behavior also revokes sessions whose stored
`sid` is NULL; the My-SUKA contract question is still open.

Expired SSO transactions and replay records, plus sufficiently old revoked or
expired sessions, are purged by `app/services/cleanup.py`. `maybe_purge` is
called from the SSO login route and is throttled per process; it is not a
separate scheduled worker.

Admin rejection requires a non-empty `admin_note` of at most 1000 characters.
HTML tags are rejected; a blank note on another transition keeps the existing
note. Startup checks reject production development-auth flags, missing required
SSO settings, and configured non-HTTPS My-SUKA URLs in production. Empty status
or activity URLs produce warnings.

Useful endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/campusfix/sso-start` | Start My-SUKA login (the path the portal calls; alias of `/campusfix/sso/login`). |
| GET | `/campusfix/sso/login` | Start My-SUKA login (original path, kept). |
| GET | `/campusfix/sso-callback` | Handle the authorization callback. |
| POST | `/campusfix/api/backchannel-logout` | Verify logout and revoke sessions (the path the portal calls; alias of `/campusfix/sso/backchannel-logout`). |
| POST | `/campusfix/sso/backchannel-logout` | Verify logout and revoke sessions (original path, kept). |
| GET | `/campusfix/api/widget/summary` | Portal widget summary; Bearer widget JWT (`typ=mysuka_widget`, no `jti`, reusable until `exp`). Returns only the token subject's own reports. |
| POST | `/api/auth/login` | Local operational-account login. |
| POST | `/api/auth/register` | Registration route; disabled by default. |
| GET | `/api/auth/me` | Read the current user and session metadata. |
| POST | `/api/auth/logout` | Revoke the current server session. |
| POST | `/api/predictions` | Run image-category prediction. |
| POST | `/api/reports` | Create a report. |
| GET | `/api/reports/me` | List the current user's reports. |
| GET | `/api/admin/reports` | List reports for an admin. |
| PATCH | `/api/admin/reports/{report_id}/status` | Change a report status. |
| GET | `/api/admin/stats/summary` | Return admin statistics. |

Settings names are in `backend/.env.example`; use the environment-variable
table in [deployment handoff section A](../DEPLOYMENT_HANDOFF.md#a-backend-environment-variables)
as the single source of purpose and production rules. Relevant names include
`SSO_ENABLED`, `MYSUKA_ISSUER`, `MYSUKA_CLIENT_ID`, `MYSUKA_CLIENT_SECRET`,
`MYSUKA_CALLBACK_URL`, `MYSUKA_JWKS_URL`, `MYSUKA_LAUNCH_URL`,
`MYSUKA_EXCHANGE_URL`, `MYSUKA_STATUS_URL`, `MYSUKA_ACTIVITY_URL`,
`SESSION_SECRET`, `SESSION_COOKIE_NAME`, `CSRF_COOKIE_NAME`,
`SESSION_COOKIE_SECURE`, `SESSION_COOKIE_SAMESITE`, `SESSION_COOKIE_PATH`,
`SESSION_IDLE_MINUTES`, `SESSION_IDLE_WARNING_MINUTES`,
`SESSION_ABSOLUTE_HOURS`, `SESSION_CENTRAL_CHECK_SECONDS`,
`SESSION_CENTRAL_GRACE_SECONDS`, `SESSION_CENTRAL_RETRY_SECONDS`, and
`SSO_CLOCK_SKEW_SECONDS`.

Tests live in `backend/tests/`. From the repository root, run
`.venv\Scripts\python.exe -m pytest backend\tests -q`. The PostgreSQL migration
test in `backend/tests/test_migrations_postgres.py` is opt-in through
`MIGRATION_TEST_DATABASE_URL`; see [development instructions](../DEVELOPMENT.md).

Activity reporting (`report_meaningful_activity`) sends only `client_id`,
`client_secret`, `sid` and `sub`, at most once per minute per `sid`. The throttle
is in-process, so each worker counts separately. Sessions without a `sid` are
skipped. For the central status check, HTTP 429 and 5xx count as unreachable, so
the grace period applies; `active=false` and other non-200 responses revoke.

## What changed in this release

The release added SSO sessions, CSRF, central-status grace and retry handling,
back-channel logout replay protection, cleanup, migration 007, and report
validation/activity hooks. It also added backend regressions for these flows,
startup guards, and the optional PostgreSQL migration path.

## Your next actions

- Ask the Project leader to raise the open question about `sid IS NULL`
  handling with the My-SUKA team.
- Continue to treat D5 status, activity, and back-channel contract details as
  unverified until My-SUKA confirms them and an end-to-end check succeeds.
- Support Deployment with migration rehearsal instructions and schema review.

## Do not touch

Do not edit frontend paths, production values or secrets, reverse proxy/TLS
configuration, or an already-applied migration. Do not run staging or
production migrations; Deployment owns that action.

## Where to ask

Use the change request in [OWNERSHIP_AND_RULES.md](OWNERSHIP_AND_RULES.md) for
cross-role needs. Escalate ownership disputes to the Project leader.
