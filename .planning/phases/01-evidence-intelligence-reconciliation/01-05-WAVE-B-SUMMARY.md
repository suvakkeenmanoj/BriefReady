# Plan 01-05 Wave B Summary — Completeness Intelligence Hardening

**Executed & Verified:** 2026-12-11
**Plan:** `.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-B-PLAN.md` (Wave B only)
**Branch:** `round3-development`
**Commits/Pushes/Deploys:** None (per developer instruction)

---

## Implemented Behaviour

1. **Task B1 — Context-Qualified Railway Hosting Detection (`backend/app/services/completeness.py`)**
   - Added `_RAILWAY_HOSTING_PATTERN` requiring explicit PaaS/hosting/deployment context (`railway.app`, `railway (hosting|cloud|platform|deployment|app hosting)`, `(deploy|host|run) (on|to|with) railway`, `(hosting provider|host|deployment platform|platform) (is|:) railway`) and replaced bare `railway` in both `_CONCRETE_HOSTING_RE` and `_HOSTING_REQ_RE`.
   - Transport/domain phrases (`"railway ticket reservations"`, `"railway services"`) no longer suppress hosting discovery.

2. **Task B2 — Trailing Payment Qualifiers & Deferral Splitting (`backend/app/services/completeness.py`)**
   - Added `(?:yet\s+)?` (and `confirmed`) to `_INDECISION_OR_DEFERRAL_RE` (`not\s+(?:yet\s+)?(?:sure|decided|confirmed|finalized|fixed)`) so `"not yet decided"` / `"not yet sure"` match consistently.
   - Updated `_PAYMENT_DEFERRAL_CLAUSE_SPLIT_RE` to split on sentence/semicolon/newline breaks, trailing-space contrastive conjunctions (`(?:,\s*|\s+)(?:but|however|though|although|while)\s+`, `,\s*yet\s+`), explicit additive deferred `and` clauses, and comma-introduced additive deferred action verbs (`(?:maybe|might|could|(?:we|they|i)\s+(?:may|might|could))\s+(?:add|integrate|include|defer|enable|support|connect)\b`).
   - Preserved `"Accept Razorpay, maybe."`, `"Accept Razorpay, not yet decided."`, `"Accept Razorpay, we might skip it."`, `"Accept UPI, or maybe Razorpay."`, and `"Accept Razorpay for a while, maybe later."` as deferred/uncovered while retaining confirmed coverage on additive subclauses (`"Accept Razorpay, maybe add gift cards later."`).

3. **Task B3 — Concrete, Decision-Level `MISSING` Pruning Decoupled from `is_covered()` (`backend/app/services/completeness.py`)**
   - Retained `dimension.is_covered(original_request, base_requirements, resolved_categories)` at `evaluate_completeness()` strictly for suppressing redundant synthetic `req-gap-<dim>` fallbacks when `CONFIRMED` or `UNCLEAR` items already represent that dimension.
   - Replaced `_covered_dimensions_from_evidence()` with `_confirmed_items_for_dimension()`, `_is_dimension_uncontested_by_unclear()`, `_confirmed_decision_context()`, `_strip_tentative_clauses()`, plural/synonym-aware `MISSING` topic detectors (`_MISSING_DELIVERY_*_TOPIC_RE`, `_MISSING_PAYMENT_*_TOPIC_RE`, `_MISSING_HOSTING_OPS_TOPIC_RE`, `_MISSING_MAINT_OWNERSHIP_TOPIC_RE`), expanded `_INTEGRATION_SUBDECISION_TOKEN_RE`, and `_confirmed_evidence_answers_missing_decision()`.
   - Enforced strictly concrete non-deferred predicates across all dimensions and ensured `UNCLEAR` items and single-facet `CONFIRMED` rules never prune distinct undecided `MISSING` items (e.g., `UNCLEAR` delivery fee or partial zones+charges vs `MISSING` `Courier Partners`; `CONFIRMED` UPI vs `MISSING` refund policy; `CONFIRMED` GDPR vs `MISSING` SSO/MFA; `CONFIRMED` responsive layout vs `MISSING` brand guidelines; `CONFIRMED` DNS records vs `MISSING` hosting provider; `CONFIRMED` WhatsApp + tentative CRM vs `MISSING` email notifications & CRM).

4. **Task B4 — Subfacet-Strict Prompt Matching & Domain-Only Hosting Guard (`backend/app/services/completeness.py`)**
   - Updated `evaluate_completeness()` existing-item matching from `infer_requirement_dimension(existing, resolved_categories) == dimension.id` to `infer_requirement_subfacet(existing, resolved_categories) == dimension.id` while leaving `infer_requirement_dimension()` intact.
   - Added `_is_domain_only_text()` and applied it in `_hosting_covered()` (mirroring `_delivery_covered()`'s `delivery_tracking` guard) so `domain_ownership`-only items never satisfy hosting coverage even when tagged `category="infrastructure_hosting"`.

5. **Task B5 — Regression Tests Added (`backend/tests/test_completeness.py`)**
   - `test_railway_subject_keeps_hosting_gap_while_railway_hosting_satisfies_it`
   - `test_trailing_payment_qualifier_keeps_payment_gap_open` (9 parametrized positive/negative cases)
   - `test_unclear_item_does_not_prune_distinct_missing_requirement_in_same_dimension`
   - `test_order_tracking_and_domain_missing_keep_separate_logistics_and_hosting_questions`
   - `test_l1_pruning_uses_secondary_evidence_items_passages_not_only_primary_quote` (Nitpick `2210-2218` secondary-passage isolation)

---

## Verification Results

- `git diff --check`: exited `0` (clean whitespace/EOF/conflict-marker check).
- `backend\.venv\Scripts\python.exe -m compileall -q backend/app backend/tests`: exited `0`.
- `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_evidence_verifier.py backend/tests/test_schemas.py backend/tests/test_brief_builder.py backend/tests/test_conflict_analyzer.py -v` (Standard Sandbox, Python `3.12.10`): **74 passed in 0.19s** (`0` failures, `0` skipped).
- `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_completeness.py -v` (`BypassSandbox: true`, Python `3.12.10`): **64 passed in 0.70s** (`0` failures, `0` skipped).
- `backend\.venv\Scripts\python.exe -m pytest backend/tests -v` (`BypassSandbox: true`, all 9 backend test suites, Python `3.12.10`): **201 passed in 3.45s** (`0` failures, `0` skipped).

---

## Cross-Wave Note (Wave B → Wave D Boundary)
- Wave A (`evidence_verifier.py`, `test_evidence_verifier.py`), Wave C (`conflict_analyzer.py`, `gemini_client.py`), Wave D (`brief_builder.py`), `analyzer.py`, schemas, and frontend remain untouched.
- `resolved_confirmed_subfacets()` (`completeness.py`) remains subfacet-scoped during Wave B for compatibility; Wave D (`brief_builder.py`) will update `_is_answered_in_confirmed_state()` so sub-decision `MISSING` items preserved by Wave B alongside a `CONFIRMED` sibling also remain un-suppressed in `clarification_questions`.

## Next Step
Prepare and approve the **Wave C (`conflict_analyzer.py`, `gemini_client.py`)** implementation plan before any Wave C code changes.
