# Phase 3 (Milestone 3): Latest-Stage Refinement & Persistent Workspace — Research

**Researched:** 2026-12-12
**Domain:** Minimal-state latest-stage clarification reconciliation (`Improvement 3`, `L4`), cross-stage evidence & conditional conflict handling, human reclassification, browser IndexedDB persistence, and untrusted JSON/Markdown/plain-text portability across FastAPI/Pydantic v2 + Next.js/TypeScript
**Confidence:** HIGH

---

## Project Constraints (from `AGENTS.md`, `ANTIGRAVITY.md`, `.planning/config.json`)

- **Strict Anti-Chat-History Boundary (`ANTIGRAVITY.md:245-280`, `.planning/config.json:11`):** BriefReady MUST NOT become a chronological message archive or chat transcript store. Persist ONLY:
  - immutable `original_request`
  - `latest_clarification_response` (most recent clarification text)
  - `previous_project_snapshot` (immediately previous accepted analysis retained solely for conflict/change comparison & failure recovery)
  - `current_project_snapshot` (latest reconciled state + brief draft + custom checklist tasks)
  - concise `change_summary` + metadata (`project_id`, `name`, `schema_version`, `updated_at`).
- **No Auth or Server DB (`AGENTS.md` §10, `.planning/config.json:12`):** Multi-project persistence lives locally in the browser (`IndexedDB`) with explicit disclosure that browser storage is device-local, unencrypted, not a cloud backup, and not a security boundary.
- **Preserve Round 2, M1 & M2 Contracts (`ANTIGRAVITY.md` §2–4):** `POST /api/analyze`, `GET /health`, `CONFIRMED`-only deliverables/brief rules, `CONFIRMED` priority exclusion (`M2`), deterministic multi-source verification (`M1`), conditional conflict rules, and single-call Gemini discipline per request (`call_count == 1` on both `/api/analyze` and `/api/clarify`) must remain intact.
- **Atomic Failure Safety (`ANTIGRAVITY.md:336, 397`, `L4`):** Any failed `/api/clarify`, `/api/reclassify`, or malformed/oversized JSON import must NEVER mutate or overwrite `current_project_snapshot` or IndexedDB.

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
| :--- | :--- | :--- |
| **R2-01..R2-03** | Preserve `GET /health`, `GET /docs`, `POST /api/analyze`, verbatim `original_request`, 3-state contract, confirmed-only deliverables, and Gemini fallback | Keep `/api/analyze` contract defaults unchanged (`clarification_summary=None`, `latest_clarification_response=None`, `change_status=None`); reuse `GeminiRequirementExtractor`'s cooldown/retry/timeout/error mapping for `extract_clarification()`. |
| **L4** | Reliable failure isolation & snapshot preservation across provider failures, timeouts, malformed responses, and invalid inputs | Reuse `ModelCooldownRegistry` + bounded retries on `/api/clarify`; enforce atomic IndexedDB updates only *after* strict response validation passes. |
| **I3-01** | Browser-based multi-project workspace (`IndexedDB`) supporting create, rename, switch, and delete (with confirmation) without login or DB | Build native Web IndexedDB repository (`storage.ts`) with separate `"projects"` & `"meta"` stores, atomic multi-store transactions, and clean per-project React state hydration. |
| **I3-02** | Minimal snapshot model (NO full conversation archive): `project_id`, `name`, `schema_version`, `updated_at`, immutable `original_request`, `latest_clarification_response`, `previous_project_snapshot`, `current_project_snapshot`, concise `change_summary` | Encode strict `StoredProjectRecord` & `ClarificationSummary` contracts in `types/brief.ts` and `brief.py`, preventing unbounded turn history growth. |
| **I3-03** | Submit `latest_clarification_response`; reconcile against `original_request` + `previous_analysis`; track `answered`, `partially_answered`, `unanswered`, `superseded`, `changed`, `new` states; handle COD removal & conditional COD `< ₹2,000` updates | Create `POST /api/clarify` + `clarification_reconciler.py` + `GeminiRequirementExtractor.extract_clarification()` verifying quotes strictly per named source (`original_request` vs `latest_clarification_response`) and deterministically reconciling explicit overrides and conditional rules. |
| **I3-04** | Synchronise requirements, evidence, conflicts, priorities, completeness findings, clarification questions, `ProjectBrief`, and deliverables checklist | Pass reconciled items through `analyze_conflicts()` -> `evaluate_completeness()` -> `build_clarification_questions()` -> `reconcile_conflict_questions()` -> `prioritize_decisions()` -> `build_project_brief()`, preserving manual checklist completion & custom tasks safely across refinements. |
| **I3-05** | Support custom checklist tasks, Markdown/plain-text export reflecting current state, and untrusted JSON export/import (validating schema, size, version, duplicate IDs) | Store `customTasks` cleanly inside `StoredProjectRecord` (`storage.ts`); implement `project_io.ts` enforcing 1 MB size cap, `schema_version: 1`, `isAnalysisResponse()` validation, prototype-pollution checks, and explicit duplicate-ID resolution (`import as copy` / `replace after confirm` / `cancel`). |
| **I3-06** | Expose human reclassification (`verify_reclassification`) in API & UI while blocking unsupported claims from becoming `CONFIRMED` | Add `POST /api/reclassify` reusing existing `verify_reclassification()` + resynchronizing brief/deliverables/priorities, plus accessible buttons & unsupported-evidence error feedback on `RequirementCard.tsx`. |
</phase_requirements>

