# Plan 02-01 Summary — M2 Impact Schemas & L2 Context-Aware Completeness Accuracy

**Executed:** 2026-12-12
**Plan:** `.planning/phases/02-impact-prioritisation-completeness-accuracy/02-01-PLAN.md` (Wave 1 only)
**Requirements Covered:** `R2-01`, `R2-02`, `L2`, `I2-01`, `I2-02`, `I2-03`
**Commits/Pushes/Deploys:** None (per developer instructions)

---

## Implemented Behaviour

1. **Backend M2 Impact Prioritisation Schemas (`backend/app/schemas/brief.py`, `backend/app/schemas/__init__.py`)**
   - Added `ImpactLevel` (`HIGH`, `MEDIUM`, `LOW`), `ImpactFactorScores` (`0..3` integer bounds across `scope`, `budget_cost`, `timeline`, `architecture`, `operational_risk`, enforced `total_score == sum`), and `PrioritizedDecision` (`extra="forbid"`, non-blank text/ID checks, monotonic ranking target constraints).
   - Added optional defaulted M2 priority fields on `RequirementItem` (`impact_level`, `impact_reason`, `risk_if_unresolved`), `ClarificationQuestion` (`impact_level`, `impact_score`, `impact_reason`, `risk_if_unresolved`), `ConflictItem` (`impact_level`), and `AnalysisResponse` (`prioritized_decisions`) so Round 2 and M1 fixtures continue instantiating without M2 metadata.
   - Enforced strict `CONFIRMED` and `RESOLVED` exclusion across `RequirementItem`, `PrioritizedDecision`, `ReclassificationRequest.apply()` (clears priority fields when promoting to `CONFIRMED`), and `AnalysisResponse.enforce_cross_references()` (unique IDs, monotonic `1..N` ranks, and target status consistency across `REQUIREMENT` vs. `CONFLICT` entries).

2. **L2 Context-Aware Completeness Accuracy (`backend/app/services/completeness.py`, `backend/app/services/__init__.py`)**
   - Added `ProjectContextProfile`, `DimensionAssessment`, and `build_project_context_profile()` inferring project domain (`ecommerce`, `food_delivery`, `saas`, `healthcare`, `portfolio`, `internal_tool`, `api_cli`, `booking`, `general`) and risk flags (`has_ui`, `is_local_cli_or_library`, `is_single_owner_portfolio`, `regulated_compliance`, `accessibility_critical`, `financial_transactional`, `high_security_exposure`).
   - Extended `CompletenessOutcome` cleanly with `context_profile`, internal 4-state `dimension_assessments` (`CONFIRMED`, `UNCLEAR`, `MISSING`, `NOT_APPLICABLE`), and `dimension_reasons` while keeping public `RequirementStatus` strictly three-state.
   - Refined `_is_ui_applicable`, `_is_hosting_applicable`, and `_is_users_roles_applicable` for non-UI backend services and standalone local CLI/library utilities (`_LOCAL_CLI_OR_LIBRARY_RE`) without changing existing cross-domain regression expectations.
   - Added `_build_dimension_context_reason()` generating context-grounded explanations for `DimensionAssessment.context_reason`, synthetic `req-gap-*` `evidence_note` values, and non-custom `suggested_questions` rationales.

3. **Regression Tests Added & Updated (`backend/tests/test_schemas.py`, `backend/tests/test_completeness.py`)**
   - Transitioned `test_clarification_question_must_reference_unclear_or_missing_and_has_optional_m2_priority` in `test_schemas.py` and added `test_prioritized_decision_and_confirmed_exclusion_invariants` covering factor sums, `CONFIRMED` / `RESOLVED` rejection, `AnalysisResponse` cross-references, and Round 2 omitted-field compatibility.
   - Added `test_l2_internal_not_applicable_states_and_cli_domain_accuracy` and `test_l2_context_grounded_explanations_differ_by_domain_and_preserve_three_states` in `test_completeness.py`.

---

## Verification Results

- `cd backend; .\.venv\Scripts\python.exe -m compileall -q app tests` (Standard Sandbox): exited `0`.
- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_completeness.py tests/test_schemas.py -v --tb=short -ra` (`BypassSandbox: true`): **96 passed in 1.23s** (`0` failed, `0` skipped).
- `git diff --check`: exited `0` (clean diff formatting, only planned Wave 1 files modified).

---

## Known Limitations & Sequencing Note

- Waves 2–4 (`02-02-PLAN.md` prioritizer engine + pipeline wiring, `02-03-PLAN.md` frontend UI/guards/exports, `02-04-PLAN.md` cross-domain exit gate) are not yet executed. Because `prioritizer.py` (`02-02`) is not wired yet, `AnalysisResponse.prioritized_decisions` remains `[]` and the two pre-M2 deferral assertions in `backend/tests/test_brief_builder.py:223` and `backend/tests/test_analyze_api.py:423` will transition in Wave 2 (`02-02-PLAN.md`).
