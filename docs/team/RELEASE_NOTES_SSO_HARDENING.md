# SSO Hardening Release Notes

This release was implemented under the Backend role but changed backend,
frontend, deployment/CI, and documentation areas. Each owning role must review
its changes before merge.

## Backend

- `backend/.env.example` — adds the central-status retry setting name and comment.
- `backend/app/api/routes/reports.py` — validates report text/admin notes and reports meaningful activity after report changes.
- `backend/app/api/routes/sso.py` — handles login, callback, and transactional back-channel logout.
- `backend/app/core/auth.py` — enforces cookie sessions, central-status grace, and shared retry throttling.
- `backend/app/core/config.py` — defines SSO, session, and central-status settings.
- `backend/app/core/session.py` — creates, checks, extends, and revokes server-side sessions.
- `backend/app/main.py` — validates startup settings and logs status/activity integration warnings.
- `backend/app/models/profile.py` — stores the local and My-SUKA profile fields.
- `backend/app/models/sso.py` — defines session, transaction, replay, and account-link tables.
- `backend/app/schemas/report.py` — validates report and admin-note text.
- `backend/app/services/cleanup.py` — purges expired SSO records and aged sessions.
- `backend/app/services/sso.py` — verifies SSO/logout JWTs, provisions profiles, and reports meaningful activity.
- `backend/alembic/versions/006_link_reconciliation.py` — backfills profile email and adds reconciliation indexes.
- `backend/alembic/versions/007_central_attempt_throttle.py` — adds the shared central-status attempt timestamp.
- `backend/tests/test_activity_paths.py` — covers activity reporting paths.
- `backend/tests/test_admin_note_rules.py` — covers rejection-note rules.
- `backend/tests/test_central_status_grace.py` — covers outage grace and retry throttling.
- `backend/tests/test_cleanup.py` — covers expiry cleanup and replay-token retention.
- `backend/tests/test_migrations_postgres.py` — adds an opt-in PostgreSQL upgrade/downgrade test.
- `backend/tests/test_sso.py` — covers SSO flow, provisioning, logout, and successful-flow log leaks.
- `backend/tests/test_sso_fixes.py` — covers logout replay/SID handling and pending-review conflicts.
- `backend/tests/test_sso_matrix.py` — adds callback-error, expiry, auth-source, log-leak, report, and statistics regressions.
- `backend/tests/test_startup_sso_checks.py` — covers startup guards and missing endpoint warnings.

## Frontend

- `frontend/README.md` — documents `kembaliTarget` modes.
- `frontend/js/admin.js` — adds reject-reason validation and consistent inline error rendering.
- `frontend/js/app.js` — respects the shared session redirect guard.
- `frontend/js/config.js` — adds `kembaliTarget`.
- `frontend/js/dashboard.js` — adds plain Kembali links and automatic/override targets.
- `frontend/js/login.js` — supports `?kembali=1` and avoids login-page redirects on 401.
- `frontend/js/riwayat.js` — respects the shared session redirect guard.
- `frontend/js/session.js` — centralizes 401 redirects and rechecks idle expiry.
- `frontend/pages/admin.html` — caps the rejection-reason input length.
- `frontend/pages/dashboard.html` — updates the idle-warning message.
- `frontend/tests/admin.test.cjs` — tests shared red styling for validation and backend errors.
- `frontend/tests/session.test.cjs` — tests redirects, warning retries, login behavior, and Kembali links.

## Deployment and CI

- `.github/workflows/test.yml` — adds a step running `node --test frontend/tests`.
- `docs/DEPLOYMENT_HANDOFF.md` — documents environment, routing, migration, startup, rollback, and smoke-test requirements.

## Documentation

