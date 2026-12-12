# Phase 2 (Milestone 2): Impact Prioritisation & Completeness Accuracy — Research

**Researched:** 2026-12-12
**Domain:** Context-aware software project completeness (`L2`) and deterministic multi-factor impact prioritisation (`Improvement 2`) across FastAPI/Pydantic v2 + Next.js/TypeScript
**Confidence:** HIGH

---

## Project Constraints (from `AGENTS.md`, `ANTIGRAVITY.md`, `.planning/config.json`)

- **Preserve Round 2 & M1 API Contracts (`ANTIGRAVITY.md:20-21`, `.planning/config.json:8`):** Keep `GET /health`, `GET /docs`, `GET /openapi.json`, and `POST /api/analyze` backward-compatible. Preserve the public three-state requirement classification (`CONFIRMED`, `UNCLEAR`, `MISSING`), deterministic quote/offset verification, M1 multi-passage `evidence_items`, `ConflictItem` detection/classification, confirmed-only `ProjectBrief` & `DeliverableItem` generation, and M1 cross-references.
- **Zero Extra LLM Calls (`AGENTS.md` §5, `ANTIGRAVITY.md:214-216`):** Keep single-call Gemini extraction (`call_count == 1`). AI may supply requirement categories and evidence candidates, but **must never be the opaque authority** for priority scoring or completeness gaps.
- **Confirmed Items Never Ranked (`ANTIGRAVITY.md:221-222`):** `CONFIRMED` requirements must be strictly excluded from unresolved prioritisation rankings and carry no unresolved impact classification or risk metadata.
- **Scope Boundaries (`AGENTS.md` §12.3, `.planning/config.json:10-13`):** Do NOT introduce M3 persistence/clarification endpoints (`POST /api/clarify`, IndexedDB workspace, `change_history`), authentication, or server databases in Phase 2.
- **Milestone-Transition Tests Identified in Codebase:** Three existing tests explicitly gated M2 priority fields until M2:
  - `backend/tests/test_schemas.py:205` (`assert "impact_level" not in ClarificationQuestion.model_fields`)
  - `backend/tests/test_brief_builder.py:223-224` (`assert "impact_level" not in ClarificationQuestion.model_fields` / `"priority" not in ClarificationQuestion.model_fields`)
  - `backend/tests/test_analyze_api.py:423` (`assert all("priority" not in q and "impact" not in q for q in body["clarification_questions"])`)
  These M1-era deferral assertions must be deliberately transitioned in M2 while keeping `"change_history" not in dumped` intact until M3 and keeping all optional M2 fields backward-compatible for callers constructing minimal Round 2/M1 models.

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
| :--- | :--- | :--- |
| **R2-01 / R2-02 / R2-03** | Preserve Round 2 endpoints, 3-state requirement contract, evidence verification, confirmed-only brief/deliverables, and single-call Gemini fallback | Make all M2 schema fields optional with `None`/`[]` defaults on existing models (`RequirementItem`, `ClarificationQuestion`, `ConflictItem`, `AnalysisResponse`); leave `ProjectBrief` & `GeminiRequirementExtractor` single-call flow intact. |
| **L2** | Context-aware & evidence-aware completeness checks across domains; internal `NOT_APPLICABLE` tracking; contextual explanations for why each completeness finding matters | Add `ProjectContextProfile` + `DimensionAssessment` (`CONFIRMED` / `UNCLEAR` / `MISSING` / `NOT_APPLICABLE`) in `completeness.py`; replace generic completeness boilerplate with context-grounded `"why it matters"` explanations; improve domain applicability for API/CLI/library utilities vs commerce/SaaS/healthcare/portfolio without breaking M1 regression suites. |
| **I2-01** | Transparent deterministic impact scoring across Scope, Budget/Cost, Timeline/Deadline, Technical Architecture, and Operational/Delivery Risk + dependency awareness | Build pure deterministic `prioritizer.py` using explicit `0–3` integer factor scores (`ImpactFactorScores`), additive capped dependency adjustments (`dependency_notes`), conflict coupling, and documented thresholds (`HIGH >= 9`, `MEDIUM >= 5`, `LOW < 5`). |
| **I2-02** | Output `HIGH`/`MEDIUM`/`LOW`, context-grounded `reason`, `risk_if_unresolved`, deterministic ordering & tie-breaking, and links to requirement/finding/conflict/question | Emit `PrioritizedDecision` list in `AnalysisResponse`, enrich `RequirementItem` (when `UNCLEAR`/`MISSING`), `ClarificationQuestion`, and `ConflictItem` with matching priority/reason/risk fields, sort questions & decisions by a total deterministic 5-key sort tuple, and surface in UI + text exports. |
| **I2-03** | Strictly exclude `CONFIRMED` items; distinguish uncertainty from impact; reflect contextual exceptions (`accessibility`/`compliance` -> `HIGH`); avoid marking everything `HIGH` | Enforce `status != CONFIRMED` inside Pydantic validators & `prioritizer.py`; default `design_ux` color preference -> `LOW`, admin RBAC -> `MEDIUM`, budget/payments/deadline -> `HIGH`; escalate `design_ux` when `accessibility_critical` and `security_privacy`/RBAC when `regulated_compliance` applies. |
</phase_requirements>

