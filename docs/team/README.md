# CampusFix Team Docs

Start with the guide for your role. The ownership rules apply to all work in
this repository.

| Role | Read first | Owns |
|---|---|---|
| Backend | [BACKEND.md](BACKEND.md) | Backend application, migrations, tests, backend configuration names/defaults, and API/database/AI contracts. |
| Frontend | [FRONTEND.md](FRONTEND.md) | Browser pages, JavaScript, frontend configuration, and frontend handoffs. |
| Deployment | [DEPLOYMENT.md](DEPLOYMENT.md) | Production values and secrets, hosting, proxy/TLS, and staging/production migration execution. |
| Project leader | [PROJECT_LEADER.md](PROJECT_LEADER.md) | Scope, priorities, decisions D1-D9, My-SUKA contact, and Definition-of-Done tracking. |

Read [OWNERSHIP_AND_RULES.md](OWNERSHIP_AND_RULES.md) before changing files.
The [SSO hardening release notes](RELEASE_NOTES_SSO_HARDENING.md) list changes
that still need review by their owning roles.

## Existing project references

- [SSO plan](../CampusFix-Tech-Debt-and-SSO-Plan.md)
- [Deployment handoff](../DEPLOYMENT_HANDOFF.md), including the environment
  table in [section A](../DEPLOYMENT_HANDOFF.md#a-backend-environment-variables)
- [API contract](../API.md)
- [Database guide](../DATABASE.md)
- [AI integration guide](../AI_INTEGRATION.md)
- [Frontend handoff](../FRONTEND_AI_HANDOFF.md)
- [Development and migration-test instructions](../DEVELOPMENT.md)

The deployment handoff's section A is the single source of truth for backend
environment-variable purposes and production rules. This index does not repeat
that table.
