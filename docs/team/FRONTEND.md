# Frontend Role Guide

## Your area

Own `frontend/**` and the frontend handoffs:
`docs/FRONTEND_AI_HANDOFF.md`, `docs/FRONTEND_TODO.md`, and
`docs/ADMIN_STATS_FRONTEND_HANDOFF.md`. Backend owns API shapes and error
messages; consume the contract in `docs/API.md`.

## How it works now

`frontend/index.html` loads the report form and `frontend/js/app.js`.
`frontend/pages/login.html`, `frontend/pages/dashboard.html`,
`frontend/pages/admin.html`, and `frontend/pages/riwayat.html` use their
corresponding scripts in `frontend/js/`. Shared browser helpers are in
`frontend/js/common.js`; session and redirect behavior is in
`frontend/js/session.js`.

`frontend/js/config.js` exposes `API_BASE_URL` and `kembaliTarget`. The latter
accepts `auto`, `mysuka`, or `login`; an unknown value behaves like `auto`.
The checked-in API origin must be changed by Deployment to the agreed
same-origin route for cookie sessions. See
[deployment handoff section B](../DEPLOYMENT_HANDOFF.md#b-frontend-configuration).

`session.js` wraps API requests so a 401 redirects an SSO session to the
hard-coded My-SUKA login URL and a local session to the local expired-login
route. `fetchCurrentSession` defaults to that redirect behavior; the login page
passes `redirectOn401: false` so a missing session leaves the form visible.
`?kembali=1` also leaves the login form visible and removes that query
parameter. `?expired=1` clears the browser's saved auth hints and shows the
expired-session message. The `campusfix_auth_source` localStorage entry is a
redirect hint, not the backend's authorization source.

The dashboard's **Kembali** controls are plain links and never call logout,
revoke the server session, or clear browser state. `auto` selects a target from
the returned `auth_source`; the explicit modes override it. The admin page is
separate: an SSO admin gets a portal return link, while a local admin retains
the local logout control.

The idle warning tells users that they will be redirected to login. The client
rechecks the session around the warning/expiry boundary, retries transient
failures, and redirects after a 401. There is no extend-session action.

Admin rejection requires a reason of 1–1000 characters in the browser. The
`showProsesError` helper renders client validation and backend 422 details
inline with the same red style. Shared `escapeHtml` and safe-photo helpers are
in `frontend/js/common.js`; untrusted text should be escaped or assigned via
`textContent`. The HTML pages include Content Security Policy meta policies.

## What changed in this release

Frontend files changed in the release and their current change are listed
below. Review each file and formally accept it or request rework before merge.

| File | Change to review |
|---|---|
| `frontend/README.md` | Documents `kembaliTarget` modes. |
| `frontend/js/admin.js` | Adds session-aware error handling and consistent reject-reason validation/error rendering. |
| `frontend/js/app.js` | Uses the shared session redirect guard. |
| `frontend/js/config.js` | Adds the `kembaliTarget` configuration key. |
| `frontend/js/dashboard.js` | Adds plain Kembali links with automatic and override targets for both dashboard locations. |
| `frontend/js/login.js` | Supports `?kembali=1` and prevents the login-page session check from redirecting on 401. |
| `frontend/js/riwayat.js` | Uses the shared session redirect guard. |
| `frontend/js/session.js` | Centralizes 401 redirects and adds idle-warning rechecks and retry handling. |
| `frontend/pages/admin.html` | Limits the rejection-reason input to 1000 characters. |
| `frontend/pages/dashboard.html` | Updates the idle-warning message. |
| `frontend/tests/admin.test.cjs` | Covers matching validation/backend error styling. |
| `frontend/tests/session.test.cjs` | Covers session redirects, warning retries, login behavior, and Kembali links. |

## Your next actions

- Review and formally accept or rework every frontend file in the table above.
- Open question for the Frontend owner: The admin page differs from the dashboard. Its SSO link is labelled 'Kembali ke My-SUKA' and is hard-coded to https://mysuka.web.id/dashboard (frontend/js/admin.js, around the btnLogout handling), it ignores kembaliTarget, and local admins keep a real logout button. Decide whether to align it with the dashboard's Kembali rule; raise any backend need through a change request.
- Verify the `API_BASE_URL` deployment change with Deployment; do not make that
  production change yourself.
- Keep error handling aligned with `docs/API.md` and test with
  `node --test frontend/tests`.

## Do not touch

Do not change backend API behavior, migrations, production environment values,
secrets, proxy/TLS, or CI workflows directly. Request cross-role work through
the change-request process.

## Where to ask

Use [OWNERSHIP_AND_RULES.md](OWNERSHIP_AND_RULES.md) for change requests and
ownership questions. Raise API contract questions with Backend through that
process.