---

## Existing Architecture Relevant to M2

### 1. Backend Orchestration (`backend/app/services/analyzer.py`)
Current deterministic pipeline inside `analyze_client_request()` (`lines 65-118`):
1. `GeminiRequirementExtractor.extract(...)` — single LLM call (`ExtractedAnalysisPayload`).
2. `verify_requirements(verbatim_request, extracted_payload.requirements)` -> `VerificationOutcome` (`requirements`, `id_mapping`, `category_by_id`, `warnings`).
3. `analyze_conflicts(...)` -> `ConflictAnalysisOutcome` (downgrades contradicted `CONFIRMED` items to `UNCLEAR`, emits verified `ConflictItem`s & `conflict_target_by_id`).
4. `evaluate_completeness(original_request, conflict_outcome.requirements, category_by_id)` -> `CompletenessOutcome` (`requirements`, `suggested_questions`).
5. `build_clarification_questions(...)` & `reconcile_conflict_questions(...)` -> `ClarificationQuestion[]` + 1:1 `linked_conflict_id <-> linked_question_id`.
6. `build_project_brief(completeness.requirements, category_by_id)` -> confirmed-only `ProjectBrief`.

Note: `brief_builder.py:build_analysis_response()` mirrors steps 2, 3, 5, 6 directly (used extensively in unit tests). Wiring M2 prioritisation into **both** `analyzer.py` (with `completeness` context) and `build_analysis_response()` ensures standalone unit tests of `build_analysis_response()` also get valid deterministic prioritisation when unresolved items exist.

### 2. Completeness Engine (`backend/app/services/completeness.py`) — L2 Baseline & Gaps
- Currently defines 12 `COMPLETENESS_DIMENSIONS` (`lines 1331-1444`).
- **Observed L2 gaps:**
  1. **7 of 12 dimensions still use `_always_applicable`** (`budget`, `timeline_constraints`, `users_roles`, `functional_scope`, `infrastructure_hosting`, `maintenance_support`, `acceptance_criteria`). For example, a local Python CLI tool / SDK library (`no server hosting needed`) still triggers `infrastructure_hosting` unless hosting signals exist, and `_is_ui_applicable` checks narrow exact tokens (`api-only|headless api|cli tool|command-line tool|backend service only`) missing `"REST API backend"`, `"microservice"`, `"background worker"`, `"SDK library"`.
  2. **Discarded internal `NOT_APPLICABLE` classification:** `evaluate_completeness()` computes `inapplicable_dims: set[str]` (`lines 2398-2402`) and drops it instead of retaining structured per-dimension assessments (`CONFIRMED`, `UNCLEAR`, `MISSING`, `NOT_APPLICABLE`) with context rationale.
  3. **Generic gap boilerplate instead of contextual `"why it matters"` explanations:** Line `2469` sets identical `evidence_note="Identified by software project completeness check (not stated in the original request)."` on every synthetic gap, and 8 of 12 dimensions use static `default_question` + static `rationale` with no awareness of whether the project is healthcare, regulated SaaS, e-commerce, internal tooling, portfolio, or API/CLI.
  4. **Existing regression constraints that MUST stay green (`test_completeness.py`):**
     - `test_cross_domain_seven_project_regression_matrix` asserts exact expected and forbidden `req-gap-*` sets across `ecommerce`, `saas_pm`, `portfolio`, `mobile_app` (expects `users_roles` when technician RBAC/accounts unspecified), `food_delivery`, `enterprise_erp`, and `hr_management` (expects `users_roles`, `maintenance_support`, `timeline_constraints`).
     - `test_portfolio_website_end_to_end_five_findings` expects `req-gap-security_privacy` when a portfolio includes a contact form + admin area (PII/auth trigger).
     - `test_all_twelve_completeness_dimensions_preserved_without_question_cap` asserts `len(COMPLETENESS_DIMENSIONS) == 12`.

