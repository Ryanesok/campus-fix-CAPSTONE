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
`sid` is NULL. My-SUKA confirmed this fallback on 2026-12-09 (see "My-SUKA confirmed answers" below); `auth_source="local"` sessions are never revoked.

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

## My-SUKA confirmed answers (2026-12-09)

Source: written answers from the My-SUKA backend team, relayed by the Project
leader. Verified against `backend/app/core/session.py`,
`backend/app/services/sso.py` and `backend/app/api/routes/sso.py`. No secret
values are recorded here.

| Topic | My-SUKA answer | Backend status |
|---|---|---|
| Registration | `campusfix` is registered with callback `https://mysuka.web.id/campusfix/sso-callback`. | Matches the config default. |
| Staging | None. Test locally with My-SUKA in `ENV=development` or `microapp-kit/conformance/check-service.mjs`. | No end-to-end test yet. |
| Routing | `mysuka.web.id/campusfix/*` is forwarded to `campusfix.ahmadnajib.eu.cc/campusfix/*` with the `/campusfix` prefix kept. | Deployment must route the paths below to the backend. |
| Back-channel logout | Registered URL is `/campusfix/api/backchannel-logout`. `POST` with JSON `{"logout_token": "<jwt>"}`, timeout 2 s, up to 3 retries. | Route exists; old path `/campusfix/sso/backchannel-logout` is kept. |
| Logout claims | `iss`, `aud=campusfix`, `sub`, `iat`, `exp` (iat+60), `jti`, `typ=mysuka_backchannel_logout`, `sid`; RS256 with `kid`. | Verified in `verify_logout_jwt`. |
| `sid` in handoff | `/api/sso/exchange` always includes `sid`. | Stored in `sessions.mysuka_sid`. |
| Sessions without `sid` | Revoke by `sid` first. `auth_source="mysuka"` sessions of the `sub` without `sid` may also be revoked (transition fallback). Never revoke `auth_source="local"`. | Matches `revoke_sso_sessions_by_subject`. The open `sid IS NULL` question is closed. |
| Status check | `POST https://mysuka.web.id/api/sso/session/check`, JSON `client_id`, `client_secret`, `sid`, `sub`. `200` gives `{"active": true, "idle_expires_at", "abs_expires_at"}` or `{"active": false}`. | Matches. Only `active` is read; local expiry is kept. |
| Activity report | `POST https://mysuka.web.id/api/sso/session/activity`, same payload, at most once per minute per `sid`, rate limit 60 per 60 s. | Matches. In-process throttle; sessions without `sid` are skipped. |
| Widget | Registered but not blocking: on 404, error or 1.5 s timeout the portal only hides the card. The portal calls `https://campusfix.ahmadnajib.eu.cc/campusfix/api/widget/summary` directly, not through `mysuka.web.id`. Body limit 32 KB. | Matches. |
| Widget token | RS256 with `kid`, `iss`, `aud=campusfix`, `service_id=campusfix`, `typ=mysuka_widget`, UUID `sub`, `exp - iat <= 60`, leeway up to 30 s, `profile.status=active`. No `sid`; reusable until `exp`. | Matches `verify_widget_jwt`; `jti` not required. |
| Widget response | `status`, `data.summary_title`, `active_count`, `count_label`, optional `badge_status` and `badge_label`, `recent_items` (max 10: `id`, `title`, `subtitle`, `updated_at`), `action_url` as a relative path starting with `/campusfix`. Data belongs to `claims.sub`. | Matches. Badge fields omitted; `no-store` cache header. |
| Reference code | `microapp-kit/python/mysuka_sso.py` and `example_fastapi.py` in the My-SUKA repository. | Not used; our implementation is independent. |

Routes Deployment must send to the backend with the prefix kept:
`/campusfix/sso-start`, `/campusfix/sso-callback`,
`/campusfix/api/backchannel-logout`, `/campusfix/api/widget/summary`.

### Backend status for the My-SUKA team

