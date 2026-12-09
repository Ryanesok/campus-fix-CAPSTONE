# CampusFix: Tech Debt Cleanup and My-SUKA SSO Plan

> Date: 2026-12-03
> Based on: read-only audit of backend core/auth, routes (auth, reports), models, migrations 001-003, config, main, .env.example, and frontend JS (config, login, app, admin, riwayat).
> Target contract: My-SUKA SSO Contract v1.1.0 + CampusFix-My-SUKA-SSO-Integration.md
> Legend: [ ] todo, [x] done. Items tagged (VERIFY) were not confirmed by reading code yet.
> Team docs and ownership rules: [docs/team/README.md](team/README.md)

## 0. Decisions and blockers before coding

- [x] D1. Decision: use Option A, provisioning a local Supabase Auth user through the backend Admin API. Keep its local `auth.users.id` as `profiles.id` so existing foreign keys remain stable; store My-SUKA `sub` separately in a unique, nullable `profiles.mysuka_user_id`. Validate Admin API provisioning, retries, and concurrent first login before implementation.
- [x] D2. Decision: serve the frontend and API under `https://mysuka.web.id/campusfix` through a same-origin reverse proxy. Proxy behavior and FastAPI path-prefix handling still require deployment verification.
- [x] D3. Decision: permit Supabase local login only for explicitly allowlisted operational/admin accounts and disable self-registration. The specific account allowlist must be established before enforcement.
- [x] D4. Decision: defer `PETUGAS_FASILITAS` until a technician assignment workflow is in scope.
- [ ] D5. Blocked: agree the back-channel logout endpoint and signed-event contract, central-session status validation, and authenticated activity-reporting mechanism with the My-SUKA team.
- [x] D6. Decision: store server-side sessions in PostgreSQL tables managed by Alembic.
- [x] D7. Decision: store state/PKCE transactions and handoff/logout replay IDs in separate tables in the same PostgreSQL database, with expiry cleanup.
- [x] D8. Decision: map My-SUKA `MAHASISWA`, `DOSEN`, and `STAF` to local `reporter`; grant local `admin` only through CampusFix administration.
- [ ] D9. Blocked: My-SUKA client registration and readiness are not confirmed. Confirm `client_id`, exact callback, JWKS availability, and a successful staging exchange; deliver the unique client secret only through a secure channel and never record its value here.

## 1. Security bugs (fix first, independent of SSO)

### 1.1 XSS

- [x] Add a shared `escapeHtml()` helper (or switch to `textContent`/DOM creation) in a common frontend JS file.
- [x] `frontend/js/admin.js` `renderTabel`: escape `report.category` and `report.location` inserted via innerHTML.
- [x] `frontend/js/admin.js` `renderTabel`: replace inline `onclick="bukaModalProses('...json...')"` with a data-id + addEventListener lookup in `semuaDataLaporan`.
- [x] `frontend/js/riwayat.js` `buatCardLaporan`: escape `kategori`, `report.location`, `report.description`, `report.admin_note`, and the `fotoUrl` attribute value.
- [x] `frontend/js/riwayat.js` `ambilRiwayatLaporan`: render `error.message` with textContent, not innerHTML.
- [x] `frontend/js/app.js`: render `teksSaranAI` (AI category and `error.message`) with textContent/escaped values.
- [x] `resolvePhotoUrl` (admin.js, riwayat.js): allow only https URLs from the expected storage host; drop `data:` unless needed.
- [x] Read `backend/app/schemas/report.py` `validate_report_text`; add server-side rejection of HTML-like tags.
- [x] Add a Content-Security-Policy (no inline script after the onclick removal; allow only required CDNs for Bootstrap, Chart.js, fonts, images).
- [x] Add a regression test: report with location `<img src=x onerror=alert(1)>` renders as escaped text for admin and reporter.

### 1.2 Auth bypass and fail-open paths

