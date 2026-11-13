# PROJECT_RULES.md

> Updated product/domain source of truth for PROLEARN as of 2026-09-11.
> This file preserves the established MVP scope and incorporates the latest approved changes.
> Automatic team selection was approved on 2026-11-10 and is defined in section 12A.
> Ready Check and project-start email notices were approved on 2026-11-12 and are defined in section 12B.

## 1. Product

- Target users: pre-junior / junior developers and product designers who need real team collaboration experience.
- The platform simulates structured project work.
- It is not an employer, recruitment marketplace, traditional course, or certificate-first product.
- Main outcome: practical teamwork experience + a defensible project result.

## 2. Platform Roles

MVP roles:
- `BACKEND_DEVELOPER`
- `FRONTEND_DEVELOPER`
- `PRODUCT_DESIGNER`

Rules:
- Every MVP team has exactly 3 active members: one of each role.
- Guests may select a temporary role for discovery.
- Registration remains email + password only.
- After authentication, the persisted role may be selected/changed only when lifecycle blockers do not exist.
- Role change is blocked while the user has an active ProjectReadiness, current Formation/ReadyCheck involvement, or an `ACTIVE` ProjectRun.
- No cancellation/withdrawal/leave flow is added merely to allow role change.
- Historical TeamMember role snapshots never change when profile role later changes.

## 3. User / Profile

Registration:
- email
- password

Profile supports:
- display name
- selected role
- timezone
- language
- interests
- profile/project/portfolio/case-study links
- GitHub username when collected for project participation

Rules:
- A user may have only one active `ProjectRun` at a time.
- Current profile data and historical project membership are separate.
- GitHub username is not collected at registration.
- GitHub username is collected during Ready Check when needed and then persisted on the profile for reuse.
- GitHub username is required for Backend Developer and Frontend Developer Ready Check participation and optional for Product Designer.
- During an `ACTIVE` ProjectRun, the GitHub account used for repository access should not be changed. Changing the profile value does not transfer repository access.
- Exceptional GitHub-account changes require manual coordination with Staff/support in the MVP.

## 4. Guest Context

Anonymous visitors may:
- select a temporary role
- browse projects
- view project details and role-specific information
- view available stack options

Anonymous visitors may NOT:
- confirm participation stack
- create ProjectReadiness
- enter Ready Check
- participate in a ProjectRun

Temporary session context may preserve:
- selected role
- exact selected ProjectVersion
- intended action
- safe internal return path

Do not create database Users for anonymous visitors.

## 5. Levels

Available levels:
- Level 1
- Level 2
- Level 3

Level means technical/project complexity, not years of professional experience.

Initial projects:
- Level 1 → Helpdesk Lite
- Level 2 → Healthchecks Lite
- Level 3 → Event Ticketing Lite

## 6. Technology Stacks

Supported project-role policies:
- `FIXED`
- `ALLOWLIST`
- `OPEN`

Rules:
- Stack policy belongs to a project role.
- `OPEN` does not permit arbitrary free text.
- Roles such as Product Designer may require no technical stack.
- Selected project stack is snapshotted historically.
- Stack confirmation requires authentication.

## 7. Project Model

`ProjectTemplate`, `ProjectVersion`, and `ProjectRun` are distinct.

Rules:
- Project definitions are versioned.
- Each ProjectRun remains tied to the exact ProjectVersion it started with.
- Future definition edits must not mutate active/historical runs.
- Project-specific content is data-driven, not slug-hardcoded.

## 8. Project UX / Data Boundaries

### Project Detail
Pre-participation discovery/decision page.

### Dashboard
Active ProjectRun orientation:
- project
- role/stack
- current Sprint
- deadline/status
- team summary
- next relevant action

### Workspace
Daily ProjectRun overview:
- overview
- Sprint journey
- team
- project resources
- canonical repository/design workspace references
- latest actionable Facilitator feedback for the current Sprint

Workspace is not the primary Sprint submission form.

### Sprint Detail
Primary Sprint-specific execution/review page:
- Sprint brief/state/timing
- static work items
- Submit / Resubmit
- append-only submission history
- complete review/feedback history

