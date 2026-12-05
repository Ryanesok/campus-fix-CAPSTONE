# CampusFix Deployment Handoff

> **Team docs:** [Role guides and ownership rules](team/README.md)

This handoff describes deployment requirements only. It does not configure or
deploy infrastructure. Do not copy secret values into this document, tickets,
or source control.

## A. Backend environment variables

The names below are taken from `backend/.env.example`. “Required for SSO” means
needed for a working SSO deployment; the startup guard explicitly checks the
My-SUKA endpoints, client credentials, callback, and session secret noted
below. Values not required by that guard may still be required by the
corresponding application feature.

| Name | Purpose | Required for SSO | Secret | Production rule |
|---|---|---:|---:|---|
| `APP_ENV` | Selects environment behavior and startup validation. | No | No | Use production mode. |
| `ALLOW_DEV_AUTH` | Enables mock authentication and offline development behavior. | No | No | Keep disabled; production startup refuses it when enabled. |
| `DEV_ADMIN_EMAIL` | Identifies the development-only mock admin account. | No | No | Do not use for production authorization. |
| `CORS_ORIGINS` | Allowed browser origins. | No | No | Restrict to actual deployed frontend origins. |
| `SUPABASE_URL` | Supabase project endpoint. | Yes | No | Use the intended production project over HTTPS. |
| `SUPABASE_ANON_KEY` | Public Supabase client key for user-facing auth operations. | No | No | Treat as publishable; never substitute a service-role key. |
| `SUPABASE_SERVICE_ROLE_KEY` | Backend Supabase Admin API access for SSO provisioning and storage operations. | Yes | Yes | Store only in the server secret manager; never expose to frontend or logs. |
| `SUPABASE_STORAGE_BUCKET` | Report-photo storage bucket name. | No | No | Use the approved production bucket. |
| `DATABASE_URL` | PostgreSQL connection for application data and server sessions. | Yes | Yes | Store as a secret; use the approved production database and secure transport. |
| `MAX_UPLOAD_MB` | Maximum accepted upload size. | No | No | Keep within the approved storage and request-size limits. |
| `PRELOAD_MODEL` | Controls model loading during application startup. | No | No | Choose a value compatible with deployment health-check timing and memory. |
| `DB_POOL_SIZE` | Base database connections per worker. | No | No | Size for all workers and keep total connections within the database limit. |
| `DB_MAX_OVERFLOW` | Temporary database connections per worker above the pool size. | No | No | Size together with pool size and worker count. |
| `DB_POOL_RECYCLE` | Connection recycling interval in seconds. | No | No | Keep aligned with database/proxy connection limits. |
| `SSO_ENABLED` | Enables My-SUKA login and SSO routes. | Yes | No | Enable only after registration, credentials, routing, and smoke tests are confirmed. |
| `MYSUKA_ISSUER` | Expected issuer for My-SUKA tokens. | Yes | No | Must match the registered issuer and use HTTPS. |
| `MYSUKA_CLIENT_ID` | Registered CampusFix client identifier. | Yes | No | Must exactly match the My-SUKA registration. |
| `MYSUKA_CLIENT_SECRET` | Client credential used for code exchange and activity reporting. | Yes | Yes | Deliver through a secure channel and store only in the server secret manager. |
| `MYSUKA_CALLBACK_URL` | Redirect URI registered for the SSO callback. | Yes | No | Must exactly match the registered HTTPS callback URL. |
| `MYSUKA_JWKS_URL` | Signing-key endpoint used to verify My-SUKA tokens. | Yes | No | Must be the trusted HTTPS JWKS endpoint. |
| `MYSUKA_LAUNCH_URL` | My-SUKA endpoint that starts the login handoff. | Yes | No | Must be the registered HTTPS launch endpoint. |
| `MYSUKA_EXCHANGE_URL` | My-SUKA endpoint that exchanges the authorization code. | Yes | No | Must be the trusted HTTPS exchange endpoint. |
| `MYSUKA_PORTAL_DASHBOARD_URL` | My-SUKA portal dashboard destination. | No | No | Use the canonical production portal URL. |
| `MYSUKA_DASHBOARD_PATH` | Internal CampusFix dashboard return path. | No | No | Keep aligned with the deployed `/campusfix` path. |
| `MYSUKA_STATUS_URL` | Optional central-session status validation endpoint. | No | No | If configured in production, it must use HTTPS. |
| `MYSUKA_ACTIVITY_URL` | Optional meaningful-activity reporting endpoint. | No | No | If configured in production, it must use HTTPS. |
| `LOCAL_LOGIN_ALLOWED_EMAILS` | Comma-separated operational accounts allowed local password login. | No | No | Allow only approved operational/admin accounts. |
| `DISABLE_PUBLIC_REGISTER` | Disables public registration. | No | No | Keep public registration disabled. |
| `SESSION_SECRET` | Signs and protects server-side session state. | Yes | Yes | Store as a high-entropy secret in the server secret manager. |
| `SESSION_COOKIE_NAME` | Name of the HttpOnly session cookie. | No | No | Keep stable across the deployment. |
| `CSRF_COOKIE_NAME` | Name of the CSRF cookie. | No | No | Keep stable and distinct from the session cookie. |
| `SESSION_COOKIE_SECURE` | Enables the cookie Secure attribute. | No | No | Enable for HTTPS production. |
| `SESSION_COOKIE_SAMESITE` | SameSite policy for session and CSRF cookies. | No | No | Keep `lax` unless a reviewed cross-site flow requires another policy. |
| `SESSION_COOKIE_PATH` | URL path scope for session and SSO transaction cookies. | No | No | `backend/.env.example` defaults to `/`; production MUST override it to `/campusfix` because the host is shared with My-SUKA. |
| `SESSION_IDLE_MINUTES` | Server-side idle session lifetime. | No | No | Set to the approved security policy. |
| `SESSION_IDLE_WARNING_MINUTES` | Time before idle expiry when the browser warns the user. | No | No | Keep consistent with user experience and session policy. |
| `SESSION_ABSOLUTE_HOURS` | Maximum absolute session lifetime. | No | No | Set to the approved security policy. |
| `SESSION_CENTRAL_CHECK_SECONDS` | Interval between central My-SUKA status checks. | No | No | Keep within the supported 1–5 minute range when status checks are enabled. |
| `SESSION_CENTRAL_GRACE_SECONDS` | Maximum grace period for central-status outages. | No | No | Keep bounded; sessions fail closed after the grace period. |
| `SESSION_CENTRAL_RETRY_SECONDS` | Minimum delay before retrying an unreachable central-status endpoint. | No | No | Keep well below `SESSION_CENTRAL_GRACE_SECONDS`. |
| `SSO_CLOCK_SKEW_SECONDS` | Allowed JWT clock skew and replay-record retention margin. | No | No | Keep small and consistent with synchronized server time. |