- [x] `backend/.env.example`: change to `APP_ENV=production` and `ALLOW_DEV_AUTH=false`, with comments telling developers how to opt in locally.
- [x] `backend/app/core/auth.py`: remove the 'admin' substring role rule for dev tokens; use explicit fixed tokens for tests (e.g. `dev-admin-token`, `dev-reporter-token`).
- [x] `backend/app/core/auth.py`: stop returning REPORTER when the profile DB lookup throws; return 503 (even in dev, unless explicitly mocked by tests).
- [x] `backend/app/core/auth.py`: stop returning REPORTER on Supabase outage in dev unless the mock-token path was explicitly used.
- [x] `backend/app/api/routes/auth.py` `login`: remove the 'admin in email' role guess when profile lookup fails; fail with 503.
- [x] `backend/app/api/routes/auth.py` `login`: remove the `"dev-token"` fallback when `result.session` is None; return an error instead.
- [x] `backend/app/api/routes/auth.py` offline dev login: gate behind `dev_auth_enabled` (already) and drop email-based ADMIN; use a documented dev account (`dev-admin@campusfix.local`).
- [x] Deny local password login when the operational-email allowlist is empty; require an exact allowlist match.
- [x] Default public registration to disabled; explicitly opt in only where registration is intended.
- [x] Add a startup guard: if `app_env == production` and any dev flag is set, refuse to start.
- [x] Update `test_auth.py` and add `test_security_hardening.py` for the above.

### 1.3 Secrets and config

- [x] Confirm `backend/.env` is listed in `.gitignore` and was never committed (`git log -- backend/.env` is empty).
- [x] Move the hard-coded API URL default out of `login.js`, `app.js`, `admin.js`, `riwayat.js` into `config.js` only; fail visibly if config is missing.
- [x] Make sure the service-role key is never referenced in `frontend/`.

### 1.4 Hardening gaps

- [x] CORS: replace `allow_methods=["*"]` and `allow_headers=["*"]` with explicit lists; add `allow_credentials=True` only once cookies are used with an explicit origin allowlist.
- [x] Add rate limiting on login, register, SSO launch/callback/back-channel logout, and prediction/report upload endpoints.
- [x] Add CSRF protection for all cookie-authenticated state-changing endpoints (POST/PATCH/DELETE).
- [x] Add security headers (CSP, X-Content-Type-Options, Referrer-Policy, X-Frame-Options) at meta/middleware level.
- [x] Add a global exception handler so internal errors never leak details.
- [x] `_auth_error` in routes/auth.py returns the raw Supabase message; map to generic messages.
- [x] Stop storing the long-lived bearer token in `localStorage` for SSO cookie sessions (cookie session + `/api/auth/me` active; legacy bearer token kept only as transition fallback).

## 2. Tech debt (non-SSO)

### 2.1 Backend

- [x] Record who changed a report status and when: add `status_changed_by` (FK profiles.id) and `status_changed_at` (Alembic `004_tech_debt_hardening`).
- [x] Admin rejection requires a non-empty `admin_note` (max 1000 characters; HTML tags rejected); a blank note on another transition keeps the existing note.
- [x] Review cascade deletes (`reports -> profiles -> auth.users`): changed `reports.reporter_id` FK to `ON DELETE RESTRICT` in `004_tech_debt_hardening` and `Report` model.
- [x] Add `is_active` column on `profiles` so CampusFix can deny access locally even when My-SUKA says active.
- [x] Align role naming: frontend default role string `"pelapor"` -> `"reporter"` in `login.js`.
- [x] Read and review `routes/predictions.py`, `routes/stats.py`, `schemas/*`, `services/storage.py`, `db/session.py`, `core/images.py`.
- [ ] (VERIFY) Confirm the SQLAlchemy `DATABASE_URL` role bypasses RLS and document that authorization lives in application code (or add a test proving it).
- [ ] Confirm RLS policies and storage policies remain correct after the SSO bridge (D1) (Phase 3).
- [ ] Add DB indexes if needed for new lookups (`profiles.mysuka_user_id`, session tables) (Phase 3).

### 2.2 Frontend

- [x] Extract the duplicated session-expiry code (copied in `app.js`, `admin.js`, `riwayat.js`) into one shared module (`js/session.js`).
- [x] Remove the 15-second client-side JWT `exp` polling; session validity comes from `/api/auth/me` and server idle/absolute expiry.
- [x] Stop using `localStorage` role as anything except a UI hint; server responses (`/api/auth/me`) are the source of truth.
- [x] Replace relative paths (`pages/login.html`, `../index.html`) with a base-path-aware helper (`appUrl` in `js/common.js`) that supports the `/campusfix` prefix.
- [ ] Replace `alert()` based error handling with inline alerts (low priority).
- [x] Add frontend `README` notes for config, deployment path, and session behavior.
- [x] Read `frontend/index.html`, `pages/*.html` for inline scripts, and the logout buttons (SRI optional for CDN).

### 2.3 Tests, CI, docs