A same-ProjectRun `LOCKED` Sprint may be viewed read-only but cannot expose participant mutation/submission actions.

There is no Jira/Trello-style runtime task system in MVP.

## 9. Static Work Content

Static work items may be:
- shared/team-wide
- role-specific
- optionally stack-specific
- optionally associated with SprintTemplate

They are informational project content, not runtime tasks.

Do NOT implement runtime:
- task statuses
- task assignment
- task deadlines
- task submissions
- Kanban
- Todo workflow
- task completion percentages

## 10. Helpdesk Lite

General:
- Level: 1
- Duration: 6 weeks
- Sprint count: 6
- Expected effort: about 10–12 hours/week/member
- Team: Backend + Frontend + Product Designer

Backend:
- Django + DRF or ASP.NET Core + EF Core

Frontend:
- React
- TypeScript
- Vite
- React Router

Participant-project DB:
- MySQL 8 / InnoDB

Canonical Sprint plan:
- Sprint 1 — Product Foundation & Authentication
- Sprint 2 — Requester Ticket Experience
- Sprint 3 — Agent Workflow
- Sprint 4 — Collaboration & Ticket History
- Sprint 5 — Findability & Product Hardening
- Sprint 6 — Final Integration & Production Delivery

Rules:
- Each Sprint has shared/team work plus role-specific work.
- Testing happens throughout the project.
- Every Sprint must produce/review the current integrated increment.
- Deployment must not be postponed entirely to Sprint 6.

## 11. Healthchecks Lite / Event Ticketing Lite

Known:
- Healthchecks Lite → Level 2 → PostgreSQL
- Event Ticketing Lite → Level 3 → PostgreSQL

Detailed scope remains unresolved.
Do not invent it.

## 12. Team Formation

Scored matching, a separate Candidate Pool, and Trust-based ranking are not product rules.

Team formation has two legal starts. Staff may still form a team manually. The platform also forms and repairs teams automatically under section 12A. Both paths must call the same formation and replacement services. Neither path may bypass role, stack, membership, or Ready Check rules.

Rules for every team, whether it was started manually or automatically:
- exactly one Backend Developer
- exactly one Frontend Developer
- exactly one Product Designer
- unique users
- exact ProjectVersion consistency
- valid stack snapshots

A person who selected Backend may be seated only in the Backend slot. The same restriction applies to Frontend and Product Designer. One account is never treated as three members and is never seated in more than one role.

## 12A. Automatic Team Selection

Approved on 2026-11-10. This section is the product rule for choosing who enters Ready Check. It does not replace Ready Check confirmation, ProjectRun startup, Sprint review, or Staff's ability to form a team by hand.

Two processes exist. They must not be folded into each other.

### Arrival process

The arrival process runs after a participant's project-readiness request has been saved successfully. It does not run inside that save in a way that can roll the readiness back. Two participants who submit at the same moment remain two readiness records, identified by their own user accounts. Equal timestamps do not merge them into one request.

The time used for ordering is `ProjectReadiness.created_at`. There is no separate availability window. For people with the same `created_at`, the existing stable row identity keeps the requests distinct. Do not add a random draw for that tie.

For one exact ProjectVersion, the arrival process does these steps in order:

1. Fill vacant seats first. A vacant seat is a current Ready Check on an unconfirmed formation whose status is `DECLINED` or `EXPIRED`. Fill each such seat with the oldest eligible readiness of that same role and that same ProjectVersion. The user who currently occupies that seat is not eligible to fill it. If that user has created a new readiness, that new row is a separate request: it must not be used to put them straight back into the seat they just left. It may be used for a different formation once this seat has been filled by someone else, or when a new three-person team is being formed and they are not the occupant of the seat being filled.
2. After vacant seats have been considered, form new teams. While every one of the three roles still has at least one eligible unconsumed readiness, take the oldest eligible readiness of each role and form one team. Repeat until any of the three roles has no eligible readiness left. Then stop. Do not form a partial team.

