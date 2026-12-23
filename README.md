# PROLEARN

PROLEARN is an MVP platform for learning through team-based software projects. It seats participants through staff-managed or automatic team formation and supports a structured Sprint submission and review workflow.

## Overview

Participants choose a role and project, confirm their availability, and work in a three-person team: Backend Developer, Frontend Developer, and Product Designer. Each team works against a fixed project version with defined Sprints, role-specific guidance, and a project deadline.

The goal is practical experience in implementation, communication, accountability, and collaborative problem-solving. The platform coordinates participation and evidence review; it is not a built-in code editor, chat service, or task board.

## Current status

The project is in the **MVP stage**. Account, project discovery, readiness, team formation, participant Workspace, Sprint submission, and Staff review flows are implemented. Team formation can be started by Staff or by the automatic arrival process in the project rules. The frontend is primarily Persian/RTL and currently targets laptop and desktop use.

Known incomplete areas:

- `/profile/setup` edits display name, timezone, language, interests, links, and skills through the existing profile APIs. Role selection and GitHub username stay on their existing flows.
- Participant Workspace and Sprint Detail reads are scoped to the active ProjectRun; a terminal-run participant history view is not implemented.
- Review feedback and history are available in Sprint Detail. A Workspace actionable-feedback summary is deferred.
- Helpdesk Lite Level 1 has a published six-week, six-Sprint definition. Healthchecks Lite and Event Ticketing Lite have catalog templates, but not published project versions.
- Automatic seating stores Ready Check and project-start email notices, but notice wording, the From address, and the absolute site URL are not decided. The send command does not call the provider until those runtime values are set.
- `expire_ready_checks` and `send_email_notices` are management commands. The repository does not install the five-minute operating-system scheduler that must wake them.
- Confirmed Ready Check members can remain in an open formation when no replacement exists. No maximum wait or cancellation rule is defined.

Docker build and local runtime validation are recorded in the current-state document. This does not establish validation of a particular hosted environment. PostgreSQL-backed changes and deployment acceptance still require developer-controlled validation.

## Features

### Participant workflow

- Email/password registration, login, logout, and session-based authentication.
- Role-aware project discovery, project-version details, technology-stack selection where applicable, and participation readiness.
- A 48-hour ReadyCheck with own-invitation confirmation or decline. Developer roles supply a GitHub username when confirming.
- Dashboard and Workspace views with team membership, Sprint states, deadlines, project resources, and repository/design links.
- Product Designer management of the active ProjectRun's design-workspace URL; other participant roles have read-only access.
- Submit, update before review, and resubmit Sprint evidence: a final GitHub commit URL from the canonical repository, a deployment URL, and an optional note. The server snapshots the current design-workspace URL.
- Per-submission review decisions and feedback, including current requested changes beside the resubmission action.

### Staff operations

- Manual formation from eligible readiness records, with one member per required role.
- Automatic formation and vacant-seat filling through the same formation services, using the oldest eligible readiness of each required role. The reserved system actor is recorded as `created_by` and `proposed_by`.
- Same-role replacement of declined or expired ReadyCheck slots while preserving historical records. Decline and the expiry command mark the seat vacant; the next arrival process fills it.
- Canonical GitHub repository setup, Sprint evidence inspection, review start, requests for changes, and acceptance through `/staff/formations`.
- Explicit opening of later Sprints and manual `INCOMPLETE` terminalization of eligible overdue ProjectRuns.
- Internal Django Admin access to accounts, catalog definitions, and runtime records, with service-backed lifecycle actions.

GitHub repository creation, invitations, and access management remain external/manual operations. The platform stores and validates references; it does not automate GitHub or Figma.


## Architecture and project structure

This repository contains a Django modular monolith and a React SPA. Backend services enforce lifecycle rules; selectors build read queries; API views and serializers expose those operations. Frontend API clients and view models are separate from page components.

```text
apps/
  accounts/       Custom user model and authentication
  profiles/       Profiles, roles, technology stacks, links, skills
  projects/       Versioned catalog, Sprint definitions, static work content
  formations/     Readiness, teams, ProjectRuns, Sprint submissions and reviews
  common/         Shared serializer utilities
config/           Settings, URLs, SPA entry view, WSGI and ASGI entrypoints
frontend/
  src/app/        Application setup and browser routes
  src/pages/      Public, participant, and Staff pages
  src/components/ Reusable and feature-specific UI
  src/lib/        API clients, response types, and view models
  src/styles/     Application styles
  public/         Root-addressable frontend assets
tests/            Backend domain, API, integrity, and deployment tests
Dockerfile        Frontend build, Python dependencies, static collection, runtime
```

`ProjectTemplate` identifies a project; `ProjectVersion` fixes its definition; `ProjectRun` is one team's execution. ReadyCheck happens before a Team and ProjectRun are created. Once all three current slots confirm, Sprint 1 becomes active; subsequent Sprints require Staff opening after the preceding Sprint is completed.