### 3. Schemas (`backend/app/schemas/brief.py`)
- Strict public response models (`ConfigDict(extra="forbid")`): `RequirementItem`, `ClarificationQuestion`, `ConflictItem`, `ProjectBrief`, `AnalysisResponse`.
- Untrusted extraction models (`ConfigDict(extra="ignore")`): `ExtractedRequirementCandidate`, `ExtractedClarificationCandidate`, `ExtractedConflictCandidate`, `ExtractedAnalysisPayload`.
- Cross-reference validator `AnalysisResponse.enforce_cross_references()` (`lines 380-458`) checks requirement IDs, question targets & `target_status`, conflict IDs, `linked_question_id <-> linked_conflict_id` 1:1 symmetry, and deliverable eligibility (`status == CONFIRMED`).

### 4. Frontend (`frontend/src/`)
- `types/brief.ts` & `lib/api.ts`: strictly typed TypeScript interfaces matching `brief.py` with runtime shape validation (`isAnalysisResponse`) and existing Node unit tests (`api.test.mjs`, `export.test.mjs`).
- `ClarificationQuestionsPanel.tsx` renders questions in array order with `Urgency/Status` badges (`Conflict review`, `Unclear`, `Missing`) and `rationale`.
- `RequirementCard.tsx` renders `status` + `evidence_status` + verified quotes + `evidence_note`.
- `ConflictsPanel.tsx` renders `relationship` + `resolution_status` + evidence + jump links.
- `BriefReadyWorkspace.tsx` coordinates jump nav, sticky `OriginalRequestPanel` highlights, and requirement/question focus scroll.

---

## Proposed M2 Architecture

### 1. Structured Project Context & Internal Completeness Assessments (L2 in `completeness.py`)
Introduce two lightweight frozen dataclasses in `completeness.py`:
- `ProjectContextProfile`:
  - `domain`: `"ecommerce" | "food_delivery" | "saas" | "healthcare" | "portfolio" | "internal_tool" | "api_cli" | "booking" | "general"`
  - `is_local_cli_or_library`: `bool` (e.g., CLI tool / SDK / library with no web deployment signal)
  - `has_ui`: `bool`
  - `regulated_compliance`: `bool` (HIPAA, GDPR, DPDP, PCI-DSS, SOC 2, medical/patient records, financial/KYC compliance)
  - `accessibility_critical`: `bool` (WCAG, ADA, Section 508, screen reader, assistive tech, disability/elderly access, public government portal accessibility)
  - `financial_transactional`: `bool` (checkout, online payments, invoicing, marketplace transactions)
  - `high_security_exposure`: `bool` (patient/financial/children data, SSO/MFA/RBAC, multi-tenant customer accounts)
  - `sensitive_integration_signals`: `bool`
- `DimensionAssessment`:
  - `dimension_id: str`
  - `status: Literal["CONFIRMED", "UNCLEAR", "MISSING", "NOT_APPLICABLE"]` (internal 4-state clarity!)
  - `context_reason: str` (deterministic, project-specific explanation of why this dimension matters or why it is `NOT_APPLICABLE` here)