Eligible means the readiness rules already used for Staff formation: unconsumed, active user, profile role still equal to the readiness role, valid stack snapshot for that exact project role, no unresolved Ready Check, and no active ProjectRun. Do not add Trust, skill ranking, or cross-role stack pairing.

If a role has nobody eligible, the arrival process does nothing further for that version. It does not cancel an existing formation, create a wait list, notify anyone that the seat is empty, or invent a retry policy. Silence here is required. Section 12B does not add a waiting notice for this case.

Staff manual formation stays available for exceptions. If Staff and the arrival process touch the same readiness, the existing formation locks decide the single winner. A consumed readiness cannot be used twice.

### Clock process

The clock process is separate from the arrival process. It does not choose the next person, and it does not start a new team.

Each Ready Check has its own 48-hour window, measured from the moment that person was seated in that slot. A replacement starts a new 48-hour window. Confirmed members are not put back on the clock because someone else's window ended.

The clock process runs on its own schedule, every five minutes, even when no participant is submitting a request. It is a management command woken by the operating system scheduler. It is not Celery, and it is not a timer inside the web request that saved the readiness. A delay of a few minutes after `expires_at` is acceptable. The participant still cannot confirm after `expires_at`; the command records the expiry so the arrival process can see a vacant seat.

For each current Ready Check whose own `expires_at` has been reached:

- If the status is `CONFIRMED`, do nothing.
- If the status is still `PENDING`, mark it `EXPIRED`.

Expiry removes that person from the confirming set. It does not delete the Ready Check row, and it does not set `is_current` to false. A formation must keep exactly three current role slots. An expired current slot is a vacant seat waiting for the arrival process. The historical row stays.

Decline is not the clock. When a member declines, that slot becomes `DECLINED` immediately and that person is out of this Ready Check. The next person is not chosen by the decline itself. The next arrival process fills that vacant seat. Other members are not emailed that this person declined or left.

If no eligible replacement exists, the formation stays open. Confirmed members stay in it. Do not cancel the formation. Do not add a maximum waiting time. What should happen to those confirmed members after a long wait is an unresolved decision. Do not invent it.

### System actor

Automatic formation and automatic seat filling still have to pass through the existing services, which require an active Staff actor for `created_by` and `proposed_by`. That actor must be a real `User` row with `is_staff` and no usable login. It is not a participant account, and it is not a human Staff member's personal account.

This system user is required by the rule and is not created yet. Implementing automatic selection must not silently pick a human Staff account instead.

### Explicitly deferred

Scored matching, Trust, and a separate Candidate Pool object remain out of scope. The queue is the existing unconsumed `ProjectReadiness` records.

## 12B. Email notices

Approved on 2026-11-12. A participant is not invited. The participant submits a project-readiness request. Seating that request on a Ready Check, and starting the ProjectRun after all three current members confirm, are the only events that send email.

There is no invitation, no invitation token, and no email that tells other users who was seated, who confirmed, who declined, or who left. A waiting notice is not sent when a seat stays empty. A notice is not sent when an empty seat is later filled. An earlier notice is not corrected by a later email. Confirmed members who remain in an open formation because no replacement exists are not emailed about that wait. That unresolved decision stays in section 12A.

### Ready Check seated notice

When a project-readiness request is seated on a Ready Check, one notice is stored for that Ready Check, addressed only to that user. Staff formation and automatic formation both do this, because both use the same seating services. The notice tells that user that their own request is on this Ready Check and that they can confirm or decline until this row's `expires_at`. It does not name anyone else.

`expires_at` is the deadline in the notice. Its origin is this Ready Check's `started_at`, the server time when this person was seated in `create_team_formation` or `replace_ready_check_member`. A replacement has a new `started_at` and a new 48-hour window. Confirmed members are not put back on the clock. A delay before send does not move `expires_at`.

The notice may be sent only while that Ready Check is still current, still `PENDING`, and the server time is still before `expires_at`. If the deadline has passed, the user has already confirmed or declined, or the row is no longer current, the notice is cancelled and is not sent.