---

## Existing Architecture Reuse & Extension Points

### 1. Already Built M1/M2 Foundations Ready for M3
- `EvidenceSourceId.LATEST_CLARIFICATION_RESPONSE` (`backend/app/schemas/brief.py:32` and `frontend/src/types/brief.ts:5`) ALREADY exists across schemas, `api.ts`, and `OriginalRequestPanel.tsx`!
- `verify_quote_in_sources(sources, quote, source_id=..., excluded_spans=...)` (`evidence_verifier.py:715`) and `analyze_conflicts(sources, ...)` (`conflict_analyzer.py`) ALREADY accept multi-source dictionaries `{ "original_request": ..., "latest_clarification_response": ... }` with source-isolated offset verification!
- `verify_reclassification(original_request, item, target_status, sources=...)` (`evidence_verifier.py:1481`) ALREADY validates existing/multi-source spans and raises `ValueError` on unsupported promotion to `CONFIRMED`!
- `OriginalRequestPanel.tsx:84-90` already detects `source_id !== "original_request"` notices cleanly. M3 elevates `ClarificationResponsePanel.tsx` to display `latest_clarification_response` and highlight `source_id === "latest_clarification_response"` quotes with the exact same `extractHighlightSegments()` helper!

### 2. Critical Design Decisions Identified in Audit

#### A. Body Size Limit for `/api/clarify` & Clarification Bounds (`backend/app/core/config.py`, `backend/app/main.py`, `backend/app/schemas/brief.py`)
- `Settings.max_body_bytes` defaults to `65536` (`64 KB`) and `test_analyze_api.py:276` tests overriding `max_body_bytes=1024` against `POST /api/analyze` (`> 1024` -> HTTP `413 payload_too_large`).
- A `POST /api/clarify` payload carries `original_request` (up to `15k` chars) + `latest_clarification_response` (`15k` chars) + `previous_analysis` (`AnalysisResponse` JSON with requirements, evidence items, conflicts, prioritized decisions, questions, brief, deliverables — easily `25–120+ KB`).
- **Decision:** Add `max_clarify_body_bytes: int = Field(default=524288, ge=1024, le=2097152)` (`512 KB` default) to `Settings` and check path in `main.py:enforce_max_body_size` (`/api/clarify` and `/api/reclassify` use `max_clarify_body_bytes`; `/api/analyze` continues using `max_body_bytes`). Existing `/api/analyze` tests keep identical behavior!
- **Clarification Input Bounds:** `ClarifyRequest.latest_clarification_response` permits concise client answers (`>= 2` printable chars, `<= max_request_chars`, e.g., `"Yes"`, `"No COD"`, `"AWS"`), while rejecting empty/whitespace-only (`< 2` chars) or over-limit inputs; `ReclassifyApiRequest.original_request` is verified against `current_analysis.original_request` (`422` on mismatch, `404` when `requirement_id` is absent) before applying transitions.

#### A2. Multi-Stage Sequential Evidence Provenance (`backend/app/schemas/brief.py`, `backend/app/services/evidence_verifier.py`)
- During sequential clarifications (`Stage 1 -> Clarify 1 -> Stage 2 -> Clarify 2`), `latest_clarification_response` only holds the current turn's clarification text, while accepted requirements carried over from earlier clarification turns no longer appear verbatim in the latest turn's response string.
- **Decision:** Introduce `EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE = "previous_accepted_stage"` alongside `ORIGINAL_REQUEST` and `LATEST_CLARIFICATION_RESPONSE`. Carried-forward Stage `N-1` clarification evidence is preserved and validated under `previous_accepted_stage` provenance (subject to strict stored-span/combining-character validation), while new quotes from the active clarification turn verify strictly against `latest_clarification_response`.