Preserve `RequirementStatus` (`CONFIRMED`, `UNCLEAR`, `MISSING`) on the public `RequirementItem` contract while attaching context-grounded `"why this finding matters"` explanations onto synthetic gap `evidence_note` and `CompletenessOutcome`:
- Extend `CompletenessOutcome` cleanly with optional defaulted fields:
  - `context_profile: ProjectContextProfile | None = None`
  - `dimension_assessments: tuple[DimensionAssessment, ...] = ()`
  - `dimension_reasons: dict[str, str] = field(default_factory=dict)`
- Refine applicability predicates without violating any existing M1/R2 scenario assertions:
  - `_is_ui_applicable`: additionally exclude `REST API backend` / `backend service` / `microservice` / `worker` / `SDK` / `library` when no UI keyword applies.
  - `_is_hosting_applicable`: mark `NOT_APPLICABLE` ONLY for pure local CLI tools / standalone developer libraries (`_LOCAL_CLI_OR_LIBRARY_RE`) when server/cloud/deployment/domain hosting isn't mentioned.
  - `_is_users_roles_applicable`: mark `NOT_APPLICABLE` for stateless single-user local CLI utilities / libraries when no user account, team, staff, admin, or customer signals exist.
  - Contextual `question_builder` / `context_reason_builder` support across key dimensions (`budget`, `timeline_constraints`, `infrastructure_hosting`, `security_privacy`, `maintenance_support`, `acceptance_criteria`, `users_roles`, `payments`, `delivery_fulfillment`, `integrations`, `design_ux`) so every finding carries an accurate domain-specific reason why it matters.

### 2. Deterministic Impact Prioritisation Engine (`backend/app/services/prioritizer.py`)
Design `score_unresolved_decisions(...)` as a pure, transparent, auditable function:
- **Eligibility Filter (Hard Invariant):**
  - Requirements: `item.status in {RequirementStatus.UNCLEAR, RequirementStatus.MISSING}` ONLY. Any `CONFIRMED` requirement is skipped immediately.
  - Conflicts: `conflict.resolution_status != ConflictResolutionStatus.RESOLVED` ONLY.
- **5 Impact Factor Dimensions (`0..3` integers each):**
  - `scope`: architectural/feature surface area affected by the unresolved decision
  - `budget_cost`: direct commercial, build cost, payment/vendor pricing exposure
  - `timeline`: critical-path schedule, milestone, external review, or integration delay exposure
  - `architecture`: data schema, auth/RBAC, infrastructure topology, API/integration boundary impact
  - `operational_risk`: regulatory compliance, payment correctness, accessibility exclusion, production outages, or launch disputes
- **Transparent Contextual Escalation & Non-Inflation Defaults:**
  - `budget` (`budget_cost=3, scope=2, timeline=2, architecture=1, operational_risk=2` -> `10` -> **`HIGH`**; minor commercial formatting when core budget cap is clear -> `MEDIUM` `6–7`)
  - `payments` (`scope=2, budget_cost=2, timeline=2, architecture=3, operational_risk=2` -> `11` -> **`HIGH`** when transactional; sub-policy like secondary receipt wording when primary provider is confirmed -> `MEDIUM` `6`)
  - `timeline_constraints` (`scope=2, budget_cost=2, timeline=3, architecture=1, operational_risk=2` -> `10` -> **`HIGH`**; release cadence when primary launch date is confirmed -> `MEDIUM` `6`)
  - `users_roles` (e.g., admin permissions / RBAC -> `scope=2, budget_cost=1, timeline=1, architecture=2, operational_risk=1` -> `7` -> **`MEDIUM`**; escalated to **`HIGH`** `+2` in `regulated_compliance` / `healthcare` / `high_security_exposure`; reduced to **`LOW`** `3–4` for single-owner portfolio CMS preference)
  - `design_ux` (visual/colour/aesthetic preference -> `scope=1, budget_cost=0, timeline=1, architecture=0, operational_risk=0` -> `2` -> **`LOW`**; contextually escalated to **`HIGH`** (`>= 9`) when item or `ProjectContextProfile` indicates `accessibility_critical` — WCAG, ADA, screen-reader, contrast, disability accessibility!)
  - `security_privacy`: default **`MEDIUM`** (`6–7`) on general sites; contextually escalated to **`HIGH`** (`11–13`) when `regulated_compliance` (HIPAA, GDPR, DPDP, PCI-DSS, patient records, financial PII) applies!
  - `acceptance_criteria`, `infrastructure_hosting`, `integrations`: default **`MEDIUM`** (`5–8`), promoted to **`HIGH`** only when tied to regulated compliance, core external ERP/payment API dependency, or active conflict.
  - `maintenance_support`: **`LOW`** (`4`) on personal portfolio / simple brochure, **`MEDIUM`** (`5–6`) on SaaS / commerce / enterprise SLA.
  - `functional_scope`: **`HIGH`** (`9–10`) for core workflow ambiguity (`CONFIRMED`-downgraded feature / contradicted scope) vs **`MEDIUM`** (`6`) for narrow secondary capability vs **`LOW`** (`3–4`) for purely cosmetic/tentative preference.
  - `CONTRADICTION` / `CONDITIONAL_OVERLAP` / `POSSIBLE_CONFLICT`: conflicts inherit the highest impact dimension of their involved passages + contradiction severity boost (`+3` for `CONTRADICTION`, `+1` for `CONDITIONAL_OVERLAP` / `POSSIBLE_CONFLICT`), typically **`HIGH`** for direct contradictions affecting payments/scope/timeline/budget and **`MEDIUM`** for isolated non-critical overlaps.
