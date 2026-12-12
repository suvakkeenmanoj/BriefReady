# BriefReady — Project State

**Last Updated:** 2026-12-12
**Current Phase:** Phase 1 PR #1 Hardening + Cross-Wave Cleanup Complete & Verified (Awaiting Final Review Before M2)
**Active Branch:** `round3-development` (`4424d6f` + uncommitted Waves A–D & Cross-Wave Cleanup changes)

---

## Verified Baseline & Phase 1 (M1A–M1D) Progress
- **M1A (`01-01-PLAN.md`):** Implemented `EvidenceSourceId`, `EvidenceItem`, `RequirementItem.evidence_items`, `ExtractedRequirementCandidate.evidence_quotes`, `find_all_quote_matches()`, `verify_quote_in_sources()`, multi-passage `verify_requirements()`, and `ReclassificationRequest` / `verify_reclassification()` propagation (`01-01-SUMMARY.md`).
- **M1B (`01-02-PLAN.md`):** Implemented semantic completeness sub-facet/dimension inference (`infer_requirement_dimension()`, `infer_requirement_subfacet()`, `resolved_confirmed_subfacets()`), expanded L1 coverage patterns, clause-scoped payment deferral isolation, redundant Gemini `MISSING` pruning in `completeness.py`, and multi-passage `evidence_items` inspection, semantic question deduplication, and answered-state suppression in `brief_builder.py` while preserving Round 2 distinctions and return signatures (`01-02-SUMMARY.md`).
- **M1C (`01-03-PLAN.md`):** Implemented `ConflictItem`, `ConflictRelationship`, `ConflictResolutionStatus`, `ClarificationQuestion.linked_conflict_id`, `AnalysisResponse.conflicts`, deterministic `conflict_analyzer.py` (with source-isolated passage verification, `excluded_spans` repeated-phrase disambiguation, conditional/exception and disjoint-rule guardrails, `CONFIRMED -> UNCLEAR` scope protection, and unique `conflict_target_by_id` targets), single-call `gemini_client.py` instructions, `reconcile_conflict_questions()` in `brief_builder.py`, and `analyzer.py` end-to-end wiring (`01-03-SUMMARY.md`).
- **M1D (`01-04-PLAN.md`):** Implemented frontend `ConflictItem` / `EvidenceItem` / `HighlightTarget` types, runtime validation guards and `extractHighlightSegments()` codepoint slicer (`api.ts`, `api.test.mjs`), multi-passage `RequirementCard` / `OriginalRequestPanel` offset highlighting, `ConflictsPanel.tsx`, `#question-{id}` anchors + `"Conflict review"` badges in `ClarificationQuestionsPanel.tsx`, and `BriefReadyWorkspace.tsx` integration (`01-04-SUMMARY.md`).

## PR #1 Hardening Progress (`01-05-PLAN.md`)
- **Wave A (`evidence_verifier.py`, `test_evidence_verifier.py`):** **Implementation & Verification Complete (`01-05-WAVE-A-SUMMARY.md`)**.
  - Implemented fixes: scope-exclusion applicability & multi-passage retention in `_split_mixed_unclear_item()` and `_split_mixed_domain_hosting_item()`, cross-passage domain/hosting clause collection, and strict source/offset/slice/alnum/word-boundary validation before span preservation in `verify_reclassification()`.
  - **Focused & Unit Regression Suites (`test_evidence_verifier.py`, `test_schemas.py`, `test_brief_builder.py`, `test_conflict_analyzer.py`):** `74 passed in 0.28s`.
  - **Complete Backend Test Suite (all 9 backend test suites, Python `3.12.10`):** `188 passed in 3.29s` (`0` failures, `0` skipped).
  - **Diff Hygiene & Bytecode (`git diff --check`, `compileall -q`):** Exited `0` with no errors.
