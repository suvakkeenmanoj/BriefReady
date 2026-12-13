# Plan 03-02 Summary — M3 Deterministic Clarification Reconciliation & `/api/clarify` + `/api/reclassify`

**Executed:** 2026-12-12
**Plan:** `.planning/phases/03-latest-stage-refinement-workspace/03-02-PLAN.md` (Wave 2 only)
**Requirements Covered:** `R2-01`, `R2-02`, `R2-03`, `L4`, `I3-03`, `I3-04`, `I3-06`
**Commits/Pushes/Deploys:** None (per developer instructions)

---

## Implemented Behaviour

1. **Order-Threshold Budget Isolation & Clarification Context Awareness (`backend/app/services/completeness.py`)**
   - Added `_ORDER_THRESHOLD_BUDGET_EXCLUDE_RE` and `_has_concrete_project_budget(text)` stripping order/COD/shipping currency thresholds (e.g., `"orders below ₹2,000"`, `"shipping costs ₹50 for orders below ₹2,000"`) before matching `_CONCRETE_BUDGET_RE`, while preserving real project budgets (`"Project budget up to ₹50,000"`, `"Total budget is $15,000..."`).
   - Reused `_has_concrete_project_budget()` uniformly across `_budget_covered()`, `infer_requirement_subfacet()`, `resolved_confirmed_subfacets()`, and `_confirmed_evidence_answers_missing_decision()`.
   - Extended `evaluate_completeness()` with optional `additional_source_text: str | None = None` (`latest_clarification_response`) and enabled `_hosting_covered()` to recognize verified clarification-stage hosting decisions (`LATEST_CLARIFICATION_RESPONSE`, `PREVIOUS_ACCEPTED_STAGE`).

2. **Superseded Scope Protection (`backend/app/services/brief_builder.py`)**
   - Updated `is_deliverable_eligible()` to exclude `RequirementChangeStatus.SUPERSEDED` requirements so removed capabilities (such as superseded COD) never enter active deliverables.
   - Updated `build_project_brief()` and `_render_brief_markdown()` so `SUPERSEDED` items are excluded from active positive `confirmed_scope` and deliverables, and surfaced under `## Superseded / Removed from Scope` only when present (keeping Round 2/M1/M2 markdown unchanged).

3. **Dual-Source Conflict Intelligence, Pre-Resolved Overrides & Stage-2 Provenance (`backend/app/services/conflict_analyzer.py`)**
   - Added `pre_resolved_conflicts: Sequence[ConflictItem] = ()` to `analyze_conflicts()`, suppressing duplicate deterministic `UNRESOLVED CONTRADICTION` or candidate re-emissions over spans already settled by an explicit `RESOLVED` override without downgrading surviving `CONFIRMED` scope.
   - Updated `_is_conditional_exception_guardrail_hit()` to recognize single-threshold conditional COD refinements (`"Cash on delivery"` vs `"only for orders below ₹2,000"`) as `CONDITIONAL_OVERLAP` (`NEEDS_REVIEW`) instead of a universal contradiction.
   - Extended `_COD_EXCL_RE` with `"not to offer"` / `"decided against offering"` phrasing and allowed verified `PREVIOUS_ACCEPTED_STAGE` evidence spans carried from prior clarification cycles to participate in cross-stage `_detect_deterministic_conflicts()` and `_verify_selected_spans()`.