- **Explicit Cross-Decision Dependencies (`dependency_notes` + capped `<= +2` adjustment):**
  - Unresolved `functional_scope` (or active `CONTRADICTION`) adds `+1` dependency coupling note to co-occurring unresolved `budget`, `timeline_constraints`, and `acceptance_criteria`.
  - Unresolved `users_roles` adds `+1` note to co-occurring unresolved `security_privacy` (access control depends on role model).
  - Unresolved `payments` adds `+1` note to co-occurring unresolved `delivery_fulfillment` (e.g., COD/fee policy interaction) and `integrations` (when payment-adjacent/webhook scope is undecided).
  - *Guardrail:* Dependency boost applies only to operational/structural dependencies — never elevates purely cosmetic preferences (`design_ux` color/aesthetics without accessibility signals) into false `HIGH` ratings.
- **Thresholds & Deterministic Ordering:**
  - `score >= 9` -> `ImpactLevel.HIGH`
  - `5 <= score < 9` -> `ImpactLevel.MEDIUM`
  - `score < 5` -> `ImpactLevel.LOW`
  - Total deterministic sort key on `PrioritizedDecision`:
    `(priority_rank_asc, -score, target_type_rank_asc, dimension_tie_rank_asc, decision_id)`
    followed by assigning monotonic `rank = 1..N`.
- **Canonical Entity Mapping & Question Ordering:**
  - `prioritize_decisions()` produces:
    1. Updated `requirements` (every `UNCLEAR`/`MISSING` item receives its computed `impact_level`, `impact_reason`, `risk_if_unresolved`; every `CONFIRMED` item keeps those strictly `None`).
    2. Updated `conflicts` (each unresolved conflict receives its `impact_level`).
    3. Updated `clarification_questions` (each question receives matching `impact_level`, `impact_score`, `impact_reason`, `risk_if_unresolved`, deterministically sorted cleanly from highest priority/score down, preserving question IDs & 1:1 `linked_conflict_id <-> linked_question_id`).
    4. Ordered `prioritized_decisions: list[PrioritizedDecision]` (one non-redundant ranked entry per unresolved conflict plus every unresolved requirement not already solely represented by an active conflict target, linked back to `related_requirement_id`, `related_conflict_id`, and `linked_question_id`).

### 3. Backward-Compatible Schema & Frontend Surface
- All M2 fields on existing Pydantic models & TypeScript interfaces default cleanly (`None` / `[]`), preserving Round 2 JSON deserialization, M1 `api.test.mjs` payloads, and `export.test.mjs`.
- New `DecisionPrioritiesPanel.tsx` displays ranked decisions with `HIGH`/`MEDIUM`/`LOW` semantic color badges, priority filter pills (`All`, `HIGH`, `MEDIUM`, `LOW`), factor breakdown pills, `reason`, `risk_if_unresolved`, `dependency_notes`, and jump buttons to requirement/conflict/question.
- `ClarificationQuestionsPanel.tsx`, `RequirementCard.tsx` (`status !== "CONFIRMED"` only), `ConflictsPanel.tsx`, and `formatClarificationQuestionsText()` (`export.ts`) display aligned priority/reason/risk metadata.

