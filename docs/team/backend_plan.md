# Backend Plan: My-SUKA SSO Integration

Date: 2026-12-08. Branch: `dev`. Role: Backend.
Allowed paths: `backend/app/**`, `backend/tests/**`, `docs/team/BACKEND.md`, this file.
Source: written answers from the My-SUKA backend team.

## Goal

Make the CampusFix backend match what the My-SUKA portal calls. Production
`GET /campusfix/sso-start` currently returns 404.

## Done locally (not committed or deployed)

- [x] `GET /campusfix/sso-start` alias for `sso_login`.
- [x] `POST /campusfix/api/backchannel-logout` alias; old paths kept.
- [x] Route registration test `backend/tests/test_sso_route_aliases.py`.
- [x] Backend tests: 214 passed, 1 skipped.

The client secret was received and copied to the local `.env` (reported by the
Backend developer). Never record its value in docs, Git or logs.

## Phase 1: widget summary

`GET /campusfix/api/widget/summary`, called by the portal with a Bearer JWT.

- [x] Add `verify_widget_jwt` in `app/services/sso.py`: RS256 with known `kid`,
  `iss`, `aud=campusfix`, `service_id=campusfix`, `typ=mysuka_widget`, UUID
  `sub`, `exp - iat <= 60`, leeway 30 s, `profile.status=active`.
- [x] No `sid` and no replay record: the token may be reused until `exp`.
- [x] The shared decoder currently requires `jti`. My-SUKA did not list `jti`
  for widget tokens, so do not require it for this token type. Keep it required
  for login and logout tokens.
- [x] Return only reports of the profile whose `mysuka_user_id` equals `sub`.
  Unknown or locally inactive users get zero counts and no items.
- [x] `active_count` = `pending` + `accepted` (proposed). `recent_items` at most
  10, short titles, body under 32 KB. `action_url=/campusfix/dashboard`.
  Leave out the optional badge fields.
- [x] Invalid or missing token returns 401. SSO disabled returns 503.
- [x] Check the rate limiter before applying it: portal calls may share one IP.
- [ ] The portal timeout is 1.5 s. A cold JWKS fetch may exceed it; measure.

## Phase 2: central status check

- [x] In `check_central_session_status`, treat 429 and 5xx as unreachable
  (`None`) so the existing grace period applies.
- [x] Keep `active=false` and other non-200 responses as inactive (fail closed).
- [x] Review `app/core/auth.py` to confirm grace and retry behavior.

## Phase 3: activity reporting

- [x] Send only `client_id`, `client_secret`, `sid`, `sub`.
- [x] Report at most once per minute per `sid`. Start with an in-process
  throttle (no migration; each worker counts separately).
- [x] Skip sessions without a `sid`.
- [x] Update existing tests that expect the old payload.

## Phase 4: tests and docs

- [x] Request tests for `/campusfix/sso-start` and
  `/campusfix/api/backchannel-logout`.
- [x] Widget tests: valid token, wrong `typ`/`aud`/`service_id`, expired,
  lifetime over 60 s, inactive profile, no access to other users' reports.
- [x] Tests for status 429/5xx and activity throttling.
- [x] Run `.venv\Scripts\python.exe -m pytest backend\tests -q`.
- [x] Update `docs/team/BACKEND.md` and `docs/API.md` with the new paths.
- [x] Confirm `backend/.env` is ignored by Git before any commit.

## Needs other roles

Deployment:
- [ ] On `campusfix.ahmadnajib.eu.cc`, route `/campusfix/sso-start`,
  `/campusfix/sso-callback`, `/campusfix/api/backchannel-logout` and
  `/campusfix/api/widget/summary` to the backend with the prefix kept.
- [ ] Map other `/campusfix/api/*` to `/api/*`; serve `/campusfix/dashboard`.
- [ ] Put the client secret in the production secret store (the local `.env`
  does not configure production).
- [ ] Set `SSO_ENABLED`, the `MYSUKA_*` variables, `SESSION_SECRET` and
  `SESSION_COOKIE_PATH=/campusfix`.
  - `MYSUKA_STATUS_URL=https://mysuka.web.id/api/sso/session/check`
  - `MYSUKA_ACTIVITY_URL=https://mysuka.web.id/api/sso/session/activity`
- [ ] Redact `code` and `state` from access logs.
- [ ] Back up, rehearse and apply migrations through 007 before the new backend.

Frontend:
- [ ] Fix the login link and page paths under `/campusfix`, released together
  with the `API_BASE_URL` change.

Project leader:
- [ ] Confirm with My-SUKA that `Caddyfile.lan` reflects production routing.

## Done when

Backend tests pass, then after deployment: portal login reaches
`/campusfix/dashboard`, global logout ends the CampusFix session, and the widget
shows the correct user's reports. No staging server exists, so test locally
first (My-SUKA suggests their `check-service.mjs`).
