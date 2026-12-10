# BriefReady --- Round 3 Antigravity Engineering Specification

**Team:** SM51\
**Competition:** CodeCrafters India 2026 --- Round 3\
**Repository:** https://github.com/suvakkeenmanoj/BriefReady\
**Live frontend currently reported:**
https://brief-ready-opal.vercel.app/\
**Backend:** FastAPI; verify the actual production host from
repository/deployment configuration before changing it.

This document is the authoritative product and engineering specification
for Round 3. Read it before editing code.

------------------------------------------------------------------------

## 1. Operating rules for Antigravity

1.  Audit the existing repository before changing anything.
2.  Do not rebuild the application from scratch.
3.  Preserve working Round 2 behaviour and API compatibility unless a
    change is necessary and explained.
4.  Do not remove or disable current Vercel/backend production
    deployments during development.
5.  Do not deploy experimental changes to production without the
    developer's explicit approval.
6.  Do not invent test results, screenshots, deployment status,
    evidence, or feature completion.
7.  Do not delete user data, environment files, deployment resources,
    branches, or existing functionality.
8.  Make small, reviewable changes, with tests for each meaningful
    behaviour.
9.  If requirements conflict or the codebase does not support a safe
    assumption, stop and explain the issue.
10. Do not start implementation until M0 baseline findings have been
    presented and approved.

## 2. Product definition and Round 2 baseline

BriefReady is an evidence-first AI workspace that converts informal
client messages into verified project briefs, clarification questions,
and actionable deliverables.

Round 2's implemented workflow, which must be preserved and
regression-tested: - Original client request input. - AI-assisted
requirement extraction. - Three-state classification: CONFIRMED,
UNCLEAR, MISSING. - Deterministic source-quote verification. -
Clarification question generation. - Confirmed-only project brief, with
unresolved items clearly marked. - Deliverables checklist. -
Completeness analysis/cross-domain checks. - Structured results
dashboard and existing copy/download workflows. - Gemini integration and
configured model fallback/quota handling.

These are baseline claims to verify against code and tests, not
permission to assume every edge case is correct.

Core principle: AI may interpret the client's words, but unsupported
assumptions must never silently become confirmed project scope.

## 3. Critical Round 2 limitations that Round 3 MUST fix

These limitations were explicitly identified in the Round 2 submission.
They are not optional polish; they are required quality work and must be
addressed alongside the three committed improvements.

### L1 --- Evidence-to-question reconciliation is incomplete

Problem: - The system may generate clarification questions for
information the client already supplied. - Requirement extraction,
deterministic completeness checks, and question generation do not
consistently reconcile evidence across stages. - Broad/incomplete
matching can create false MISSING findings or unnecessary questions.

Required fix: 1. Establish one reconciled representation of extracted
requirements and their verified source evidence. 2. Before a
completeness finding or clarification question is emitted, check whether
the original request or latest clarification response already provides
the information. 3. Match by meaning and context, not only exact
keywords. 4. Distinguish a genuinely absent decision from a decision
that is present but vague, conditional, contradictory, or only partially
specified. 5. Link each question to the unresolved requirement/finding
that justifies it. 6. Suppress duplicate questions and questions already
answered by the current project state. 7. If evidence is ambiguous, ask
a precise follow-up rather than incorrectly marking it confirmed or
missing.

Acceptance tests: - Client states a payment method clearly: no
missing-payment question. - Client states a payment method vaguely:
UNCLEAR with a focused question. - Client provides a detail in a later
clarification: corresponding question becomes answered/resolved. - Same
concept is phrased differently in the client text: semantic
reconciliation prevents a false missing finding. - A truly absent
decision still generates a question. - No duplicate questions for the
same unresolved decision.

### L2 --- Completeness accuracy is limited

Problem: - Generic completeness checks may miss context-specific
decisions or flag irrelevant ones. - Conditional relationships and
domain context may not be sufficiently understood.

