# Plan 01-06 Summary — Cross-Wave Integration Cleanup

**Executed & Verified:** 2026-12-12
**Plan:** `.planning/phases/01-evidence-intelligence-reconciliation/01-06-CROSS-WAVE-CLEANUP-PLAN.md`
**Branch:** `round3-development`
**Commits/Pushes/Deploys:** None (per developer instruction)

---

## Implemented Behaviour

1. **Finding 1 (MAJOR) — Capability-Scoped Exclusion Matching (`backend/app/services/evidence_verifier.py`)**
   - Mirrored `brief_builder.py`'s Wave D capability-scoped exclusion matching internally without introducing circular imports:
     - Updated `_SCOPE_CLAUSE_SPLIT_RE` to split compound `, and (it|this|that|these|those|they|which)` and `\band\b` pronoun-auxiliary clauses alongside sentence terminators and contrast delimiters.
     - Added `_SCOPE_TRAILING_CONTEXT_RE`, `_SCOPE_FRAGMENT_SPLIT_RE`, `_SCOPE_WRAPPER_AND_PROPOSAL_WORDS`, `_GENERIC_CAPABILITY_ACTION_HEADS` (`export`, `download`, `integration`, `module`, `system`, `workflow`, `tool`, `service`, `file`, `support`, `sync`, `mode`, `report`), `_SCOPE_PLURAL_NORMALIZE`, `_normalize_scope_capability_tokens()`, and `_clause_targets_positive_capability()`.
   - Hardened `_is_scope_exclusion_applicable_to_text()` via `_has_applicable_scope_pattern()` by removing the raw `OUT_OF_CURRENT_SCOPE_RE.search(...)` early exits on `item_description` and `confirmed_clause_text`, deriving `positive_tokens` from exclusion/future-free clauses, and checking preceding same-passage clauses for Case B pronominal exclusions so `"PDF export might be useful. This feature is not part of the current scope."` never downgrades `"Spreadsheet Export"`.
   - Replaced raw `AND` future-consideration checks inside `verify_requirements()` (`CONFIRMED` branch) with capability-scoped `applicable_out_of_scope or applicable_future_consideration`, preserving `CONFIRMED` `"Spreadsheet Export"` while downgrading `"PDF Export"` and `"Google Analytics (Future Phase)"` to `UNCLEAR`.

2. **Finding 2 (MAJOR) — Subfacet Classification & Distinct `MISSING` Sub-Decision Preservation (`backend/app/services/completeness.py`)**
   - Guarded `_PAYMENT_INTEGRATION_CONTEXT_RE` in `infer_requirement_subfacet()` with `_BUDGET_PRICING_SUBTOPIC_RE` and `_CHECKOUT_PAYMENT_PROVIDER_RE` so `budget`-tagged `"Commercial Payment Terms"` without checkout provider context remains `"budget"` instead of misclassifying as `"payments"`.
   - Replaced cross-dimension/raw `_confirmed_decision_context()` checks inside `_confirmed_evidence_answers_missing_decision()` with `_dimension_confirmed_evidence_text()` and `_strip_non_deferred_confirmed_clauses()` (stripping tentative, undecided, negated, and out-of-scope clauses).
   - Gated the full `budget` and `timeline_constraints` blocks upfront (covering both confirmed-item and `original_request` fallback paths) on `_BUDGET_PRICING_SUBTOPIC_RE` and `_TIMELINE_MILESTONE_SUBTOPIC_RE`, gated `users_roles` upfront on `_ROLE_GRANULAR_PERMISSIONS_RE` vs. `_ROLE_PERMISSION_EVIDENCE_RE` before calling `_users_roles_covered()`, and added `_canonical_payment_providers()` + `_PAYMENT_POLICY_EXTRA_SUBTOPIC_RE` in `payments`.
   - Distinct `MISSING` decisions (`Stripe Integration`, `Refund Window Policy`, `Pricing Structure and Milestone Retainer`, `Release Milestones and Cadence`, `Granular Permissions and RBAC`) now survive `evaluate_completeness()` alongside `CONFIRMED` siblings, while genuinely redundant `MISSING` items continue to prune cleanly.