- [x] Read existing tests (`test_auth.py`, `test_api.py`, `test_reports.py`, etc.) and note what the auth refactor will break.
- [x] Read `.github` workflows and add `.github/workflows/test.yml` so tests run in CI with `ALLOW_DEV_AUTH=false`.
- [x] Read `run.bat` and `test.bat` for hard-coded assumptions.
- [x] Add backend tests for Phase 2 (`test_tech_debt.py`).
- [x] Fix the duplicated section numbering (two sections numbered 1) in `docs/CampusFix-My-SUKA-SSO-Integration.md`.
- [ ] Update `README.md`, `docs/FRONTEND_AI_HANDOFF.md` and the API docs after each phase (Phase 3).

## 3. My-SUKA SSO implementation checklist

### 3.1 Configuration

- [x] Add settings in `backend/app/core/config.py`: `mysuka_issuer`, `mysuka_client_id` (campusfix), `mysuka_client_secret`, `mysuka_callback_url`, `mysuka_jwks_url`, `mysuka_launch_url`, `mysuka_exchange_url`, `mysuka_portal_dashboard_url`, `mysuka_dashboard_path` (/campusfix/dashboard).
- [x] Add session settings: session secret/signing config, cookie name, cookie Secure/HttpOnly/SameSite, idle timeout (30 min), warning (2 min), absolute lifetime (8 h), central status check interval (1-5 min), clock skew (30 s).
- [x] Add all new variables to `.env.example` with placeholders only (no secrets).
- [x] Validate at startup that required SSO settings exist when SSO is enabled; add a feature flag `SSO_ENABLED` for staged rollout.
- [x] Store the client secret only in the server secret store, never in frontend, Git, logs, or images.

### 3.2 Database (additive Alembic migration 004+, with downgrade)

PostgreSQL migration test is opt-in (`MIGRATION_TEST_DATABASE_URL`).

- [x] Add `profiles.mysuka_user_id UUID NULL` with a partial unique index where not null (`005_sso_foundation`).
- [x] Add `profiles.auth_source` (default `local`) and store `auth_source` on server-side `sessions`.
- [x] Add profile snapshot columns as needed and minimal: `email`, `nim_nip`, `photo_url`, `status`.
- [x] Create `sso_transactions` table (state, code_verifier, browser binding, expiry, used flag).
- [x] Create `sessions` table (session id hash, profile_id, mysuka_sub, mysuka_sid, auth_source, created_at, last_activity_at, expires_at, absolute_expires_at, revoked_at).
- [x] Create replay table (`sso_replay_jtis`) for handoff `jti` and back-channel logout `jti`.
- [x] Create `account_link_reviews` for ambiguous/multi-match reconciliation.
- [x] Migration `006_link_reconciliation` adds the partial unique index for pending reviews and the `profiles.email` index.
- [x] Write rollback notes (`docs/DEPLOYMENT_HANDOFF.md` section G) and test upgrade/downgrade/re-upgrade on a disposable local PostgreSQL database (`backend/tests/test_migrations_postgres.py`, opt-in, passed).
- [ ] Rehearse the migrations on a copy of the real Supabase database before production. Owner: deployment team, see `docs/DEPLOYMENT_HANDOFF.md`.
- [x] Confirm existing reports, photos, and RLS/storage policies are untouched after migration (verified by the opt-in migration test with stubbed `auth`/`storage` schemas; it does not exercise Supabase authorization or Storage behavior).

### 3.3 SSO login flow (FastAPI backend)

- [x] Route `GET /campusfix/sso/login`: create random `state`, `code_verifier`, S256 `code_challenge`; store the transaction bound to the browser (short-lived HttpOnly cookie); redirect to My-SUKA launch with `app=campusfix`.
- [x] Route `GET /campusfix/sso-callback`: validate `state` (present, matches, unexpired, unused), mark it used, never log or render `code`.
- [x] Backend code exchange: POST to My-SUKA `/api/sso/exchange` over HTTPS with `grant_type`, `client_id`, `client_secret`, `code`, exact `redirect_uri`, `code_verifier`; set timeouts; handle error contract without leaking details.
- [x] JWKS client: fetch, cache, refresh when `kid` is unknown, fail closed if still missing.
- [x] Handoff JWT validation: RS256 only (reject none/others), `kid`, `iss`, `aud=campusfix`, `sub` is UUID, `exp`/`iat` with 30 s skew, `typ=mysuka_sso`, `service_id=campusfix`, `profile.status=active`.
- [x] `jti` replay protection using `sso_replay_jtis`.
- [x] Redirect to a clean `/campusfix/dashboard` (strip `code`/`state`); only allow validated internal `return_to`, no open redirect.
- [x] Generic error pages for failed SSO (no account existence leaks).