Required fix: 1. Inspect existing completeness rules and domain coverage
before changing them. 2. Make checks context-aware and evidence-aware.
3. Reconcile completeness findings with extracted requirements and
verified evidence. 4. Do not report an item as missing if the client has
already supplied sufficient evidence. 5. Distinguish NOT_APPLICABLE,
CONFIRMED, UNCLEAR, and MISSING internally if appropriate; preserve the
established public three-state contract unless a justified API evolution
is approved. 6. Explain why each completeness finding matters. 7. Test
across different project domains, not just e-commerce.

Acceptance tests: - Existing evidence satisfies a completeness category
and the finding is not falsely reported missing. - A contextually
irrelevant category is not raised as a mandatory question. -
Domain-specific critical decisions are identified. - Ambiguous evidence
remains unresolved rather than being guessed. - Existing cross-domain
completeness tests continue to pass.

### L3 --- Complex conflict understanding is limited

Problem: - Existing basic direct-conflict handling does not reliably
reason across multiple passages, conditions, and exceptions.

Required fix: Implement the advanced evidence intelligence described in
Improvement 1 below, with tests for both genuine conflicts and
compatible conditional rules.

### L4 --- External AI dependency and reliability

Problem: - Gemini free-tier quotas, rate limits, temporary
unavailability, malformed responses, or timeouts can interrupt analysis.

Required fix: 1. Audit existing Gemini model fallback and quota
handling; preserve working mechanisms. 2. Use bounded retries and
configured fallback models only where valid. 3. Distinguish
quota/rate-limit, timeout, unavailable provider, malformed AI output,
invalid input, and internal errors. 4. Return actionable user-facing
errors without exposing secrets or stack traces. 5. Preserve the last
successfully saved project state when an AI call fails. 6. Keep
deterministic evidence verification and impact scoring independent of
model claims. 7. Ensure the application never presents stale analysis as
the result of a failed latest operation.

Acceptance tests: - Primary model quota/rate-limit. - Primary model
unavailable with configured fallback. - All configured providers
unavailable. - Timeout. - Malformed structured response. - Invalid user
input. - Failed clarification analysis does not corrupt or overwrite the
last known-good project state.

------------------------------------------------------------------------

## 4. Three committed Round 3 improvements

All three must work end-to-end across domain logic, API/data contracts
where needed, frontend, persistence, error handling, and tests.

### Improvement 1 --- Advanced Evidence Intelligence & Conditional Conflict Analysis

Implement: 1. Multiple supporting passages for a requirement. 2. Exact
traceability to the source containing each passage. 3. Detection of
contradictions across distant passages in a long request. 4. Conflict
analysis across the original request and the latest clarification stage.
5. Distinction between genuine contradictions, compatible conditional
rules, exceptions, and possible conflicts. 6. Structured explanation of
why statements conflict or are compatible. 7. Clarification question for
unresolved interactions. 8. Deterministic verification of every quoted
evidence item against its own source. 9. Ambiguous relationships remain
uncertain and require human review. 10. Missing information is not
itself a contradiction.

Suggested conflict data (adapt existing models): - conflict ID -
involved requirement IDs - relationship: CONTRADICTION /
CONDITIONAL_OVERLAP / POSSIBLE_CONFLICT - explanation - evidence items
with source ID, exact quote, and reliable offsets/locator - resolution
status: UNRESOLVED / RESOLVED / NEEDS_REVIEW - linked clarification
question

Example: - "Shipping is free for all orders." - "Shipping costs ₹50 for
orders below ₹2,000." - "Shipping is free for premium members." - "Large
appliances have an additional ₹100 handling charge."

The system should detect potential conflict between general
free-shipping and under-₹2,000 shipping rules, while recognising premium
membership and appliance handling may be separate conditions. It must
not invent how these rules interact. Ask a focused question if the
interaction remains ambiguous.