4. **Clarification Reconciler & API Endpoints (`backend/app/services/clarification_reconciler.py`, `backend/app/api/clarify.py`, `backend/app/api/__init__.py`, `backend/app/services/__init__.py`)**
   - Created `clarification_reconciler.py` implementing `_build_previous_summary()`, `clarify_project_state()`, and `reclassify_project_requirement()`:
     - Validates baseline request bounds (`settings.min_request_chars..max_request_chars`) and concise clarification bounds (`>= 2` printable chars..`max_request_chars`).
     - Rolls prior-turn `LATEST_CLARIFICATION_RESPONSE` evidence forward into `EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE` across sequential turns without storing a chat-history archive.
     - Executes a single Gemini `extract_clarification()` call (`call_count == 1`), verifies quotes strictly per declared active source, downgrades unverified `CONFIRMED` claims to `UNCLEAR`, enforces deterministic COD superseding override (`online only` -> `RESOLVED` cross-stage conflict, `SUPERSEDED` COD exclusion, active `Online Payments` kept) and conditional COD (`< ₹2,000` -> `CONDITIONAL_OVERLAP`, `CHANGED` conditional COD deliverable, missing budget preserved), tracks `ANSWERED` / `PARTIALLY_ANSWERED` / `UNANSWERED` / `SUPERSEDED` question states and `UNCHANGED` / `NEW` / `CHANGED` / `SUPERSEDED` / `CONFLICTED` requirements, and synchronizes conflicts, completeness, questions, `prioritize_decisions()`, and `build_project_brief()`.
     - Reclassifies items deterministically via `verify_reclassification()`, returning HTTP `404` on unknown requirement IDs, HTTP `422` on unsupported promotions to `CONFIRMED`, and synchronizing `conflicts[*].involved_requirement_ids`, `linked_question_id`, `clarification_questions`, `prioritized_decisions`, and `project_brief`.
   - Exposed `POST /api/clarify` and `POST /api/reclassify` in `app/api/clarify.py` reusing `get_gemini_extractor`, mounted in `app/api/__init__.py`, and exported reconciler services in `app/services/__init__.py`.

5. **Wave 2 Regression Tests Added**
   - [test_completeness.py](file:///c:/BriefReady/backend/tests/test_completeness.py): `test_cod_order_threshold_below_2000_does_not_satisfy_project_budget`.
   - [test_conflict_analyzer.py](file:///c:/BriefReady/backend/tests/test_conflict_analyzer.py): `test_conditional_cod_threshold_and_pre_resolved_supersession_and_previous_stage`.
   - Created [test_clarification_reconciler.py](file:///c:/BriefReady/backend/tests/test_clarification_reconciler.py) (5 unit tests covering COD override to online-only, conditional COD `< ₹2,000`, sequential `S1 -> C1 -> S2 -> C2 -> S3` `PREVIOUS_ACCEPTED_STAGE` provenance, all 4 question resolution states + hallucination downgrade, and cross-stage contradiction downgrades).
   - Created [test_clarify_api.py](file:///c:/BriefReady/backend/tests/test_clarify_api.py) (5 FastAPI integration tests covering `/api/clarify` `200` + `call_count == 1` + concise `"No COD"`, route-scoped `413` `max_clarify_body_bytes` & `422` validations, `429`/`502`/`503`/`504` error mapping without credential leakage, and `/api/reclassify` `404`/`422`/`200` cross-reference synchronization).

---

## Verification Results

- `cd backend; .\.venv\Scripts\python.exe -m compileall -q app tests` (Standard Sandbox): exited `0`.
- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_clarification_reconciler.py tests/test_clarify_api.py -v --tb=short -ra` (`BypassSandbox: true`): **10 passed in 0.37s** (`0` failed, `0` skipped).
- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_completeness.py tests/test_conflict_analyzer.py tests/test_brief_builder.py -v --tb=short -ra` (`BypassSandbox: true`): **132 passed in 0.68s** (`0` failed, `0` skipped).
- `cd backend; .\.venv\Scripts\python.exe -m pytest -v --tb=short -ra` (`BypassSandbox: true`, complete backend regression suite): **276 passed in 3.89s** (`0` failed, `0` skipped).
- `git diff --check`: exited `0`.

---

## Known Limitations & Sequencing Note

- Only Waves 1 and 2 (`03-01-PLAN.md`, `03-02-PLAN.md`) are implemented. Waves 3 and 4 (`03-03-PLAN.md` frontend IndexedDB repository, untrusted JSON import/export, TypeScript contracts/guards, synchronized exporters; `03-04-PLAN.md` workspace UI components & M3 complete exit gate) have not been executed yet.