Submission updates create new history rows rather than editing earlier evidence. Each final review decision belongs to one submission. Database constraints and PostgreSQL triggers complement transactional services for membership, state transitions, deadlines, and append-only history. SQLite is not a substitute for these guarantees.

Sprint work items are static guidance, not individually tracked tasks. The MySQL references in Helpdesk's project content describe the participant assignment, not PROLEARN's PostgreSQL backend.

## Getting started

### Prerequisites

- Python **3.12 or 3.13** and `uv`.
- Node.js **24** and npm, matching the Docker frontend builder.
- A developer-managed PostgreSQL instance; PostgreSQL 17 is the documented baseline.
- Docker only if using the container workflow below.

Start in the repository root. Do not use a production or shared database for local setup or tests.

Django defaults to `DJANGO_DEBUG=false`. For local HTTP development, explicitly set `DJANGO_DEBUG=true` and `DJANGO_SECURE_COOKIES=false`. Local `.env` loading still requires `LOAD_LOCAL_ENV=1` in the process environment. The database-free build/check module is `config.settings_static`; production uses `config.settings`.

The Persian Runflare deployment guide covers the separate frontend/backend domains, environment variables, HTTPS activation, and rollback. See [Runflare production deployment](docs/runflare-production-fa.md).

## API

The JSON API is mounted at `/api/v1/`. Routes below are relative to that prefix; UUID placeholders identify exact resources.

| Area | Representative routes |
| --- | --- |
| Authentication | `GET auth/csrf/`, `POST auth/register/`, `POST auth/login/`, `POST auth/logout/`, `GET auth/me/` |
| Profile and discovery context | `roles/`, `technology-stacks/`, `profile/`, `profile/select-role/`, `profile/links/`, `profile/skills/`, `guest-context/` |
| Catalog | `levels/`, `projects/`, `projects/{project_id}/`, `project-versions/{project_version_id}/`, `project-versions/{project_version_id}/stack-selection/` |
| Readiness and formation | `project-readiness/me/`, Staff `project-readiness/` and `team-formations/`, `ready-checks/me/`, own ReadyCheck `confirm/` and `decline/` actions |
| Participant runtime reads | `project-runs/me/dashboard/`, `project-runs/me/workspace/`, `project-runs/me/sprints/`, `project-runs/me/sprints/{sprint_run_id}/` |
| Runtime actions | `project-runs/{project_run_id}/sprints/{sprint_run_id}/submit/`, Staff `open/`, `under-review/`, `request-changes/`, and `complete/` actions under the same Sprint path |
| Run management | Staff `project-runs/`, `project-runs/{project_run_id}/repository/`, `project-runs/{project_run_id}/incomplete/`; authorized designer/Staff `project-runs/{project_run_id}/design-workspace/` |

Authentication uses session cookies. The frontend includes credentials on requests and fetches a token from `auth/csrf/` before unsafe methods, sending it as `X-CSRFToken`. Same-origin requests remain supported. Separate frontend origins must be explicitly configured through `DJANGO_CORS_ALLOWED_ORIGINS` and `DJANGO_CSRF_TRUSTED_ORIGINS`; credentialed CORS is limited to `/api/`.

Backend authorization remains authoritative for own-user actions, exact ProjectRun membership, Staff operations, state, and deadlines. Submission and resubmission are rejected at or after the ProjectRun deadline; passing that deadline does not automatically close the run.

## Remaining work

The incomplete areas listed under Current status and further end-to-end/manual acceptance validation remain follow-up work.

Oldest-per-role automatic formation is implemented. Scored matching, Trust/penalty scoring, a separate candidate pool, post-start member replacement, deadline extensions, chat, runtime task management, and GitHub automation remain outside the current MVP implementation. They are not available features or deployment prerequisites.

## Contributing

1. Read [AGENT.md](AGENT.md), [the authoritative project rules](PROJECT_RULES_UPDATED_2026-09-11_EN.md), and [the current-state record](CURRENT_STATE_UPDATED_2026-08-26.md). For frontend changes, also read [FRONTEND_RULES.md](FRONTEND_RULES.md).
2. Keep changes scoped to one issue and preserve backend-owned authorization, lifecycle, and history rules.
3. Add focused regression coverage and run the relevant checks. Report PostgreSQL/manual validation separately from database-free results.
4. Submit a reviewable change with its purpose, affected contracts, test results, and any remaining validation. Do not include secrets, generated builds, or unrelated worktree edits.

Database/schema changes need explicit agreement; do not rewrite historical migrations. Some planning/handoff documents retain earlier phase descriptions, so check current code and tests before treating an older plan as implemented behavior.

## License

Licensed under the [MIT License](LICENSE).