The link is the existing Ready Check page. Confirm and decline still require that user's authenticated session.

### Project-start notice

When all three current members confirm and the `ProjectRun` is created, one notice is stored for each of those three users. It says the project has started. It does not name the other members and does not name anyone who earlier declined, expired, or left.

### Delivery

The business change and the intent to send are stored in one PostgreSQL transaction. Failure to send, or an unknown provider result, does not roll back seating or `ProjectRun` creation.

A management command sends stored notices every five minutes. The operating system scheduler wakes it. It is not Celery. This is the same operational shape as the Ready Check clock command.

Three identifiers stay separate:

- the business event, unique per Ready Check for the seated notice and unique per `ProjectRun` member for the project-start notice
- the provider idempotency key, created once with the row and not rotated by automatic retry
- the fencing token, changed on every claim

The provider is Resend. The claim is an atomic update and is committed before the provider call. A result is stored only when the fencing token still matches that claim. The stored payload is fixed at insert and is sent unchanged on every automatic retry.

Inside 24 hours of the first claim, an ambiguous result is retried on the next command run with the same key and the same payload. Resend must not create a second email for a key it has already accepted when the payload is identical. There is no separate attempt cap inside that window. After 24 hours, an unresolved send becomes `outcome_unknown`. It is not retried automatically and does not receive a new key. A definite provider rejection becomes `failed` and is not retried automatically.

Human recovery of `outcome_unknown` looks up the existing key at Resend first. If Resend already has the email, record acceptance and do not send. A new send is allowed only as an explicit recovery action with a new provider key. The old key is kept. That explicit send can duplicate if the lookup was wrong. It does not create a second business event.

Resend acceptance is not delivery to the inbox. Delay, spam, and bounce are outside this guarantee. The recipient is the user's registration email. This feature does not verify that address.

Notice wording, the `From` address, and the absolute site URL are not decided yet. Do not invent them while building the delivery mechanism. The mechanism may be built before those three are filled in.

## 13. Ready Check

- Duration: exactly 48 hours.
- Each proposed member confirms/declines only their own Ready Check.
- Decline or expiry removes only that member from the confirming set. Filling the vacant seat is the arrival process in section 12A, not part of the clock and not part of the decline action itself.
- Other confirmed/current members remain.
- When all three current members confirm, Team + ProjectRun are created exactly once.
- ProjectRun begins immediately when all three confirm; 48 hours is a maximum response window, not a mandatory wait.
- Successful Ready Check is the authoritative ProjectRun start point.
- Backend/server time is authoritative.
- Members are shown duration, Sprint cadence, weekly effort, and manual review expectations.
- Review may take several hours; the current operational expectation is around 8 hours, not a guaranteed SLA.
- Teams must submit early enough to leave practical time for review/fixes.
- Ready Check collects GitHub username when it is not already stored on the profile.
- GitHub username is required for Backend/Frontend and optional for Product Designer.
- A GitHub username entered in Ready Check is stored on the profile.
- UI must warn that the GitHub account used for an active ProjectRun should not be changed without Staff/support coordination.
- Changing the profile GitHub username does not automatically transfer repository access.
- The only emails for this step are the seated notice and, once all three current members confirm, the project-start notice in section 12B.

## 14. Team

`TeamMember` preserves snapshots of:
- user
- role
- selected stack when applicable

Later profile changes do not rewrite TeamMember history.

## 15. ProjectRun

MVP states:
- `ACTIVE`
- `COMPLETED`
- `INCOMPLETE`

Rules:
- ProjectRun is created `ACTIVE` only after successful full Ready Check.
- Backend records authoritative `started_at` and `deadline_at`.
- ProjectRun time never pauses for `SUBMITTED`, `UNDER_REVIEW`, or `CHANGES_REQUESTED`.
- Ordinary Sprint lateness does not move future planned deadlines or extend ProjectRun deadline.
- Only `ACTIVE` counts for the one-active-run rule.
- `COMPLETED` and `INCOMPLETE` are terminal.
- No Sprint transitions occur after ProjectRun terminalization.