#### B. Handling Explicit Superseding Clarification (`Online Only` overriding `COD`) Without Violating Round 2 Scope Rules
- Per `ANTIGRAVITY.md:283-315`: initial request states *"support online payments and cash on delivery"* (both `CONFIRMED`); later clarification states *"We have decided not to offer cash on delivery. Customers must pay online only."*
- Keeping old `"Cash on delivery"` `CONFIRMED` in `requirements` would wrongly generate a COD deliverable and claim COD is still in scope (`Rule 4: Do not mark both payment methods as currently confirmed`).
- **Decision:** In `clarification_reconciler.py`:
  1. Detect explicit exclusion/superseding update (`not to offer COD`, `drop cash on delivery`, `online payments only`, etc.).
  2. Emit an explicit `ConflictItem` linking `EvidenceItem(source_id="original_request", quote="cash on delivery")` + `EvidenceItem(source_id="latest_clarification_response", quote="not to offer cash on delivery. Customers must pay online only.")` with `resolution_status=ConflictResolutionStatus.RESOLVED` (because the client explicitly chose the superseding rule!), showing the baseline contradiction AND explicit resolution cleanly without leaving false ambiguity.
  3. Update the superseded item into an explicit confirmed scope-exclusion record (e.g., `"Cash on Delivery Removed (Online Payments Only)"`, `status=CONFIRMED`, `change_status=RequirementChangeStatus.SUPERSEDED`, verified against `latest_clarification_response`, rejected cleanly by `is_deliverable_eligible()` due to negation/exclusion patterns) while keeping `"Online Payments"` `CONFIRMED` with multi-source evidence (`original_request` + `latest_clarification_response`) -> **remaining in `deliverables`**.
  4. Mark previous payment/COD clarification questions as `ClarificationResolutionStatus.ANSWERED` or `SUPERSEDED` inside `clarification_summary.question_resolutions`, and avoid re-asking them unless genuinely ambiguous!
  5. Note: in `prioritizer.py`, ignore `CONFIRMED` items as always (`SUPERSEDED` negative exclusion stays `CONFIRMED` for scope documentation, excluded from deliverables, excluded from unresolved rankings!). In `is_deliverable_eligible()` (`brief_builder.py:986`), `_PAYMENT_EXCLUSION_IN_ITEM_RE` + `_PAYMENT_TITLE_RE` already return `False` for excluded payment items, and adding an explicit guard for `item.change_status == RequirementChangeStatus.SUPERSEDED` guarantees superseded items NEVER leak into deliverables! In `ProjectBrief.confirmed_scope`, exclude `SUPERSEDED` items from active positive scope bullets while surfacing them via `clarification_summary.superseded_requirements` and an explicit exclusions note in UI & Markdown export.

#### C. Handling Conditional Clarification (`COD only below ₹2,000`)
- Per `ANTIGRAVITY.md:316-322`: latest clarification `"Cash on delivery should remain available only for orders below ₹2,000."`
- **Decision:** Recognise conditional exception refinement (`changed`, `status=CONFIRMED`) updating the COD requirement to `"Cash on delivery for orders below ₹2,000"` with **multi-source verified `evidence_items`** (`original_request` + `latest_clarification_response`), pass `pre_resolved_conflicts` through `analyze_conflicts()` + apply single-threshold conditional COD exemption in `conflict_analyzer._is_conditional_exception_guardrail_hit()` so `"below ₹2,000"` stays `CONDITIONAL_OVERLAP` instead of false `CONTRADICTION`, keep `Online Payments` + `Conditional Cash on Delivery` in deliverables, and extract shared `_has_concrete_project_budget(text)` in `completeness.py` so order/COD thresholds (`for orders below/above ₹X`) never mark total project budget as covered.

#### D. Storage Architecture Decision: Native IndexedDB & TypeScript Strip-Types Compatibility (`frontend/src/lib/storage.ts`, `frontend/tsconfig.json`)
- No third-party IndexedDB wrapper (`idb` / `dexie`) is installed in `frontend/package.json` (`package.json` keeps deps minimal: `next`, `react`, `react-dom`).
- A clean, small (`~200-line`) native `window.indexedDB` repository using object stores `"projects"` (`keyPath: "project_id"`) and `"meta"` (`active_project_id`) with multi-store `db.transaction(["projects", "meta"], "readwrite")` atomic commits:
  - Avoids adding dependencies during tight delivery window;
  - Enables pure dependency-injected unit tests (`MemoryStorageDriver` + mock `IDBFactory` driver exercises) runnable directly in Node `node:test`;
  - Guards SSR (`typeof indexedDB === "undefined"`) and throws typed `ProjectStorageError` if quota/private-browsing write fails — so UI shows an explicit error banner and NEVER corrupts saved state.