## B. Frontend configuration

`frontend/js/config.js` exposes these keys:

| Key | Purpose |
|---|---|
| `API_BASE_URL` | The checked-in value, `https://campusfix-api.ahmadnajib.eu.cc`, is a different origin from the D2 same-origin decision. It MUST be changed for the `/campusfix` deployment or cookie sessions will not work. The deployment team makes this deployment-time change, not developers. Match `API_BASE_URL` with the proxy path, `CORS_ORIGINS`, and the session cookie path. |
| `kembaliTarget` | `"auto"` routes My-SUKA sessions to the My-SUKA dashboard and other sessions to local login; `"mysuka"` always selects the portal; `"login"` always selects local login and is for testing only. Use `"auto"` or `"mysuka"` in production. |

The frontend also hard-codes these My-SUKA URLs. If the My-SUKA domain changes,
update and review them in the frontend source:

- `MYSUKA_LOGIN_URL` in `frontend/js/session.js`
- `MYSUKA_PORTAL_DASHBOARD` in `frontend/js/dashboard.js`

## C. Routing, proxy, and cookies

The D2 decision is to serve CampusFix and its API under the same origin at
`https://mysuka.web.id/campusfix` through a reverse proxy. Route the frontend
under `/campusfix`; route API requests under `/campusfix/api/...` to FastAPI's
`/api/...` endpoints. Configure `API_BASE_URL` consistently with that public
path. Verify whether the proxy strips `/campusfix` before forwarding and whether
FastAPI must receive `root_path="/campusfix"`; check generated callback URLs,
OpenAPI/docs links, and health checks with the actual proxy behavior.

`backend/.env.example` defaults `SESSION_COOKIE_PATH` to `/`. Production MUST
override it to `/campusfix` because the hostname is shared with My-SUKA; a
root-path cookie would also be sent to unrelated My-SUKA paths. Session and SSO
transaction cookies must be Secure and HttpOnly; the CSRF cookie is readable by
the frontend. Production expectations are `Path=/campusfix`, `Secure`, and
`SameSite=Lax` for both cookies. Verify the callback and API paths are inside the
cookie path and that the browser sends cookies on same-origin requests.