Repository:
- After full Ready Check succeeds and Team + ProjectRun exist, Staff manually creates one private repository in the PROLEARN GitHub Organization for that ProjectRun.
- Repo creation and collaborator access are manual in MVP.
- The ProjectRun has one canonical GitHub repository root URL managed by Staff.
- One canonical repository may belong to only one ProjectRun; repository reuse across different ProjectRuns is not allowed.
- Staff may register, correct, replace, or clear the PROLEARN repository reference. Clearing the reference does not delete the GitHub repository, revoke access, remove collaborators, or perform any GitHub-side operation.
- Team members may use normal Git workflows: clone, branch, commit, push, pull request, merge.
- PROLEARN does not care how many commits are created.
- Sprint delivery identifies the exact final commit/revision being submitted.
- Repository access is based on GitHub username, not PROLEARN registration email.
- Canonical repository is expected to remain stable during the ProjectRun.
- Exceptional repo/account changes are Staff-coordinated and must not rewrite historical evidence.

Design workspace:
- ProjectRun has one current canonical design workspace URL (Figma or equivalent).
- Product Designer introduces it during Sprint 1.
- The current design URL is reused by default for later Sprints.
- Product Designer may update it when genuinely needed; Staff may correct it operationally.
- Changing current design URL must not rewrite historical SprintSubmission snapshots.

Completion:
- ProjectRun becomes `COMPLETED` only after Facilitator/Admin accepts the final Sprint.
- Completing the final Sprint completes the ProjectRun in the same transaction.

Incomplete:
- Deadline passage does not automatically terminalize the ProjectRun.
- At/after `deadline_at`, team submissions/resubmissions are blocked.
- A valid pre-deadline submission may still be reviewed after the deadline.
- Facilitator/Admin may manually mark overdue unfinished work `INCOMPLETE`.
- No MVP Extension workflow exists.

Repository behavior after ProjectRun completion/incompletion is deferred to post-MVP.

## 16. Sprint Runtime

States:
- `LOCKED`
- `ACTIVE`
- `SUBMITTED`
- `UNDER_REVIEW`
- `CHANGES_REQUESTED`
- `COMPLETED`

Flow:
`ACTIVE → SUBMITTED → UNDER_REVIEW`

Then:
`UNDER_REVIEW → COMPLETED`

or:
`UNDER_REVIEW → CHANGES_REQUESTED → SUBMITTED → UNDER_REVIEW`

Initialization/opening:
- At successful ProjectRun startup, Sprint 1 becomes `ACTIVE` immediately.
- Sprint 2..N remain `LOCKED`.
- Sprint 1 requires no manual Staff opening.
- Sprint 1 requires no designated submitter.
- Sprint N+1 cannot open before Sprint N is `COMPLETED`.
- Completing Sprint N does NOT auto-open Sprint N+1.
- For Sprint 2+, Facilitator/Admin explicitly opens the eligible next Sprint.

Submission authorization:
- Any authenticated, active, current TeamMember of the exact ProjectRun may submit/resubmit when Sprint/ProjectRun state and deadline rules permit.
- `designated_submitter` is no longer MVP business authority.
- The legacy nullable field may remain for compatibility/history, but it must not control activation, authorization, next_action, or participant UX.
- Actual actor is recorded by `SprintSubmission.submitted_by`.
- Submission happens from the corresponding Sprint Detail page.
- Submission does not equal approval.
- Resubmission happens inside the same Sprint after `CHANGES_REQUESTED`.
- Submission history is append-only.
- Submission/resubmission after ProjectRun deadline is forbidden.

Submission evidence:
- Each Sprint submission is an exact reviewable snapshot.
- ProjectRun repository URL is canonical and is not re-entered as the Sprint version identifier.
- Each SprintSubmission must identify one exact final commit/revision in the canonical ProjectRun repository.
- Repo URL or mutable branch alone is not sufficient.
- Each SprintSubmission includes the deployed URL for the current integrated increment when the ProjectVersion requires deployment; Helpdesk Lite requires deployment every Sprint.
- Current design workspace URL is the default design reference.
- Each SprintSubmission snapshots the design workspace URL used at submission time.
- Later design-workspace changes do not rewrite old SprintSubmission history.
- Existing `evidence` text is treated as an optional participant note.
- `submitted_by` and `submitted_at` are server-authoritative.