Acceptance criteria: - Multiple passages can support one requirement. -
Conflict may involve multiple statements. - Every quote maps to the
correct source and is deterministically verified. - Compatible
conditions are not automatically flagged as direct contradictions. -
Explanation is understandable to a developer. - Tests cover direct,
distant, conditional, exception, ambiguous, no-conflict, and
unverifiable-quote cases.

### Improvement 2 --- Impact-Based Decision Prioritisation

Score eligible unresolved decisions (at least UNCLEAR and MISSING) using
their contextual impact on: - Scope - Budget/cost - Timeline/deadline -
Technical architecture/implementation - Operational or delivery risk

Required levels: HIGH, MEDIUM, LOW.

Illustrative defaults from the proposal: - Budget, payment method,
delivery deadline: often HIGH. - Administrator permissions: often
MEDIUM. - Colour preferences: often LOW.

These are examples, not universal hard-coded rules. Context can change
priority: accessibility or compliance requirements may be HIGH.

For every ranked decision, show: - Priority. - Context-grounded
reason. - Risk if left unresolved. - Related
requirement/finding/conflict. - Related clarification question.

Prefer transparent deterministic scoring and documented
rules/thresholds. AI may help extract context but must not be the sole
opaque priority authority. Do not confuse uncertainty with impact. Do
not mark every item HIGH.

Acceptance criteria: - Every eligible unresolved decision has a valid
priority, reason, and risk. - Context changes priority where
appropriate. - Ordering and tie-breaking are deterministic. - Confirmed
requirements are excluded from unresolved ranking. - Tests cover
HIGH/MEDIUM/LOW, contextual exceptions, ties, and missing metadata.

### Improvement 3 --- Interactive Client Clarification & Persistent Project Refinement Workspace

Build a browser-based workspace for separate client projects without
mandatory login or cloud accounts.

Required: 1. Create, rename, switch, and delete separate project
workspaces. 2. Save and resume projects in the same browser. 3. Preserve
the original client request. 4. Allow a developer to submit a new client
clarification response against the latest project state. 5. Reconcile
the new response with the original request and the immediately
previous/latest analysis stage. 6. Identify answered, partially
answered, unanswered, and superseded questions. 7. Recognise new
requirements in the latest response. 8. Detect contradictions between
the latest response and the latest previous project analysis. 9. Update
requirement states, evidence, conflicts, priorities, completeness
findings, clarification questions, brief, and checklist together. 10.
Support custom checklist tasks. 11. Support Markdown/plain-text export.
12. Support JSON export/import for portability. 13. Preserve the last
successfully saved state if analysis/import/update fails.

### Important M3 scope clarification: do NOT store the entire client conversation history

The developer explicitly does NOT want BriefReady to become a full
chat-history archive.

The product needs only enough context to refine the current project
accurately: - Keep the original client request as the baseline source. -
Keep the latest successfully accepted project analysis/state. - Keep the
latest client clarification response (and, if needed, the immediately
previous stage needed to compare the change). - Update the current
project snapshot after successful reconciliation. - Do not require
storage of every message, every conversation turn, or a complete
chronological chat transcript. - Do not build a chat application or a
message-by-message archive.

The purpose of retaining the previous stage is to detect whether the new
client response contradicts the latest known project understanding. Once
the new response has been reconciled successfully, the current snapshot
becomes the new latest state. Preserve only the minimum prior-stage
context needed for safe comparison/recovery, not an unlimited
conversation log.

Recommended logical model: - `original_request`: immutable baseline
text. - `latest_clarification_response`: most recent client response
submitted for refinement. - `previous_project_snapshot`: immediately
previous successfully accepted analysis, retained only as needed for
comparison/rollback. - `current_project_snapshot`: latest accepted
reconciled requirements, classifications, conflicts, priorities,
questions, completeness results, brief, and checklist. - `updated_at`,
`schema_version`, stable project ID. - Optional concise change summary
explaining what changed between the previous and current snapshot.