---

## Potential Regression Risks & Mitigations

| Risk | Why It Could Happen | Concrete Mitigation |
| :--- | :--- | :--- |
| Pre-M2 unit tests assert `"impact_level" not in ClarificationQuestion.model_fields` or `"priority" not in q` | `test_schemas.py:205`, `test_brief_builder.py:223`, `test_analyze_api.py:423` explicitly deferred M2 until M2 | Update those 3 intentional gate assertions to verify M2 fields (`impact_level` present, `CONFIRMED` excluded, `change_history` still absent until M3). |
| Applicability refinement drops a gap expected by M1's `test_cross_domain_seven_project_regression_matrix` or `test_portfolio_website_end_to_end_five_findings` | Marking `users_roles` or `security_privacy` inapplicable too aggressively | Restrict new `infrastructure_hosting` / `users_roles` `NOT_APPLICABLE` rules strictly to `_LOCAL_CLI_OR_LIBRARY_RE` utilities with zero multi-user/server signals; keep all 7 existing matrix scenarios passing unchanged. |
| Dependency coupling pushes `LOW` visual preference to `MEDIUM`/`HIGH` or inflates every item to `HIGH` | Over-aggressive dependency bonus | Cap dependency bonus at `+2`, exempt purely cosmetic `design_ux` (without accessibility triggers), and test baseline mixed requests asserting all three tiers (`HIGH`, `MEDIUM`, `LOW`) co-exist. |
| `enforce_cross_references()` breaks tests calling `ClarificationQuestion(...)` or `AnalysisResponse(...)` manually without M2 fields | Strict validator assuming `prioritized_decisions` must always cover every item | Validate consistency *of* `prioritized_decisions` and *of* non-null `impact_level` fields (`CONFIRMED` forbidden), without forbidding `prioritized_decisions=[]` in hand-built Round 2/M1 unit fixtures. |
| Sorting `clarification_questions` alters index expectations in existing tests | Tests indexing `[0]` on `clarification_questions` | Audit `test_brief_builder.py` & `test_analyze_api.py`: verify tests look up by `target_item_id` or adjust cleanly only if an M1 test relied on arbitrary insertion order (prefer preserving deterministic tie-breakers matching input order within equal scores!). |

---

## Validation Architecture

- **Unit & Cross-Domain Completeness Tests (`test_completeness.py`):** Test `ProjectContextProfile`, internal `NOT_APPLICABLE` statuses (`DimensionAssessment`), contextual explanations (`evidence_note` / `dimension_reasons`), CLI/API utility vs SaaS vs healthcare vs portfolio vs e-commerce.
- **Prioritiser Unit Matrix (`test_prioritizer.py`):** Cover every item in `ANTIGRAVITY.md` §8 Prioritisation/Completeness matrix:
  - Missing budget / payment / deadline -> `HIGH`
  - Missing admin permissions -> `MEDIUM` (and `HIGH` under compliance/healthcare)
  - Visual/colour preference (`UNCLEAR`) -> `LOW`
  - Context-sensitive accessibility / HIPAA / GDPR compliance -> `HIGH`
  - Equal-score deterministic priority tie-breaking across multiple runs & input permutations
  - `CONFIRMED` requirement exclusion (invariant + runtime assertion)
  - Missing `category` / sparse metadata resilience (falls back gracefully from text)
  - Multi-factor dependency boost without `LOW` inflation
- **API & Frontend Verification:** `test_analyze_api.py` verifying `POST /api/analyze` returns populated `prioritized_decisions`, keeps `call_count == 1`, excludes `CONFIRMED`, and preserves backward compatibility; `api.test.mjs`, `export.test.mjs`, `npm run lint`, `npx tsc --noEmit`, `npm run build`.