- **TypeScript / Node Runtime Compatibility:** Because Node `v24.16.0` runs `.mjs` tests importing `.ts` modules directly with `--experimental-strip-types`, relative imports between TypeScript modules under `frontend/src/lib/` use explicit `.ts` extensions (`./api.ts`, `./storage.ts`), paired with enabling `"allowImportingTsExtensions": true` (already alongside `"noEmit": true`) in `frontend/tsconfig.json` so both `npx tsc --noEmit` and `node --test` succeed cleanly.

#### E. Checklist Continuity (`customTasks` + Deliverable Match Preservation)
- Re-running `/api/analyze` or `/api/clarify` assigns sequential `del-1`, `del-2`, ... IDs on `AnalysisResponse.project_brief.deliverables`.
- Simply tracking completion by `del-N` array index would flip checkmarks when an item (`COD`) is removed!
- **Decision:** Persist completed deliverable tracking in workspace state keyed by `source_requirement_id` (falling back cleanly by normalized title match) AND preserve `customTasks: CustomChecklistItem[]` independently across `POST /api/clarify`, page refreshes, and JSON import/export!

---

## Potential Regression Risks & Mitigations

| Risk | Mitigation |
| :--- | :--- |
| Raising `max_body_bytes` globally breaks `test_analyze_api.py:276` (`1024` limit on `/api/analyze`) | Keep `max_body_bytes` unchanged for `/api/analyze`; introduce `max_clarify_body_bytes` (`524288`) scoped to `/api/clarify` and `/api/reclassify`. |
| M3 optional fields (`change_status`, `clarification_summary`, `latest_clarification_response`) break existing `test_brief_builder.py` / `api.test.mjs` fixtures | Default all new fields to `None`/`undefined`; preserve `assert "change_history" not in dumped` (we intentionally NEVER add `change_history` — our concise snapshot diff lives in `clarification_summary` on `/api/clarify`!). |
| `"below ₹2,000"` COD clarification accidentally triggers `_CONCRETE_BUDGET_RE` and suppresses `req-gap-budget` | In Wave 2 (`completeness.py` / `clarification_reconciler.py`), ensure order/shipping/COD currency thresholds (`for orders below/above ₹X`) do NOT mark total project budget as covered. |
| Failed `/api/clarify` overwrites React state or IndexedDB snapshot | Keep `clarifyClientProject()` atomic: update `previous_project_snapshot`, `current_project_snapshot`, `latest_clarification_response`, and `change_summary` ONLY after HTTP 200 + `isAnalysisResponse()` validation succeed. |
| Malicious/malformed/duplicate-ID JSON import corrupts existing IndexedDB projects | Validate byte size (`<= 1 MB`) BEFORE parse, strip dangerous keys, strictly validate `schema_version === 1` + fields via `api.ts` guards, and NEVER silently overwrite matching `project_id` (require explicit `Import as Copy`, `Replace after Confirmation`, or `Cancel`). |
| Giant `BriefReadyWorkspace.tsx` component bloat (`ANTIGRAVITY.md:433`) | Delegate state orchestration cleanly into `storage.ts`, `project_io.ts`, `ProjectSwitcherBar.tsx`, and `ClarificationResponsePanel.tsx`. |

---

## Validation Architecture

- **Backend Unit Suites (`test_schemas.py`, `test_evidence_verifier.py`, `test_gemini_client.py`, `test_clarification_reconciler.py`):** Test M3 models, dual-source quote isolation (`original_request` vs `latest_clarification_response`), single-call `extract_clarification()`, COD override -> online-only, conditional COD `< ₹2,000`, `ANSWERED` / `PARTIALLY_ANSWERED` / `UNANSWERED` / `SUPERSEDED` transitions, new requirement extraction, and cross-stage conflict detection.
- **Backend API Suite (`test_clarify_api.py`):** Test `POST /api/clarify` and `POST /api/reclassify` end-to-end (`call_count == 1`, `413` body limits, `422` invalid inputs, `429`/`502`/`503`/`504` Gemini error preservation, and `422` rejection when reclassifying unsupported item to `CONFIRMED`).
- **Frontend Node Suites (`storage.test.mjs`, `project_io.test.mjs`, `api.test.mjs`, `export.test.mjs`):** Test multi-project CRUD/isolation, refresh/reload persistence, atomic failure preservation, custom checklist persistence, minimal snapshot check (no unbounded chat log), JSON export/import round-trip, oversized/malformed/unsupported-version JSON rejection, duplicate-ID collision safety, and synchronized Markdown/plain-text exports.
- **Static & Build Gates:** `compileall`, full backend `pytest` (`BypassSandbox: true`), `npm run lint`, `npx tsc --noEmit`, `npm run build`, and `git diff --check`.
