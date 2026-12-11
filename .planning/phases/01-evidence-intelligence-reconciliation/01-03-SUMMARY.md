# Plan 01-03 (M1C) Summary — Conditional Conflict Intelligence & Pipeline Linking

**Executed:** 2026-12-11
**Plan:** `.planning/phases/01-evidence-intelligence-reconciliation/01-03-PLAN.md` (Wave 3 / M1C only)
**Requirements Completed:** `R2-01`, `R2-02`, `R2-03`, `L1`, `L3`, `I1-03`, `I1-04`, `I1-05`
**Commits/Pushes/Deploys:** None (per developer instruction)

---

## Implemented Behaviour

1. **Conflict Schemas & Cross-Reference Validation (`backend/app/schemas/brief.py`, `backend/app/schemas/__init__.py`)**
   - Added `ConflictRelationship` (`CONTRADICTION`, `CONDITIONAL_OVERLAP`, `POSSIBLE_CONFLICT`) and `ConflictResolutionStatus` (`UNRESOLVED`, `RESOLVED`, `NEEDS_REVIEW`).
   - Added `ConflictItem` (`extra="forbid"`) enforcing non-blank `conflict_id`, `title`, `explanation`, non-blank `involved_requirement_ids`, `len(evidence_items) >= 2`, and `EvidenceStatus.VERIFIED` on every conflict evidence passage.
   - Added `linked_conflict_id: str | None = None` to `ClarificationQuestion` (keeping `impact_level` and `priority` absent until M2).
   - Extended `AnalysisResponse` with `conflicts: list[ConflictItem] = Field(default_factory=list)` and updated `enforce_cross_references()` to validate unique `conflict_id`s, valid non-`MISSING` `involved_requirement_ids`, and bidirectional `ConflictItem.linked_question_id <-> ClarificationQuestion.linked_conflict_id` parity.
   - Added untrusted extraction schemas `ExtractedConflictEvidenceCandidate` and `ExtractedConflictCandidate` (`extra="ignore"`) plus `conflicts` on `ExtractedAnalysisPayload`.

2. **Deterministic Conflict Verification & Conditional/Exception Guardrails (`backend/app/services/conflict_analyzer.py`, `backend/app/services/__init__.py`)**
   - Implemented `ConflictAnalysisOutcome` and `analyze_conflicts()` exporting through `backend/app/services/__init__.py`.
   - Verifies every conflict passage strictly against its named `source_id` via `verify_quote_in_sources(..., excluded_spans=...)`, disambiguating repeated identical phrases across multiple occurrences and rejecting candidates with `< 2` distinct verified spans with warnings.
   - Applies conditional/exception guardrails to reclassify scoped compatible rules (such as member exemptions, threshold fees, and handling surcharges without universal quantifiers) from `CONTRADICTION` to `CONDITIONAL_OVERLAP` (`NEEDS_REVIEW`), discard cleanly disjoint threshold partitions (`conflicts == []`), and reject `MISSING`-only conflict proposals.
   - Runs conservative deterministic contradiction and conditional-overlap safety nets across sources and non-`MISSING` requirements (exclusion vs. inclusion, universal free shipping vs. fees, compatible conditional overlaps, distant same-phase budgets and launch timelines).
   - Downgrades involved `CONFIRMED` requirements in `CONTRADICTION` (or mutually exclusive `POSSIBLE_CONFLICT`) to `UNCLEAR(VERIFIED)` with explanatory `evidence_note`, and guarantees unique `UNCLEAR` question targets in `conflict_target_by_id` (creating `req-conflict-*` review items when all involved conditional rules remain `CONFIRMED`).

3. **Single-Call Gemini Instructions & Pipeline Wiring (`backend/app/services/gemini_client.py`, `backend/app/services/brief_builder.py`, `backend/app/services/analyzer.py`)**
   - Updated `_SYSTEM_INSTRUCTION` and `_format_extraction_prompt` in `gemini_client.py` to instruct multi-passage `evidence_quotes` and conflict/conditional extraction within the existing single structured Gemini call (`call_count == 1`).
   - Extended `build_clarification_questions()` in `brief_builder.py` (preserving its 2-tuple signature) with `conflicts`, `conflict_target_by_id`, and `conflict_questions`, exempting active conflict targets from M1B suppression, avoiding duplicate fallback questions on secondary conflict-downgraded siblings, and setting `linked_conflict_id`; added `reconcile_conflict_questions()` and updated `build_analysis_response()`.
   - Wired `analyze_conflicts()` between `verify_requirements()` and `evaluate_completeness()`, plus `reconcile_conflict_questions()` before `AnalysisResponse` construction in `analyzer.py`.

4. **Tests Added & Updated (`backend/tests/test_conflict_analyzer.py`, `backend/tests/test_brief_builder.py`, `backend/tests/test_analyze_api.py`)**
   - Created `backend/tests/test_conflict_analyzer.py` (6 unit test functions covering direct/adjacent contradictions, distant multi-paragraph contradictions, compatible conditional overlap vs. cleanly disjoint partitions, `POSSIBLE_CONFLICT`, unverifiable quote rejection + two-source repeated-phrase disambiguation, and `MISSING`-not-conflict invariants).
   - Updated `backend/tests/test_brief_builder.py` (`test_round3_features_are_absent_from_clarification_and_brief_models` updated to `dumped["conflicts"] == []` while keeping `impact_level`, `priority`, and `change_history` absent, plus 2 new conflict-question linking & deliverable-protection tests).
   - Added 2 `POST /api/analyze` mocked-Gemini integration tests in `backend/tests/test_analyze_api.py` covering multi-passage offsets, `CONTRADICTION` downgrade, `CONDITIONAL_OVERLAP` guardrail reclassification, L1 reconciliation, and `mock_client.models_mock.call_count == 1`.

---

## Verification Results

- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_conflict_analyzer.py tests/test_schemas.py tests/test_brief_builder.py tests/test_evidence_verifier.py -v` (Standard Sandbox): **70 passed in 0.19s**.
- `cd backend; .\.venv\Scripts\python.exe -m pytest -v` (`BypassSandbox: true`, all 9 backend test suites): **184 passed in 2.70s** (0 failures, 0 skipped).
- `cd backend; .\.venv\Scripts\python.exe -c ...` (Standard Sandbox): `ExtractedAnalysisPayload.model_json_schema()` and `_build_generation_config('gemini-3.5-flash-lite')` verified cleanly.
- `cd backend; .\.venv\Scripts\python.exe -m compileall -q app tests` (Standard Sandbox): exited with code 0.

---

## Next Step
Waiting for developer confirmation before proceeding to **Wave 4 / M1D (`01-04-PLAN.md` — Frontend multi-passage evidence highlighting, `ConflictsPanel`, and regression gate)**.