Do not persist every prior clarification response. Do not claim the
application has a full audit trail or full conversation history. Clearly
document this deliberate storage boundary.

#### Required example workflow for Antigravity

Initial client request: \> "Build an e-commerce website. It should
support online payments and cash on delivery. Delivery should be
completed within five days."

After initial analysis, the latest project snapshot records: - Payment:
online payment and cash on delivery are confirmed. - Delivery deadline:
five days is confirmed. - Related evidence is verified. - Current brief
and checklist are generated.

Now the developer receives a new client clarification response: \> "We
have decided not to offer cash on delivery. Customers must pay online
only."

The developer opens the same project and submits this new response as a
clarification to the latest analysis.

Expected BriefReady behaviour: 1. Load the original request and latest
accepted project snapshot. 2. Compare the new clarification with the
immediately previous project understanding. 3. Detect that "cash on
delivery" in the original request conflicts with the new "online only"
clarification. 4. Do not silently overwrite the old requirement or mark
both payment methods as currently confirmed. 5. Mark the payment
decision as changed/resolved according to the new explicit client
instruction, while retaining the original request as the baseline
source. 6. Show the conflict/change explanation and evidence from both
the original request and latest clarification. 7. Mark any
payment-related clarification question answered or superseded if the new
response resolves it. 8. Recompute priorities, completeness findings,
project brief, and deliverables checklist. 9. Save the new current
snapshot only after successful validation. 10. Replace the retained
latest clarification/previous-stage comparison context as appropriate;
do not archive an unlimited chain of client messages.

Second example: if the latest response says "Cash on delivery should
remain available only for orders below ₹2,000," BriefReady should
recognise a conditional rule rather than treating it as a simple
contradiction with no resolution. It should update the current payment
rule to represent online payment plus conditional COD, and ask a
follow-up only if a necessary detail remains ambiguous.

This workflow is central to M3 and must have automated tests.

#### Persistence and import/export

-   Use IndexedDB or another suitable browser storage mechanism after
    evaluating the existing frontend architecture; explain the choice.
-   Version the project JSON schema.
-   Validate imported JSON schema, size, version, and required fields
    before changing local data.
-   Treat imported JSON as untrusted input.
-   Avoid silently overwriting an existing project; handle duplicate IDs
    explicitly.
-   Use atomic/transactional updates where possible.
-   A failed AI analysis must not replace the last good snapshot.
-   Explain that browser storage is browser/device-specific, not cloud
    backup, and not a security boundary.

Acceptance criteria: - Two or more projects can be created and switched
without data mixing. - Projects survive refresh/browser restart in the
same browser. - Original request remains unchanged. - Only the latest
clarification stage and necessary immediately previous snapshot are
retained; no full conversation archive. - New response is compared with
latest previous project analysis. - Contradictory and conditional
updates are handled correctly. - All derived outputs synchronise. -
Custom checklist tasks survive refresh and JSON round-trip. - JSON
export/import reconstructs a project in a clean browser. -
Invalid/oversized/unsupported JSON does not corrupt existing projects. -
Failed analysis preserves the last successful state. -
Markdown/plain-text exports contain the current project state and
unresolved decisions.

------------------------------------------------------------------------

## 5. End-to-end product workflow

1.  Open BriefReady.
2.  Create a named project workspace.
3.  Paste the original client request.
4.  Analyse the request.
5.  Review CONFIRMED, UNCLEAR, and MISSING requirements with verified
    evidence.
6.  Review completeness findings, ensuring evidence-to-question
    reconciliation prevents false missing items.
7.  Review conflicts and conditional relationships.
8.  Review unresolved decisions ranked HIGH/MEDIUM/LOW with reasons and
    risks.
9.  Review and copy clarification questions.
10. Receive a new client response.
11. Submit that response against the same project and latest analysis.
12. BriefReady compares the new response with the original baseline and
    latest previous project snapshot.