### 3.4 User mapping and roles

- [x] JIT provisioning keyed by `sub` -> `mysuka_user_id`, never by email/NIM/NIP.
- [x] Implement the chosen Supabase bridge (D1): create `auth.users` through Admin API (service-role key, backend only), set `mysuka_user_id`; handle partial failure (orphan auth user) with cleanup/retry.
- [x] Make mapping idempotent and race-safe (unique index + IntegrityError cleanup/retry) so two simultaneous first logins create one account.
- [x] Map My-SUKA global role to local role per D8; never copy global role blindly; never auto-grant admin/petugas.
- [x] Reconciliation of existing local accounts: no auto-merge by email/NIM; queue `AccountLinkReview` for admin review.
- [x] Preserve existing reports, photo paths (`{profiles.id}/...`), and storage access during linking; never re-key `profiles.id`.
- [x] Local `profiles.status` / `is_active` can deny access even when My-SUKA is active.
- [x] Do not store any My-SUKA password; do not create passwords for SSO users.

### 3.5 Sessions and request authentication

- [x] Create server-side session on successful SSO with `auth_source=mysuka` set by backend only.
- [x] Issue session cookie: HttpOnly, Secure, appropriate SameSite, Path, rotation on login, expiry and revoke support.
- [x] Update `get_current_user` to accept a valid server session (cookie) and legacy Supabase bearer token; keep `CurrentUser(id, role, auth_source, session_id)` compatible.
- [x] Enforce idle timeout (30 min), absolute lifetime (8 h), and revocation on every request.
- [x] Extend `/api/auth/me` to return profile (name, photo, NIM/NIP), local role, `auth_source`, and session expiry info.
- [x] Add CSRF token (`X-CSRF-Token` + `campusfix_csrf` cookie) for cookie-authenticated state-changing requests.
- [x] Keep local login for operational accounts (D3) with `auth_source=local` and `LOCAL_LOGIN_ALLOWED_EMAILS` allowlist.
- [x] Support disabling `/api/auth/register` via `DISABLE_PUBLIC_REGISTER=true` (returns 410 Gone).

### 3.6 Logout, central status, idle sync

- [x] Back-channel logout endpoint (`POST /campusfix/sso/backchannel-logout`): verify signature, `iss`, `aud=campusfix`, `exp`, `typ=mysuka_backchannel_logout`, `jti`; revoke sessions by `sub` (and `sid` if present); idempotent; replay-safe.
- [x] Central session status validation hook every 1-5 minutes (`SESSION_CENTRAL_CHECK_SECONDS`, gated by `MYSUKA_STATUS_URL` per D5); on inactive/expired central session, revoke local SSO session and return 401.
- [x] Keep SSO sessions during central-status outages only within `SESSION_CENTRAL_GRACE_SECONDS` (default 900 seconds), then fail closed.
- [x] Throttle retries after central-status outages across workers using `sessions.last_central_attempt_at` (migration 007) and `SESSION_CENTRAL_RETRY_SECONDS`.
- [x] Authenticated activity reporting hook (`MYSUKA_ACTIVITY_URL` per D5) for meaningful user actions (`create_report`, `update_report_status`), never for `/api/auth/me` polling.
- [x] Frontend warning 2 minutes before idle expiry (`scheduleIdleWarning`); expiry redirects to My-SUKA login or local login.
- [x] Periodically clean up expired SSO transactions, replay JTIs, and revoked sessions without deleting replay JTIs during their token-validity window (including clock skew).
- [ ] Log the gap clearly if the My-SUKA side lacks back-channel or activity endpoints; do not claim global logout is done until it works end to end.

### 3.7 Frontend and routing

- [x] Add `/campusfix/dashboard` page (`frontend/pages/dashboard.html` + `frontend/js/dashboard.js`) showing profile (photo, name, NIM/NIP), local role, and report entry/history.
- [x] All dashboard sessions have a **Kembali** link with no logout call, session revocation, cookie, or localStorage changes; `kembaliTarget=auto` routes by `auth_source`, with `mysuka` and `login` overrides (`login` is testing only).
- [x] Replace the login page: remove the registration tab; main entry becomes a 'Login dengan My-SUKA' redirect; keep a separate local-login form for operational accounts.
- [x] Use cookie session with `credentials: 'include'` (`apiFetch`) and CSRF header on writes.
- [x] Make `app.js`, `admin.js`, `riwayat.js` read role/auth_source from `/api/auth/me`, not localStorage.
- [x] Make all redirect and link paths prefix-aware for `/campusfix` (`appUrl`).
- [x] Admin pages keep working for local admin sessions and for SSO users who hold a local admin role.