- `README.md` — links to the team documentation index.
- `docs/API.md` — documents the admin-note 422 contract.
- `docs/CampusFix-Tech-Debt-and-SSO-Plan.md` — records implementation and open checklist items.
- `docs/DEVELOPMENT.md` — documents the opt-in PostgreSQL migration test.
- `docs/team/README.md` — indexes the role guides.
- `docs/team/OWNERSHIP_AND_RULES.md` — defines path ownership and cross-role process.
- `docs/team/BACKEND.md` — describes backend behavior and next actions.
- `docs/team/FRONTEND.md` — describes frontend behavior and review actions.
- `docs/team/DEPLOYMENT.md` — lists go-live prerequisites.
- `docs/team/PROJECT_LEADER.md` — summarizes status, decisions, risks, and My-SUKA questions.

## Changes made outside the Backend role

The owning role must review every item below before merge and may request
rework:

| Path | Owner role | Change |
|---|---|---|
| `frontend/README.md` | Frontend | Documents Kembali configuration. |
| `frontend/js/admin.js` | Frontend | Adds reject validation and shared inline errors. |
| `frontend/js/app.js` | Frontend | Uses shared redirect-state handling. |
| `frontend/js/config.js` | Frontend | Adds the Kembali target key. |
| `frontend/js/dashboard.js` | Frontend | Adds Kembali links and target selection. |
| `frontend/js/login.js` | Frontend | Adds `kembali=1` handling and non-redirecting session lookup. |
| `frontend/js/riwayat.js` | Frontend | Uses shared redirect-state handling. |
| `frontend/js/session.js` | Frontend | Adds shared 401 redirects and expiry rechecks. |
| `frontend/pages/admin.html` | Frontend | Caps rejection-reason input length. |
| `frontend/pages/dashboard.html` | Frontend | Updates idle-warning text. |
| `frontend/tests/admin.test.cjs` | Frontend | Adds admin error-style coverage. |
| `frontend/tests/session.test.cjs` | Frontend | Adds session and Kembali regressions. |
| `.github/workflows/test.yml` | Deployment | Adds a step running `node --test frontend/tests`. |
| `docs/DEPLOYMENT_HANDOFF.md` | Deployment | Adds deployment prerequisites and verification notes. |
| `README.md` | Project leader | Adds the team-docs link. |
| `docs/CampusFix-Tech-Debt-and-SSO-Plan.md` | Project leader | Ticks checklist items; rewrites 3.7 Kembali lines; adds notes under 3.8 and migration-test items under 3.2; adds the team-docs link. |
| `docs/team/FRONTEND.md` | Frontend | Written by Backend; Frontend must review its own guide. |
| `docs/team/DEPLOYMENT.md` | Deployment | Written by Backend; Deployment must review its own guide. |
| `docs/team/PROJECT_LEADER.md` | Project leader | Written by Backend; the Project leader must review their own guide. |
| `docs/team/README.md` | Project leader | Written by Backend; the Project leader reviews it. |
| `docs/team/OWNERSHIP_AND_RULES.md` | Project leader | Written by Backend; the Project leader reviews it. |
| `docs/team/RELEASE_NOTES_SSO_HARDENING.md` | Project leader | Written by Backend; the Project leader reviews it. |

This release also broke rules 1 and 2 of `docs/team/OWNERSHIP_AND_RULES.md`
because it was made before those rules existed; every row in the table is
therefore pending owner approval.

Plan checkboxes were ticked by Backend and its tooling, which conflicts with rule 6. The Project leader must review the whole diff of `docs/CampusFix-Tech-Debt-and-SSO-Plan.md` and confirm or revert each tick before merge.

## Test status

- Backend: 194 passed, 1 skipped.
- Frontend: 14 passed.
- The opt-in test in `backend/tests/test_migrations_postgres.py` is skipped
  when `MIGRATION_TEST_DATABASE_URL` is unset. The developer reported that it
  passed on a local disposable PostgreSQL database using stubbed auth/storage
  schemas; Reviewer and Copilot did not rerun it. It does not exercise Supabase
  authorization or Storage. Rehearsal on a copy of the real Supabase database
  is still pending (owner: Deployment).

## Breaking changes and deployment requirements

- The new backend requires migration 007 before it starts.
- Deployment must change `API_BASE_URL` to the agreed same-origin API route and
  set `SESSION_COOKIE_PATH` to `/campusfix`; otherwise cookie sessions will not
  work correctly.