13. Review answered/superseded questions, new requirements, changes, and
    conflicts.
14. Review synchronised brief, priorities, completeness findings, and
    deliverables checklist.
15. Add/update custom checklist tasks.
16. Refresh or reopen the browser; current project remains available.
17. Export/import JSON to move the project to another browser.
18. Export a readable Markdown/plain-text summary.

The developer remains in control. Ambiguous AI-generated changes must be
inspectable and must not silently become confirmed.

------------------------------------------------------------------------

## 6. Production-readiness requirements

### Reliability

-   Validate API input/output.
-   Handle rate limits, timeouts, unavailable models, malformed
    responses, and provider failures.
-   Bounded retries only.
-   Distinguish provider failures from validation and internal errors.
-   Preserve last known-good project snapshot.
-   Provide clear loading, success, empty, and error states.

### Evidence integrity

-   Each evidence item references its own source.
-   Verify quotes against that exact source.
-   Preserve exact quote and reliable locator/offset.
-   Distinguish AI interpretation from deterministic verification.
-   Unsupported content must never be labelled CONFIRMED.

### Security and privacy

-   Gemini/API secrets remain backend-only.
-   Never expose secrets via `NEXT_PUBLIC_*`, frontend bundles, browser
    requests, logs, or error messages.
-   Validate and limit request/import sizes.
-   Treat client text and JSON as untrusted.
-   Avoid logging full client messages unnecessarily.
-   Use HTTPS in production.
-   Do not claim browser storage is encrypted or a cloud backup.
-   Do not add authentication/cloud storage outside the committed scope.

### Usability and accessibility

-   Clear project switching and save status.
-   Clear progress/error/recovery states.
-   Readable evidence and long content.
-   Responsive and keyboard-accessible controls.
-   Confirm destructive project deletion.
-   Avoid clutter.

### Maintainability

-   Reuse existing models/services/components when appropriate.
-   Keep business logic separate from routes/UI.
-   Avoid giant components and duplicated rules.
-   Document scoring, conflict reasoning, storage schema, and API
    changes.

------------------------------------------------------------------------

## 7. Milestones and exit gates

### M0 --- Repository audit and baseline (no application code changes)

-   Inspect repository structure while excluding `node_modules`,
    `.next`, `.venv`, `venv`, caches, and generated build output.
-   Inspect README, backend routes/schemas/services/tests, frontend
    `src`, package scripts, environment examples, deployment
    configuration, and Git state.
-   Identify actual frontend/backend production providers and URLs from
    configuration; do not assume Azure or Render.
-   Run existing backend tests, frontend lint/typecheck/build.
-   Verify health endpoint and API docs.
-   Audit all Round 2 limitations L1--L4.
-   Identify any existing partial Round 3 code.
-   Create `ROUND3_BASELINE.md` with findings, exact commands/results,
    risks, and file-by-file plan.
-   Stop and wait for approval.

Exit gate: baseline is evidence-based; tests/build outcomes are
recorded; no application code modified.

### M1 --- Evidence intelligence and Round 2 evidence reconciliation

-   Implement source-aware multi-passage evidence.
-   Implement conditional conflict analysis.
-   Fix false missing findings and unnecessary clarification questions.
-   Reconcile extraction, evidence verification, completeness, and
    question generation.
-   Add unit/integration tests.

Exit gate: L1 and L3 acceptance tests pass; no regression in Round 2
classification/brief/checklist.

### M2 --- Impact prioritisation and completeness accuracy

-   Implement transparent deterministic impact scoring.
-   Contextualise completeness findings.
-   Add priority reasons/risks and question links.
-   Add tests for L2 and Improvement 2.

Exit gate: L2 and M2 tests pass across several domains.

### M3 --- Latest-stage refinement workspace

-   Implement browser project storage, project CRUD/switching.
-   Define original request + latest response + previous/current
    snapshot model.
-   Implement clarification reconciliation against latest previous
    analysis.