Final Sprint:
- Final Sprint is the SprintTemplate with the highest sequence in the fixed ProjectVersion.
- Do not introduce FinalSprint model or `is_final` solely for this rule.

## 17. Review / Facilitator

MVP review is manual.
No AI review.

Facilitator/Admin controls:
- opening eligible later Sprints
- review transitions
- requesting changes
- completing Sprints
- controlled ProjectRun terminalization

Review history:
- Review decisions are persisted as append-only records tied to the exact SprintSubmission being reviewed.
- Review history preserves reviewer, decision, participant-readable feedback, and server-authoritative review timestamp.
- `CHANGES_REQUESTED` requires non-empty Facilitator feedback explaining what must change.
- `COMPLETED` feedback may be optional.
- A resubmission creates a new SprintSubmission; later review is tied to that new submission.
- Earlier submission/review history is never overwritten.
- Workspace surfaces the latest actionable Facilitator feedback for the current Sprint.
- Sprint Detail shows the full submission/review history.

Staff UX:
- Sprint Review UI belongs in the existing minimal Staff area used for readiness/Formation.
- Do not build a separate large Staff dashboard solely for review.
- Staff can inspect final commit/revision, deployment, design reference, actual submitting member, and submission timestamp before review.

## 18. Deferred / Not Implemented Now

Do NOT implement now:
- Assessment
- Qualification
- Candidate Pool as a separate object
- scored Matching algorithm
- runtime Task lifecycle
- Trust algorithm
- Warning/removal disciplinary workflow
- post-start member departure/replacement/recovery
- Extension / Emergency Extension
- AI review
- built-in chat
- GitHub automation

GitHub repository creation/access remains manual in MVP.

## 19. Current Unresolved Decisions

Do not invent behavior for:
- detailed Healthchecks Lite scope
- detailed Event Ticketing Lite scope
- final Qualification scope
- scored Matching and any separate Candidate Pool
- stack effects on future scored Matching
- what happens to confirmed Ready Check members who stay in an open formation because no replacement exists
- the system Staff user record required by automatic team selection
- repository-access/ownership behavior after ProjectRun completion/incompletion
- all Extension rules
- post-start member replacement/recovery mechanics
- future `FAILED` transition details
- warning thresholds/timers
- Trust scoring
- Ready Check and project-start notice wording
- the notice `From` address
- the absolute site URL used in notice links
- exact deployment provider

The MVP ProjectRun state machine is finalized as `ACTIVE`, `COMPLETED`, `INCOMPLETE`.

## 20. Agent Rules

- Treat this file as product/domain source of truth.
- Do not silently change accepted rules.
- Do not turn proposals into product rules.
- Do not invent unresolved behavior.
- If an unresolved rule blocks implementation, report it.
- Platform backend uses Python + Django + DRF + PostgreSQL.
- PostgreSQL remains the source-of-truth database.
- Frontend must not become a second source of business logic.
- GitHub automation is out of MVP scope.
- Do not add runtime task lifecycle.

## Database Execution & Testing Boundary

- Codex owns database architecture, models, constraints, transactions, migrations source files, APIs, permissions, and tests.
- Codex must NOT connect to or modify the user's real PostgreSQL `platform_db`.
- Codex must NOT run real migrations against `platform_db`.
- Codex must NOT create disposable PostgreSQL clusters/environments.
- PostgreSQL-dependent tests must be written correctly but reported as:
  `WRITTEN - MANUAL POSTGRESQL VALIDATION REQUIRED`
  until the user executes and confirms them.
- The user performs real PostgreSQL migration execution and final DB-dependent validation.
- Codex must never weaken DB tests or replace PostgreSQL semantics with SQLite/mocks simply to execute tests itself.
- Never request/read/expose developer secrets or real DB credentials.