### 3.8 Deployment and infrastructure

Owner: deployment team, see [docs/DEPLOYMENT_HANDOFF.md](DEPLOYMENT_HANDOFF.md).

- [ ] Configure reverse proxy for `/campusfix` -> frontend and `/campusfix/api` (or chosen path) -> FastAPI; verify FastAPI `root_path` if used.
- [ ] Register callback, back-channel endpoint, and dashboard URL in My-SUKA registry; confirm unique client secret for campusfix.
- [ ] Ensure HTTPS everywhere, server time sync (NTP), and CORS allowlist matches final origins.
- [ ] Startup validation rejects non-HTTPS My-SUKA URLs in production.
- [ ] Add environment variables to deployment config and document them.
- [ ] Document rollback: disable `SSO_ENABLED`, keep legacy login path available until validation completes.

### 3.9 Tests (map to the acceptance checklist)

- [ ] Unit: PKCE/state generation and validation (missing, wrong, expired, reused).
- [ ] Unit: JWT validation (bad signature, alg none/HS256, wrong iss/aud/service_id/typ, expired, future iat, unknown kid, inactive profile status, reused jti).
- [ ] Unit: JIT provisioning (first login creates one mapping, second login reuses, concurrent logins, partial Supabase failure).
- [x] Unit: role mapping (global STAF does not become admin/petugas; local role not overwritten).
- [x] Integration: full callback flow with mocked My-SUKA exchange and JWKS.
- [x] Integration: wrong client/secret, unregistered redirect URI, code reuse, expired code (mock IdP behavior).
- [x] Integration: session idle timeout, absolute lifetime, revocation, central-status failure.
- [x] Integration: back-channel logout revokes sessions; second delivery is a no-op; invalid signature rejected; revoked session gets 401 on tickets/reports API.
- [x] Integration: `auth_source` cannot be set or altered from the client.
- [x] Integration: polling does not extend idle timer; real actions do.
- [ ] Integration: registration disabled; local admin login and logout still work.
- [ ] Regression: reports, photos, admin status flow, stats keep working with existing data and RLS.
- [ ] UI/E2E: portal -> CampusFix dashboard -> **Kembali** to the configured target; global logout from portal ends the CampusFix session.
- [x] Verify logs never contain code, tokens, secrets, or passwords.

## 4. Suggested execution order

1. Settle D1-D9 (Section 0).
2. Phase 1 security fixes (Section 1), shipped independently.
3. Phase 2 quick wins: shared frontend session module, escape helper, role vocabulary, tests/CI audit (Section 2).
4. SSO foundation: config (3.1), migration (3.2), session layer (3.5) behind `SSO_ENABLED=false`.
5. SSO login flow and mapping (3.3, 3.4) against a mock IdP, then against My-SUKA staging.
6. Frontend rework (3.7).
7. Back-channel logout, central validation, idle sync (3.6).
8. Deployment/proxy and registry (3.8). Owner: deployment team, see [docs/DEPLOYMENT_HANDOFF.md](DEPLOYMENT_HANDOFF.md).
9. Full test pass (3.9), then pilot with a small user group.
10. Disable local registration and password login for main users; keep local login only for approved operational accounts.

## 5. Deliverables (per the integration brief)

- [ ] Audit summary of existing implementation (this document plus findings).
- [ ] List of changed files with reasons.
- [ ] Migrations and rollback plan.
- [ ] New environment variables (no secret values).
- [ ] Endpoint list: callback, back-channel logout, session validation.
- [ ] Unit, integration, and e2e tests covering the acceptance checklist.
- [ ] Deployment and verification instructions.
- [ ] Open gaps list (do not declare SSO or global logout ready if back-channel or session validation is incomplete).

## 6. Definition of done

- [ ] No known XSS or dev-auth bypass remains; defaults are production-safe.
- [ ] SSO login creates exactly one local mapping per `sub` and a server-side session with backend-set `auth_source`.
- [ ] Callback lands on `/campusfix/dashboard`; all sessions show **Kembali** with a target selected by `kembaliTarget`.
- [x] Idle warning has no extend action; session expiry is automatic and redirects to the appropriate login page.
- [ ] Global logout, idle timeout, and central status checks revoke local SSO sessions.
- [ ] Existing reports, photos, roles, and RLS still work.
- [ ] No secrets or tokens in frontend, Git, or logs.
- [ ] All checklist items above ticked or explicitly deferred with a reason.