-   Implement changed/answered/superseded/new requirement states.
-   Synchronise all derived outputs.
-   Add custom checklist tasks and Markdown/plain-text/JSON
    import-export.
-   Add safe import and failure recovery.
-   Do not implement full conversation archiving.

Exit gate: M3 workflow and persistence tests pass, including the COD
example above.

### M4 --- Integration and regression

-   Test complete workflows across e-commerce, booking, SaaS,
    healthcare, and other relevant domains.
-   Test long messages, conditional rules, exceptions, ambiguous
    statements, and provider failures.
-   Verify no false missing questions.
-   Verify all outputs remain synchronised.
-   Run backend tests, frontend lint/typecheck/build, and
    end-to-end/manual smoke tests.

Exit gate: critical tests pass; no known data-loss, evidence-integrity,
or cross-project contamination defect.

### M5 --- Production hardening, deployment, and submission

-   Audit secrets, CORS, environment variables, request limits, and
    production URLs.
-   Deploy backend/frontend only after developer approval.
-   Verify actual deployed end-to-end workflow.
-   Test provider quota/unavailability handling in deployed environment.
-   Update README, technical details, testing notes, limitations, and
    Round 3 PDF.
-   Use genuine screenshots and actual test outputs only.

Exit gate: live production smoke test passes; submission matches shipped
behaviour.

------------------------------------------------------------------------

## 8. Mandatory test matrix

### Evidence/reconciliation/conflict

-   One requirement supported by multiple passages.
-   Direct contradiction in adjacent sentences.
-   Contradiction in distant parts of long request.
-   Compatible conditional rules.
-   Exception/override.
-   Ambiguous interaction.
-   Quote absent from its source.
-   Same phrase in multiple sources.
-   Later clarification resolves earlier conflict.
-   Later clarification introduces conflict.
-   Client already supplied payment/budget/deadline: no duplicate
    missing question.
-   Vague detail: UNCLEAR and focused question.
-   Truly absent detail: MISSING and justified question.

### Prioritisation/completeness

-   Missing budget/payment/deadline.
-   Missing administrator permissions.
-   Visual preference.
-   Context-sensitive accessibility/compliance requirement.
-   Priority tie.
-   Confirmed item excluded from unresolved ranking.
-   Contextually irrelevant completeness category.
-   Domain-specific missing decision.
-   Explanation and risk present.

### M3 workspace

-   Create two projects and switch.
-   Refresh/restart browser.
-   Preserve original request.
-   Add latest clarification response.
-   Answer one question and leave another unanswered.
-   One response answers multiple questions.
-   New requirement in response.
-   Contradiction with latest previous analysis.
-   Conditional update (COD below ₹2,000 example).
-   No unlimited conversation archive.
-   Failed AI call preserves current snapshot.
-   Custom checklist item persists.
-   JSON round-trip into clean browser.
-   Reject malformed, oversized, unsupported-version JSON.
-   Duplicate project IDs handled safely.
-   Markdown/plain-text export correct.

### Operations/regression

-   Existing Round 2 sample requests still work.
-   Invalid/empty/too-long input.
-   Gemini quota/rate limit, fallback, timeout, malformed output,
    unavailable provider.
-   Health endpoint.
-   Local and production frontend/backend communication.
-   No API key in browser bundle or client-side requests.

------------------------------------------------------------------------

## 9. Antigravity working protocol

For every milestone: 1. Inspect relevant files and explain current
implementation. 2. List files planned for modification and why. 3.
Explain schema/API implications. 4. Implement one coherent vertical
slice. 5. Add tests with the feature. 6. Run tests and report exact
commands/results. 7. Review diff for unintended changes. 8. Update
documentation. 9. Stop and report blockers rather than guessing. 10. Do
not proceed if exit gate fails.

For each milestone report: - Implemented behaviour. - Files
created/modified. - API/schema changes. - Tests added. - Exact
commands/results. - Known limitations. - Manual verification steps.