The reverse proxy and Uvicorn access log must drop or redact the query string
for `/campusfix/sso-callback` and for any request carrying `code=` or `state=`.
The one-time authorization code is present in the callback query string; never
write it to access logs.

## D. My-SUKA registration endpoints

Register and confirm the exact HTTPS URLs and client identifier with the
My-SUKA team:

- SSO callback: `GET /campusfix/sso-callback`
- Back-channel logout: `POST /campusfix/sso/backchannel-logout`
- CampusFix dashboard: `/campusfix/dashboard`

The callback URL must exactly match `MYSUKA_CALLBACK_URL`. Confirm the JWKS,
launch, and exchange endpoints and deliver the unique client secret securely.

## E. Database migration order and backup

1. Take and verify a restorable production database backup before migration.
2. Ensure the migration database role can access `auth.users` and read its email
   values through the `auth` schema.
3. Run `python -m alembic upgrade head` from the backend environment. This
   applies migrations in order through `007_central_attempt_throttle`.
4. Verify the Alembic revision, profile email backfill, and both indexes added
   by migration 006.

Migration 006 backfills `profiles.email` from `auth.users` and deletes duplicate
pending `account_link_reviews` for a My-SUKA subject before adding the partial
unique index. It therefore needs permission on the `auth` schema and removes
duplicate review rows; back up first and review the affected data.

Migration 007 is a required additive schema change that adds
`sessions.last_central_attempt_at`. This release's application code will fail
against a database that has not been migrated to 007. The deployment team must
run the migration before starting the new backend version.

## F. Startup guards and warnings

Startup refuses to proceed when production is combined with development auth
flags, when SSO is enabled but required SSO settings are missing, or when
configured My-SUKA URLs are not HTTPS in production. The required SSO settings
include the issuer, client ID and secret, callback, JWKS, launch and exchange
URLs, and session secret.

With SSO enabled, an empty `MYSUKA_STATUS_URL` logs a warning: central session
validation is inactive and global logout relies on back-channel logout. An
empty `MYSUKA_ACTIVITY_URL` logs a warning: meaningful user activity is not
reported to My-SUKA, so the central idle timer is not synchronized.

## G. Rollback

For an application-level SSO rollback, set `SSO_ENABLED=false` and restart the
backend. Keep the approved local login path and operational account allowlist
available. SSO routes will be unavailable; this switch does not remove existing
database rows or reverse migrations 006 and 007.

If a schema rollback is separately approved, back up first and review the
migration chain before running Alembic downgrade. Downgrading 006 to 005 removes
the two indexes added by 006 but intentionally does not undo the email backfill.
It also cannot restore duplicate pending review rows deleted during upgrade.
Downgrading 007 only drops `sessions.last_central_attempt_at` and is safe.
Downgrades of earlier SSO migrations remove additional SSO schema and must not
be treated as a routine application rollback.

## H. Known open gaps

- D5: without `MYSUKA_STATUS_URL` and `MYSUKA_ACTIVITY_URL`, global logout relies
  on back-channel logout only. The status and activity integrations are not
  confirmed end to end.
- D9: My-SUKA client registration, staging readiness, and secure client-secret
  delivery are not confirmed.

**Global logout is not verified end to end.** Do not represent the deployment
as fully integrated until My-SUKA registration, endpoint behavior, and the
portal logout flow have been tested together.

## I. Smoke-test checklist

- [ ] Complete My-SUKA SSO login; verify the browser lands on
  `/campusfix/dashboard`.
- [ ] Click **Kembali** from an SSO session; verify it returns to the My-SUKA
  dashboard and the CampusFix session remains active.
- [ ] Log out globally from the My-SUKA portal; verify the CampusFix session
  ends and protected CampusFix APIs reject it.
- [ ] Complete local admin login; verify the admin functions work and its
  **Kembali** link goes to the local login page.
- [ ] Verify idle expiry redirects an SSO session to the My-SUKA login page and
  a local session to the local login page.
- [ ] In browser developer tools, verify the session and CSRF cookies both show
  `Path=/campusfix` and are not sent to other My-SUKA paths.
- [ ] After SSO login, search the proxy and application access logs for `code=`
  and `state=`; confirm neither appears.
- [ ] Confirm application logs contain no tokens or cookie values.