- **Wave B (`completeness.py`, `test_completeness.py`):** **Implementation & Verification Complete (`01-05-WAVE-B-PLAN.md`, `01-05-WAVE-B-SUMMARY.md`)**.
  - Implemented fixes (Tasks B1–B5): context-qualified `_RAILWAY_HOSTING_PATTERN` (`_CONCRETE_HOSTING_RE`, `_HOSTING_REQ_RE`), `(?:yet\s+)?` in `_INDECISION_OR_DEFERRAL_RE` + qualifier-preserving `_PAYMENT_DEFERRAL_CLAUSE_SPLIT_RE`, strictly concrete decision-level pruning in `_confirmed_evidence_answers_missing_decision()` decoupled from `dimension.is_covered()`, subfacet-strict matching in `evaluate_completeness()` (`infer_requirement_subfacet()`), and `domain_ownership` guard in `_hosting_covered()`.
  - **Sandboxed Unit Suites (`test_evidence_verifier.py`, `test_schemas.py`, `test_brief_builder.py`, `test_conflict_analyzer.py`):** `74 passed in 0.19s`.
  - **Complete `test_completeness.py` Suite (`BypassSandbox: true`):** `64 passed in 0.70s` (`51` existing + `13` expanded Wave B regression test cases).
  - **Complete Backend Test Suite (`BypassSandbox: true`, all 9 suites, Python `3.12.10`):** `201 passed in 3.45s` (`0` failures, `0` skipped).
  - **Diff Hygiene & Bytecode (`git diff --check`, `compileall -q`):** Exited `0` with no errors.
- **Wave C (`conflict_analyzer.py`, `gemini_client.py`):** **Implementation & Verification Complete (`01-05-WAVE-C-PLAN.md`, `01-05-WAVE-C-SUMMARY.md`)**.
  - Implemented fixes (Tasks C1–C6): upfront `sources` validation (`_validate_sources_contract`), exact `_SelectedSpan` offset verification (`_verify_selected_spans`), digit-terminated sentence splitting (`_SENTENCE_BREAK_RE`), inclusive vs. strict threshold bounds (`_is_cleanly_disjoint_rules`), separated 3-layer timeline interval assessment (`_extract_timeline_interval` + `_assess_timeline_intervals` preserving `NEEDS_REVIEW` for narrow disjoint intervals like `<= 10d` vs `>= 12d`), `"cap"` budget interval upper bounds + all-pairs comparisons, base shipping vs. handling surcharge 4-case matrix across deterministic & Gemini candidate paths, distinct/opposing-evidence guards (`_has_verifiable_opposing_evidence`, `_is_mutually_exclusive_possible_conflict`), precedence upgrade replacing weaker `POSSIBLE_CONFLICT` items, evidence-verified `involved_requirement_ids` attribution, contained per-item `conflicts[]` validation in `_parse_extracted_payload()`, and updated `_SYSTEM_INSTRUCTION` Rule 11.
  - **Sandboxed Sync Unit Suites (`test_conflict_analyzer.py`, `test_evidence_verifier.py`, `test_schemas.py`, `test_brief_builder.py`):** `81 passed in 0.17s`.
  - **Async & API Suites (`BypassSandbox: true`: `test_gemini_client.py`, `test_completeness.py`, `test_analyze_api.py`):** `117 passed in 2.84s`.
  - **Complete Backend Test Suite (`BypassSandbox: true`, all 9 suites, Python `3.12.10`):** `209 passed in 2.95s` (`0` failures, `0` skipped).
  - **Diff Hygiene & Bytecode (`git diff --check`, `compileall -q`):** Exited `0` with no errors.
- **Wave D (`brief_builder.py`, `test_brief_builder.py`):** **Implementation & Verification Complete (`01-05-WAVE-D-PLAN.md`, `01-05-WAVE-D-SUMMARY.md`)**.
  - Implemented fixes (Tasks D1–D5): conflict-target reservation against ordinary candidates + separated `conflict_questions_map` > `conflict_by_id` > `suggested_questions_map` Loop 2 precedence (Major `#3`), expanded `_TOKEN_STEM_MAP` / `_SUBFACET_DECISION_TOPICS` / `_SINGLE_TOPIC_INTENT_ALIASES` + `_question_decision_topics()` + `_effective_question_subfacet()` + fallback suggestion recovery on `if target_item.id not in suggested_questions_map` + `"defined"` stopword (Major `#1`), decision-level confirmed-state suppression reusing `completeness.py` read-only with isolated `eval_requirements` and explicit payment-provider/ops/budget/timeline/RBAC sub-decision guards (Major `#2` + Wave B handoff), capability-scoped `_has_applicable_scope_exclusion()` with exclusion-free `positive_tokens`, `, and it/this/that/they/which` splitting, wrapper/action normalization, and extended `_FEATURE_NOUN_GUARD_RE` (Major `#4`), updated Nitpick `1078-1081` conflict-exemption fixture, and 4 new Wave D regression tests.
  - **Focused `test_brief_builder.py` Suite (Standard Sandbox):** `24 passed in 0.16s`.
  - **Sandboxed Sync Unit Suites (`test_brief_builder.py`, `test_evidence_verifier.py`, `test_schemas.py`, `test_conflict_analyzer.py`):** `85 passed in 0.26s`.
  - **Async & API Suites (`BypassSandbox: true`: `test_completeness.py`, `test_gemini_client.py`, `test_analyze_api.py`):** `117 passed in 4.85s`.
  - **Complete Backend Test Suite (`BypassSandbox: true`, all 9 suites, Python `3.12.10`):** `213 passed in 3.75s` (`0` failures, `0` skipped).
  - **Frontend Verification (`cd frontend`):** `npm run lint` (`0` errors), `npx tsc --noEmit` (`0` errors), `node --test src/lib/api.test.mjs src/lib/export.test.mjs` (`9 passed`, `0` failed, `0` skipped), `npm run build` (`BypassSandbox: true` for Google Fonts access: exited `0`).
  - **Diff Hygiene & Bytecode (`git diff --check`, `compileall -q`):** Exited `0` with no errors.