Git safety: - Never reset, force-push, or rewrite history. - Never
commit `.env`, secrets, virtual environments, caches, or local client
data. - Use a separate Round 3 development branch and review changes
before merging to `main`. - Ask before committing/pushing unless
explicitly instructed.

------------------------------------------------------------------------

## 10. Deployment strategy --- preserve the Round 2 live version

The current Vercel and backend deployments are the stable Round 2
demonstration. Keep them available as a fallback throughout development.

-   Do not delete Vercel project, Azure App Service, Render service,
    domains, environment settings, or deployment resources.
-   Determine which backend provider is actually in use by inspecting
    repository and deployment configuration.
-   Develop on a separate branch such as `round3-development`.
-   Use preview deployments/staging where available.
-   Do not merge to production `main` or trigger a production deployment
    without explicit developer approval.
-   Before final release, verify environment variables, API base URL,
    CORS, health endpoint, and full user workflow.
-   Only replace the live version after Round 3 passes the production
    smoke-test gate.

------------------------------------------------------------------------

## 11. Antigravity tools described in the supplied setup guide

These are third-party tools/extensions, not automatically official
Antigravity features. Check current compatibility and publisher
documentation before installation.

Recommended controlled workflow:

### Roo Code --- planning, implementation, debugging

Use modes separately: - Architect mode: analyse requirements and propose
design; no code edits during M0. - Code mode: implement only the
approved milestone/task. - Debug mode: investigate a reproducible
failure and propose minimal fix. Do not let multiple agents edit the
same files concurrently.

### GSD --- phase/task organisation

The supplied guide describes GSD as Plan → Break Down → Execute → Verify
and gives these install commands: - Global:
`npx get-shit-done-cc --antigravity --global` - Local:
`npx get-shit-done-cc --antigravity --local` Then restart Antigravity
and inspect `/gsd-help`. Prefer local installation if you want the
workflow scoped to BriefReady. Review generated project files before
accepting changes. Use it to track M0--M5 as small verifiable tasks.

### Ralph Loop --- bounded iteration only

Use only for a small, deterministic task with: - a precise task file, -
explicit acceptance criteria, - a maximum iteration/time limit, - tests
that determine success, - a clear stop condition. Do not run an
autonomous loop over the entire Round 3 project or allow it to
deploy/commit/push. Use the documented emergency stop if needed.

### CodeRabbit --- independent code review

Use after a milestone or focused pull request: - Review changed files
and diff. - Ask it to identify correctness, security, regression, and
maintainability issues. - Treat findings as review suggestions; verify
them against code/tests. - Fix critical/high-confidence issues before
proceeding. Do not accept automated suggestions blindly.

Recommended sequence: Roo Architect → GSD task breakdown → Roo Code
implementation → tests → CodeRabbit review → Roo Debug if needed → human
approval.

------------------------------------------------------------------------

## 12. Final definition of done

Round 3 is ready only when: - All three committed improvements work
end-to-end. - Round 2 limitations L1--L4 are addressed and tested. -
Existing Round 2 workflow remains functional. - Evidence is
source-traceable and unsupported claims are never CONFIRMED. -
Compatible conditional rules are distinguished from contradictions. -
Unresolved decisions have transparent context-aware priorities. -
Developers can maintain multiple browser-persisted projects. - New
clarification responses are reconciled against the latest previous
analysis. - The original request is preserved, but the product does NOT
archive every client conversation. - Current project outputs synchronise
after successful refinement. - JSON import/export and
Markdown/plain-text export work safely. - Failed operations preserve the
last known-good snapshot. - Automated tests, lint/typecheck/build, and
manual smoke tests pass. - Production deployment is verified with the
live URLs. - README and submission PDF accurately describe shipped
functionality.

A button or UI card is not a completed feature. Completion requires
working domain logic, data integrity, persistence/API behaviour, error
handling, tests, and a verified user workflow.
