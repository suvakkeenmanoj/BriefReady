# BriefReady — Round 3 Requirements

All requirements below trace directly to `ANTIGRAVITY.md` (Sections 2–8) and `ROUND3_BASELINE.md`.

---

## Baseline Preservation (Round 2 Regression)
- **R2-01**: Preserve `GET /health`, `GET /docs`, `GET /openapi.json`, and `POST /api/analyze` compatibility.
- **R2-02**: Preserve verbatim `original_request`, 3-state classification (`CONFIRMED`, `UNCLEAR`, `MISSING`), deterministic quote normalization/word-boundary checks, compound clause splitting, 12-dimension completeness + exclusion pruning, confirmed-only `ProjectBrief` & `DeliverableItem` generation, and Copy/Download exports.
- **R2-03**: Preserve and verify Gemini multi-model fallback (`GEMINI_MODELS` > `GEMINI_MODEL`), thread-safe `429` cooldowns, bounded retries, and sanitized `ErrorResponse` handling (`413`, `422`, `429`, `502`, `503`, `504`).

---

## Round 2 Limitations Fixes (Mandatory)
- **L1 — Evidence-to-Question Reconciliation**:
  - Establish one canonical reconciled representation of extracted requirements and verified multi-source evidence.
  - Check `original_request` and `latest_clarification_response` semantically before emitting `MISSING` gaps or clarification questions.
  - Suppress duplicate questions and questions already answered by current project state; distinguish absent vs. vague/conditional/partial decisions; link every question to its justifying requirement/finding/conflict.
- **L2 — Context-Aware Completeness Accuracy**:
  - Make applicability and coverage checks domain- and evidence-aware across e-commerce, booking/healthcare, SaaS, personal portfolio, internal tools, and API/CLI systems.
  - Track `NOT_APPLICABLE` internally while preserving the public 3-state contract unless explicitly evolved.
  - Attach context-grounded explanations of why each completeness finding matters.
- **L3 — Complex Conflict Understanding**:
  - Address direct, distant, conditional, and exception-based conflicts via Improvement 1.
- **L4 — External AI Dependency & Reliability**:
  - Bounded retries and configured fallback models only; distinguish quota/rate-limit, timeout, unavailable provider, malformed output, invalid input, and internal errors.
  - Keep deterministic evidence verification and impact scoring independent of model claims.
  - Ensure failed AI calls never corrupt or overwrite the last known-good saved project snapshot or present stale analysis as new.

---

## Round 3 Committed Improvements

### Improvement 1 — Advanced Evidence Intelligence & Conditional Conflict Analysis (`M1`)
- **I1-01**: Support multiple verified evidence passages per requirement (`source_id`, exact `quote`, reliable `start_offset`/`end_offset`, `verification_status`).
- **I1-02**: Deterministically verify every quoted passage against its own named source (`original_request` or `latest_clarification_response`).
- **I1-03**: Detect contradictions across distant passages and across original request vs. latest clarification stage.
- **I1-04**: Classify relationships into `CONTRADICTION`, `CONDITIONAL_OVERLAP`, `POSSIBLE_CONFLICT`, and compatible conditional/exception rules (do not misclassify compatible conditions as contradictions; do not invent resolution rules).
- **I1-05**: Provide conflict ID, involved requirement IDs, structured explanation, verified evidence items, `resolution_status` (`UNRESOLVED`, `RESOLVED`, `NEEDS_REVIEW`), and linked clarification questions.

### Improvement 2 — Impact-Based Decision Prioritisation (`M2`)
- **I2-01**: Score eligible unresolved decisions (`UNCLEAR`, `MISSING`, unresolved conflicts) transparently across scope, budget/cost, timeline/deadline, technical architecture, and operational/delivery risk.
- **I2-02**: Output deterministic `HIGH`, `MEDIUM`, `LOW` priority levels, context-grounded `reason`, `risk_if_unresolved`, deterministic ordering/tie-breaking, and links to requirement/finding/conflict and clarification question.
- **I2-03**: Strictly exclude `CONFIRMED` requirements from unresolved ranking; reflect contextual exceptions (e.g., compliance/accessibility elevated to `HIGH`); do not mark every item `HIGH`.

### Improvement 3 — Interactive Client Clarification & Persistent Project Refinement Workspace (`M3`)
- **I3-01**: Browser-based multi-project workspace (IndexedDB) supporting create, rename, switch, and delete (with confirmation) without login or database.
- **I3-02**: Minimal snapshot model (NO full chat-history archive): `project_id`, `name`, `schema_version`, `updated_at`, immutable `original_request`, `latest_clarification_response`, `previous_project_snapshot`, `current_project_snapshot`, and concise `change_summary`.
- **I3-03**: Submit `latest_clarification_response` against the latest snapshot; reconcile against `original_request` + `previous_project_snapshot` to track `answered`, `partially_answered`, `unanswered`, `superseded`, `changed`, and `new` requirements/questions, including conditional overrides (e.g., COD `< ₹2,000` rule).
- **I3-04**: Synchronise requirement states, evidence, conflicts, priorities, completeness findings, clarification questions, `ProjectBrief`, and `DeliverableItem` checklist together.
- **I3-05**: Support custom checklist tasks, Markdown/plain-text export, and untrusted JSON export/import (validating schema, size, version, and duplicate project IDs without silent overwrite).
- **I3-06**: Expose human review/reclassification cleanly (`verify_reclassification`) while preventing unsupported claims from becoming `CONFIRMED`.

---

## Explicit Scope Boundaries (Out of Scope)
- No user authentication or multi-tenant cloud accounts.
- No PostgreSQL / server-side database.
- No full chronological chat-history archive.
- No WhatsApp/Gmail/Slack integrations or autonomous client messaging.
- No automated financial quotations, legal contracts, or Gantt charts.