- **Cross-Wave Integration Cleanup (`01-06-CROSS-WAVE-CLEANUP-PLAN.md`, `01-06-CROSS-WAVE-CLEANUP-SUMMARY.md`):** **Implementation & Verification Complete**.
  - Implemented fixes: mirrored capability-scoped exclusion matching (`_normalize_scope_capability_tokens()`, `_clause_targets_positive_capability()`, `_has_applicable_scope_pattern()`) and removed raw description/confirmed-clause early exits in `evidence_verifier.py` (`Spreadsheet Export` vs. unrelated future-phase `PDF export`); guarded `infer_requirement_subfacet()` for `budget`-tagged `"Commercial Payment Terms"`, replaced cross-dimension `confirmed_ctx` lookups with `_dimension_confirmed_evidence_text()`, gated `budget`/`timeline_constraints`/`users_roles` sub-decision fallbacks upfront, and added `_canonical_payment_providers()` in `completeness.py`; extended `_extract_budget_interval()` with `never|cannot|do(es)? not exceed`, extracted `_is_universal_free_shipping_vs_base_fee()`, fixed `_has_disjoint_candidate_budgets()` currency comparability, and enforced pair-specific `_are_compatible_non_conflicting_budgets()` in `_classify_candidate_relationship()` and `_is_mutually_exclusive_possible_conflict()` in `conflict_analyzer.py`.
  - **Added 16 Regression Tests (`4` in `test_evidence_verifier.py`, `7` in `test_completeness.py`, `5` in `test_conflict_analyzer.py`, including mixed compatible + incompatible `$10k/$8k/$12k` budget test).**
  - **Focused Regression Suites (`test_evidence_verifier.py`, `test_completeness.py`, `test_conflict_analyzer.py`, `BypassSandbox: true`):** `123 passed in 0.91s` (`0` failures, `0` skipped).
  - **Complete Backend Test Suite (`BypassSandbox: true`, all 9 suites, Python `3.12.10`):** `229 passed in 3.28s` (`0` failures, `0` skipped).
  - **Frontend Verification (`cd frontend`, Standard Sandbox):** `npm run lint` (`0` errors), `npx tsc --noEmit` (`0` errors), `node --test src/lib/api.test.mjs src/lib/export.test.mjs` (`9 passed in 171.93ms`), `npm run build` (`exited 0`, `Compiled successfully in 544ms`).
  - **Diff Hygiene & Bytecode (`git diff --check`, `compileall -q`):** Exited `0` with no errors.

---

## Key Decisions & Guardrails Established
1. **Preserve Round 2 Contracts**: Keep `POST /api/analyze` and `GET /health` backward-compatible; extend schemas carefully without breaking existing consumers/tests.
2. **No Full Chat History Archive (M3)**: Persist only `original_request`, `latest_clarification_response`, `previous_project_snapshot`, and `current_project_snapshot`.
3. **Deployment Preservation**: Do not touch production Vercel or backend services until M5 and explicit developer approval; clarify actual backend production host (`Azure App Service` in `README.md` vs. `Render` in `AGENTS.md`).
4. **Local Env Observation**: `backend/.env` currently sets `GEMINI_MODEL=gemini-3.5-flash-lite` without `GEMINI_MODELS`, leaving multi-model fallback inactive locally unless `GEMINI_MODELS` is set.

---

## Next Action
Phase 1 PR #1 hardening Waves A–D and Cross-Wave Integration Cleanup (`01-06`) are complete and verified (`229 passed` backend tests, `9 passed` frontend tests, clean lint/typecheck/build). Await developer review before any commit or starting Milestone 2 (M2).
