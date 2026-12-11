# Plan 01-02 (M1B) Summary — Evidence-to-Question Reconciliation & Completeness Intelligence (L1)

**Executed:** 2026-12-11
**Plan:** `.planning/phases/01-evidence-intelligence-reconciliation/01-02-PLAN.md` (Wave 2 / M1B only)
**Commits/Pushes/Deploys:** None (per developer instruction)

---

## Implemented Behaviour

1. **Semantic Completeness & Redundant-`MISSING` Pruning (`backend/app/services/completeness.py`)**
   - Updated `_combined_req_text()` to include unique quotes from both `item.evidence_quote` and `item.evidence_items`.
   - Expanded L1 deterministic coverage patterns (`_CONCRETE_BUDGET_RE`, `_BUDGET_REQ_RE`, `_CONCRETE_TIMELINE_RE`, `_TIMELINE_REQ_RE`, `_CONCRETE_PAYMENT_METHOD_RE`, `_PAYMENTS_REQ_RE`, `_CONCRETE_HOSTING_RE`, `_HOSTING_REQ_RE`, `_GUEST_CHECKOUT_RE`, and `_SINGLE_ROLE_INTERNAL_RE`) while preserving strict Round 2 distinctions (bare `"online payments"` remains uncovered while policy-scoped `"online payments only"` / `"must pay online"` is covered; bare `"firebase"` remains uncovered while hosting-specific `"firebase hosting"` / `"deployed on firebase"` is covered; single-role internal app coverage requires explicit `"only"` exclusivity).
   - Scoped payment deferral detection per clause via `_PAYMENT_DEFERRAL_CLAUSE_SPLIT_RE`, `_split_payment_clauses()`, and `_has_non_deferred_concrete_payment()` inside `_payments_covered()`, preventing tentative/deferred phrases (such as `"and maybe ..."`) from erasing concrete payment methods stated in separate clauses.
   - Added `_DOMAIN_HINT_RE`, `_ALL_DIMENSION_IDS`, `infer_requirement_subfacet()`, `infer_requirement_dimension()`, `_covered_dimensions_from_evidence()`, and `resolved_confirmed_subfacets()`, and updated `_should_prune_inapplicable_missing()` and `evaluate_completeness()` to prune redundant Gemini-emitted `MISSING` items already satisfied by verified evidence while protecting unmentioned specific integrations and distinct sub-facets.

2. **Multi-Passage Evidence Awareness, Semantic Question Dedup & Answered-State Suppression (`backend/app/services/brief_builder.py`)**
   - Added `_item_evidence_text()` and `_combined_item_text()`, and updated `_is_explicitly_out_of_current_scope()` and `is_deliverable_eligible()` to evaluate all passages across `evidence_quote` and `evidence_items`.
   - Updated `build_clarification_questions()` while strictly preserving its 2-tuple return signature `tuple[list[ClarificationQuestion], list[str]]` (adding optional `category_by_id: Mapping[str, str] | None = None`):
     - Added `_STOPWORDS`, `_TOKEN_STEM_MAP`, `_SUBFACET_INTENT_TOKENS`, `_question_content_tokens()`, `_is_semantically_duplicate_question()`, and `_is_answered_in_confirmed_state()`.
     - Deduplicates semantically overlapping clarification questions across both candidate-derived and completeness fallback loops.
     - Suppresses questions for `MISSING`/`UNSUPPORTED` targets already answered in `resolved_confirmed_subfacets()` without suppressing distinct sub-facets or `UNCLEAR(VERIFIED)` clauses requiring human clarification.
   - Updated `build_analysis_response()` to pass `category_by_id=verification.category_by_id` to `build_clarification_questions()`.

3. **Tests Added (`backend/tests/test_completeness.py`, `backend/tests/test_brief_builder.py`)**
   - Added 3 L1 completeness tests:
     - `test_l1_semantic_coverage_for_exclusive_online_payments_timelines_budgets_hosts_and_single_role`
     - `test_l1_clause_scoped_payment_deferral_preserves_concrete_payment_clauses`
     - `test_l1_prunes_redundant_gemini_missing_items_without_dropping_real_gaps_or_subfacets`
   - Added 3 L1 brief builder tests:
     - `test_evidence_items_exclusions_and_out_of_scope_respected_across_passages`
     - `test_l1_semantic_question_deduplication_across_candidates_and_suggestions`
     - `test_l1_suppresses_questions_already_answered_by_confirmed_subfacet_while_keeping_distinct_facets`

---

## Verification Results

- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_brief_builder.py tests/test_schemas.py tests/test_evidence_verifier.py -v` (Standard Sandbox): **62 passed** (0 failures, 0 skipped).
- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_completeness.py -v` (`BypassSandbox: true` for Starlette/async event loop compatibility on Windows): **51 passed** (0 failures, 0 skipped).
- `cd backend; .\.venv\Scripts\python.exe -m pytest -v` (`BypassSandbox: true`, all 8 backend test suites): **174 passed** (0 failures, 0 skipped).

---

## Next Step
Waiting for developer confirmation before proceeding to **Wave 3 / M1C (`01-03-PLAN.md` — Conditional conflict intelligence)**.
