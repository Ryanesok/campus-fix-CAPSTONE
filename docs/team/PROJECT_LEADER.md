# Project Leader Guide

## Your area

Own scope, priorities, decisions D1-D9, contact with the My-SUKA team,
`docs/CampusFix-Tech-Debt-and-SSO-Plan.md`, and Definition-of-Done tracking.
This guide is written for project coordination; no coding knowledge is needed
to use it.

## How it works now

CampusFix lets students report facility problems with a photo and a location.
The backend can suggest a facility category from the photo. A reporter can
review the suggestion and track the report afterward. An admin can accept,
reject with a reason, or complete a report. My-SUKA SSO can create a
CampusFix session and map the My-SUKA identity to a local profile. Local login
remains available for approved operational accounts. The server expires
sessions after inactivity or the absolute lifetime. Deployment still needs to
connect the application to My-SUKA and verify global logout end to end.

## What is finished

- The application has server-side sessions, CSRF checks, idle and absolute
  expiry, central-status grace and retry handling, and back-channel logout.
- Reports, admin status changes, admin statistics, and local operational login
  remain part of the application.
- Migration 007 is the current required schema change for central-status retry
  tracking.
- The last full test run recorded 194 backend passes and 14 frontend passes;
  the PostgreSQL migration test is opt-in and is skipped when
  `MIGRATION_TEST_DATABASE_URL` is unset.

## What changed in this release

The release hardened SSO and session handling, added report and admin
validation, updated frontend navigation and expiry behavior, and expanded
automated tests. Team guides now assign review and change ownership by role.

## What is not finished or not verified

- Global logout is **not verified end to end**. D5 status/activity integrations
  and the signed back-channel contract still need confirmation from My-SUKA.
- D9 client registration, staging readiness, and secure client-secret delivery
  are not confirmed.
- The question about whether a logout with a `sid` should also revoke sessions
  whose stored `sid` is NULL is open with My-SUKA.
- Plan checkboxes and the 3.7 wording were updated by Backend, not by the Project leader; review the plan diff before accepting them.
- The developer reported that the opt-in test in
  `backend/tests/test_migrations_postgres.py` passed on a local disposable
  PostgreSQL database using stubbed auth/storage schemas. Reviewer and Copilot
  did not rerun it; it does not exercise Supabase authorization or Storage.
  Rehearsal on a copy of the real Supabase database is still pending (owner:
  Deployment).
- Production API origin, cookie path, access-log redaction, and startup
  configuration still require deployment verification.

## Decisions D1-D9

| Decision | Current status |
|---|---|
| D1: Provision a local Supabase Auth user and map its ID to `profiles.id`; store My-SUKA `sub` separately. | Decided and implemented. |
| D2: Serve the frontend and API on the same origin under `/campusfix`. | Decided; proxy and FastAPI path-prefix behavior still need deployment verification. |
| D3: Permit local password login only for approved operational accounts; disable public registration. | Policy decided and implemented; maintain the operational allowlist. |
| D4: Defer `PETUGAS_FASILITAS` until technician assignment is in scope. | Deferred. |
| D5: Confirm status checks, activity reporting, and signed back-channel logout with My-SUKA. | Blocked on My-SUKA confirmation and end-to-end verification. |
| D6: Store server sessions in PostgreSQL tables managed by Alembic. | Decided and implemented. |
| D7: Store state/PKCE transactions and replay IDs in PostgreSQL with expiry cleanup. | Decided and implemented. |
| D8: Map My-SUKA user roles to local `reporter`; grant `admin` only locally. | Decided and implemented. |
| D9: Confirm My-SUKA client registration, JWKS, staging exchange, and secure secret delivery. | Blocked; not confirmed. |

## Risks

- Starting the new backend before migration 007 can cause database errors.
- Migration 006 backfills profile email and removes duplicate pending link
  reviews; Deployment must rehearse it and back up first.
- Without confirmed status/activity endpoints, central session state may not
  stay synchronized; portal global logout is not proven.
- A wrong production API origin or cookie path can prevent browser sessions
  from working.
- Access logs must not retain callback authorization codes or state values.

## Your next actions

| Role | Next action | Blocked on |
|---|---|---|
| Backend | Support schema rehearsal and document the `sid IS NULL` behavior; keep D5 integration claims conditional. | Project leader's My-SUKA answers for the contract and `sid` question. |
| Frontend | Review and formally accept or request rework for the files listed in `FRONTEND.md`. | Deployment's same-origin API URL for production validation. |
| Deployment | Rehearse migrations on a database copy, set production routing/cookies/log redaction, and keep SSO disabled until prerequisites are confirmed. | Project leader/My-SUKA for registration and secret delivery; Backend for schema details as needed. |
| Project leader | Contact My-SUKA, record answers for D5/D9/`sid`, and coordinate go/no-go. | My-SUKA response. |

Only the Project leader contacts My-SUKA and records decisions. The role rules
are in [OWNERSHIP_AND_RULES.md](OWNERSHIP_AND_RULES.md).

## Questions for the My-SUKA team

- What is the supported central session-status endpoint and its request/response
  contract?
- What is the supported authenticated activity endpoint and its event contract?
- What is the signed back-channel logout contract, including issuer, audience,
  token type, replay ID, and `sid` matching?
- Is the CampusFix client registered with the exact callback, JWKS, launch, and
  exchange details, and how will the unique client secret be delivered securely?
- Do handoff tokens always carry `sid`? When a logout token contains `sid`,
  should CampusFix revoke sessions whose stored `sid` is NULL?

## Do not touch

Do not change another role's paths, contact My-SUKA through another role, or
tick another role's checklist items. Route cross-role work through a change
request.

## Where to ask

Use [OWNERSHIP_AND_RULES.md](OWNERSHIP_AND_RULES.md) for role boundaries and
change requests. Ownership disagreements go to the Project leader.