- Code is merged to `dev` (PR #20). Backend tests: 214 passed, 1 skipped (the
  opt-in PostgreSQL migration test).
- Not live and not tested end to end. Waiting on Deployment (routing,
  production variables and secret, log redaction, migrations through 007).
- Only the Project leader contacts My-SUKA.

### Remaining backend items

- Cold JWKS fetch: done. The backend now loads the My-SUKA JWKS at startup
  (`_warm_jwks` in `app/main.py`, `JwksClient.warm` in `app/services/sso.py`)
  when `SSO_ENABLED=true`, so the first widget call should not pay the fetch
  cost against the portal's 1.5 s timeout. A failed warm-up only logs a
  warning; the first request fetches the keys as before. Tests:
  `backend/tests/test_jwks_warmup.py`. Still unmeasured against production.
- `active_count` counts `pending` and `accepted`. This was our proposal;
  My-SUKA did not define "active". The Project leader may confirm it.
- Confirm that `MYSUKA_CLIENT_ID` is `campusfix` in each environment, because
  the audience and `service_id` checks depend on it. Do not record the secret.
- Status check sends `sid: null` if a session has no `sid`. This should not
  happen because the handoff always includes `sid`.
- The activity throttle is recorded before the request, so a failed POST is not
  retried for one minute. Harmless.

## Change request to Deployment (SSO go-live)

```text
Requesting role: Backend
Owning role: Deployment
What is needed:
  1. On campusfix.ahmadnajib.eu.cc, route these paths to the backend with the
     /campusfix prefix kept: /campusfix/sso-start, /campusfix/sso-callback,
     /campusfix/api/backchannel-logout, /campusfix/api/widget/summary.
     Map other /campusfix/api/* to /api/*; serve /campusfix/dashboard.
  2. Set production variables: SSO_ENABLED, the MYSUKA_* variables (including
     MYSUKA_STATUS_URL=https://mysuka.web.id/api/sso/session/check and
     MYSUKA_ACTIVITY_URL=https://mysuka.web.id/api/sso/session/activity),
     SESSION_SECRET, and SESSION_COOKIE_PATH=/campusfix. MYSUKA_CLIENT_ID must
     be campusfix. Store the client secret only in the production secret
     store, never in code, docs or chat.
  3. Redact code and state from proxy and application access logs.
  4. Back up, rehearse and apply migrations through 007 before starting the
     new backend.
  5. Allow outbound HTTPS from the backend to mysuka.web.id (JWKS at startup,
     code exchange, status and activity calls).
Why: My-SUKA calls /campusfix/sso-start (currently 404 in production), the
  back-channel logout path and the widget path. Nothing is live until routing,
  configuration and migrations are in place.
Files affected: none in the repository. Production config, reverse proxy, secret
  store. docs/DEPLOYMENT_HANDOFF.md section A needs no change: no variable was
  added, renamed or removed.
Deadline: to be set by the Project leader.
Acceptance check: portal login reaches /campusfix/dashboard; global logout ends
  the CampusFix session; the widget shows the correct user's reports; no code=
  or state= in access logs. No staging exists, so check locally first with
  My-SUKA's check-service.mjs.
```

The Project leader forwards this and sets the deadline.

## Your next actions

- Ask the Project leader to record, as a decision, the My-SUKA answer on `sid IS NULL`
  handling (revoke `auth_source="mysuka"` sessions without `sid`; never revoke `local`).
- My-SUKA has confirmed the D5 status, activity, and back-channel details in
  writing (2026-12-09). Continue to treat them as not fully verified until an
  end-to-end check succeeds after deployment.
- Support Deployment with migration rehearsal instructions and schema review.

## Do not touch

Do not edit frontend paths, production values or secrets, reverse proxy/TLS
configuration, or an already-applied migration. Do not run staging or
production migrations; Deployment owns that action.

## Where to ask

Use the change request in [OWNERSHIP_AND_RULES.md](OWNERSHIP_AND_RULES.md) for
cross-role needs. Escalate ownership disputes to the Project leader.