3. **Finding 3 (MINOR) — Pair-Specific Compatible Budget Constraint Guard (`backend/app/services/conflict_analyzer.py`)**
   - Extended `_extract_budget_interval()` upper-bound `[0.0, amount]` matching to include `(?:never|cannot|do(?:es)?\s+not)\s+exceed` so `"Never exceed $10,000 total budget"` parses cleanly as `("USD", 0.0, 10000.0)`.
   - Extracted `_is_universal_free_shipping_vs_base_fee(quotes)` from duplicated inline checks in `_has_verifiable_opposing_evidence()` and `_is_mutually_exclusive_possible_conflict()`.
   - Fixed `_has_disjoint_candidate_budgets()` via `_budget_intervals_with_indices()` to track `has_comparable_pair` strictly across comparable currencies.
   - Added pair-specific `_are_compatible_non_conflicting_budgets(quotes)` (requiring comparable overlapping budget intervals with **zero** mathematically disjoint pairs, **zero** non-budget polarity clashes, and no timeline/exclusion/shipping conflicts) and enforced it in `_classify_candidate_relationship()` (for `CONTRADICTION` and `POSSIBLE_CONFLICT` candidates) and `_is_mutually_exclusive_possible_conflict()`.
   - Compatible budget constraints with cue words (`"only"`, `"never"`, `"exclusively"`) no longer emit false `POSSIBLE_CONFLICT` items or downgrade `CONFIRMED` requirements, while a mixed 3rd incompatible constraint (`"Another phase budget: minimum $12,000."`) still produces its genuine `CONTRADICTION`.

---

## Regression Tests Added (16 New Test Functions)

- **`backend/tests/test_evidence_verifier.py` (4 added; suite total: 34):**
  - `test_unrelated_pdf_export_exclusion_does_not_downgrade_confirmed_spreadsheet_export`
  - `test_targeted_pdf_export_exclusion_still_downgrades_to_unclear`
  - `test_mixed_spreadsheet_and_pdf_exclusion_splits_cleanly_without_losing_spreadsheet`
  - `test_pronominal_exclusion_following_foreign_capability_does_not_downgrade_unrelated_item`
- **`backend/tests/test_completeness.py` (7 added; suite total: 71):**
  - `test_confirmed_upi_preserves_missing_stripe_integration`
  - `test_confirmed_upi_preserves_missing_refund_window_policy`
  - `test_confirmed_budget_amount_preserves_missing_pricing_structure_and_retainer`
  - `test_confirmed_timeline_preserves_missing_release_milestones_and_cadence`
  - `test_confirmed_roles_preserve_missing_granular_permissions_and_rbac`
  - `test_budget_tagged_commercial_payment_terms_not_classified_as_payments`
  - `test_redundant_missing_decisions_still_pruned_positive_controls`
- **`backend/tests/test_conflict_analyzer.py` (5 added; suite total: 18):**
  - `test_compatible_budget_constraints_with_only_never_exclusively_produce_no_conflict_or_downgrade`
  - `test_mixed_compatible_and_incompatible_budget_constraints_keep_real_conflict`
  - `test_is_mutually_exclusive_possible_conflict_false_for_compatible_budgets_with_cue_words`
  - `test_has_disjoint_candidate_budgets_respects_currency_comparability`
  - `test_incompatible_budget_positive_controls_still_detect_contradiction`

---

## Final Verification Results

- **`git diff --check`** (Standard Sandbox): **Exited 0** (clean whitespace/EOF/conflict markers).
- **`backend\.venv\Scripts\python.exe -m compileall -q app tests`** (Standard Sandbox): **Exited 0**.
- **Focused Regression Suites** (`tests/test_evidence_verifier.py tests/test_completeness.py tests/test_conflict_analyzer.py -v`, `BypassSandbox: true` for Windows asyncio tests): **123 passed in 0.91s** (`0` failures, `0` skipped).
- **Complete Backend Test Suite** (`backend\.venv\Scripts\python.exe -m pytest -v`, `BypassSandbox: true`, all 9 suites, Python `3.12.10`): **229 passed in 3.28s** (`0` failures, `0` skipped).
- **Frontend Verification** (`cd frontend`, Standard Sandbox):
  - `npm run lint`: **Exited 0**.
  - `npx tsc --noEmit`: **Exited 0**.
  - `node --test src/lib/api.test.mjs src/lib/export.test.mjs`: **9 passed in 171.93ms** (`0` failed, `0` skipped).
  - `npm run build`: **Exited 0** (`Compiled successfully in 544ms`, `Finished TypeScript in 1974ms`, `Generating static pages using 5 workers (4/4) in 356ms`).

---

## Scope & Frozen Files Check

- Only the 6 planned backend source/test files plus GSD planning docs (`.planning/STATE.md`, `01-06-CROSS-WAVE-CLEANUP-PLAN.md`, `01-06-CROSS-WAVE-CLEANUP-SUMMARY.md`) were created/modified during Plan `01-06`.
- `backend/app/schemas/`, `backend/app/services/analyzer.py`, `backend/app/services/gemini_client.py`, `backend/app/services/brief_builder.py`, and `frontend/` were left untouched by Plan `01-06`.
