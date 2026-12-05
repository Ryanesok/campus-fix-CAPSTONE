# Ownership and Working Rules

## Path ownership

The owner may change the listed path. Other roles are read-only unless the
owner gives written approval in the pull request.

| Path or area | Owner role | Other roles' permission |
|---|---|---|
| `backend/app/**`, `backend/alembic/**`, `backend/tests/**` | Backend | Read-only; written approval required for changes. |
| `backend/.env.example` variable names and defaults | Backend | Read-only; deployment may request a reviewed change. Production values remain deployment-owned. |
| `docs/API.md`, `docs/DATABASE.md`, `docs/AI_INTEGRATION.md`, `docs/DEVELOPMENT.md` | Backend | Read-only; written approval required for changes. |
| `frontend/**` | Frontend | Read-only; written approval required for changes. |
| `docs/FRONTEND_AI_HANDOFF.md`, `docs/FRONTEND_TODO.md`, `docs/ADMIN_STATS_FRONTEND_HANDOFF.md` | Frontend | Read-only; written approval required for changes. |
| Production environment values and secrets; reverse proxy; TLS; secret manager; running migrations in staging/production | Deployment | Read-only; backend supplies technical content on request. |
| `docs/DEPLOYMENT_HANDOFF.md` | Deployment | Read-only; backend supplies technical content on request. |
| `.github/workflows/**` (CI owner by default) | Deployment | Read-only; backend may propose changes through a change request. |
| `docs/CampusFix-Tech-Debt-and-SSO-Plan.md`, scope, priorities, decisions D1-D9, and contact with the My-SUKA team | Project leader | Read-only; owners may request changes through a change request. |
| `README.md` | Project leader | Read-only; written approval required for changes. |
| `docs/team/README.md`, `docs/team/OWNERSHIP_AND_RULES.md`, `docs/team/PROJECT_LEADER.md` | Project leader | Read-only; written approval required for changes. |
| `docs/team/RELEASE_NOTES_SSO_HARDENING.md` | Project leader | Read-only; section owners may correct their own section. |
| `docs/team/BACKEND.md` | Backend | Read-only; written approval required for changes. |
| `docs/team/FRONTEND.md` | Frontend | Read-only; written approval required for changes. |
| `docs/team/DEPLOYMENT.md` | Deployment | Read-only; written approval required for changes. |
| `run.bat`, `test.bat` | Shared: Backend and Frontend | Both Backend and Frontend sign-off are required; other roles are read-only. |

Do not deploy or change infrastructure from the application repository.

## Working rules

1. A pull request may change only paths owned by its author's role unless the other path owner gives written approval in that pull request.
2. Cross-role work starts as a change request, never as a direct edit to another role's paths.
3. Backend owns API shapes and error messages documented in `docs/API.md`; Frontend consumes those contracts, Frontend owns its configuration keys and hard-coded My-SUKA URLs, and Deployment owns production environment values.
4. Backend writes new additive migrations and never edits an applied migration; only Deployment runs migrations in staging or production, after a backup.
5. Secrets never appear in code, documentation, tickets, logs, or chat.
6. Only the Project leader contacts the My-SUKA team and records decisions; only the Project leader ticks Definition-of-Done items, and each owner ticks only its own checklist items.
7. Do not deploy or change infrastructure from the application repository.
8. Every pull request states its role, allowed paths touched, tests run and results, and documentation updated.
9. When Backend adds, renames, or removes a variable in `backend/.env.example`, it opens a change request to Deployment for the `docs/DEPLOYMENT_HANDOFF.md` section A table in the same pull request.

## AI coding-agent rules

Every Copilot task prompt starts with these two lines:

```text
Role: <backend|frontend|deployment|leader>
Allowed paths: <explicit repository paths>
```

The agent stops and reports instead of editing if the task needs a path outside
the allowed list. It never ticks plan items outside its role's section. It
reports every file it touched outside the allowed paths.

## Change request template

Copy and complete this request before cross-role work:

```text
Requesting role:
Owning role:
What is needed:
Why:
Files affected:
Deadline:
Acceptance check:
```

## CODEOWNERS proposal

The handles below are placeholders. The Project leader must create the real
CODEOWNERS file and enable branch protection in GitHub settings.

```text
backend/app/ @backend-team
backend/alembic/ @backend-team
backend/tests/ @backend-team
backend/.env.example @backend-team
frontend/ @frontend-team
.github/workflows/ @deployment-team
docs/API.md @backend-team
docs/DATABASE.md @backend-team
docs/AI_INTEGRATION.md @backend-team
docs/DEVELOPMENT.md @backend-team
docs/FRONTEND_AI_HANDOFF.md @frontend-team
docs/FRONTEND_TODO.md @frontend-team
docs/ADMIN_STATS_FRONTEND_HANDOFF.md @frontend-team
docs/DEPLOYMENT_HANDOFF.md @deployment-team
docs/CampusFix-Tech-Debt-and-SSO-Plan.md @project-leader
README.md @project-leader
docs/team/ @project-leader
docs/team/BACKEND.md @backend-team
docs/team/FRONTEND.md @frontend-team
docs/team/DEPLOYMENT.md @deployment-team
run.bat @backend-team @frontend-team
test.bat @backend-team @frontend-team
```

Later lines override earlier ones, so keep specific paths after general ones.

## Escalation

Ownership disagreements go to the Project leader.
