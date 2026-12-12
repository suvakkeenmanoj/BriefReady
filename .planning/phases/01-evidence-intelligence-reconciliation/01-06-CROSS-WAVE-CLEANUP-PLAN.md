---
phase: 01-evidence-intelligence-reconciliation
plan: 06
type: execute
wave: 1
depends_on:
  - 01-05
files_modified:
  - backend/app/services/evidence_verifier.py
  - backend/tests/test_evidence_verifier.py
  - backend/app/services/completeness.py
  - backend/tests/test_completeness.py
  - backend/app/services/conflict_analyzer.py
  - backend/tests/test_conflict_analyzer.py
autonomous: true
requirements:
  - R2-02
  - L1
  - L3
  - I1-01
  - I1-02
  - I1-03
  - I1-04
  - I1-05
must_haves:
  truths:
    - "Unrelated future-phase scope exclusions (e.g., PDF export out of scope) never downgrade or misclassify a confirmed distinct capability (e.g., Spreadsheet Export) even when sharing generic heads like export, integration, module, or support."
    - "Legitimate capability-specific scope exclusions and future-phase requirements (e.g., Google Analytics Future Phase, or PDF export excluded when target is PDF export) still downgrade to UNCLEAR while preserving Wave A multi-passage evidence verification."
    - "Distinct MISSING decisions (Stripe Integration, Refund Window Policy, Pricing Structure and Milestone Retainer, Release Milestones and Cadence, Granular Permissions and RBAC) survive evaluate_completeness() even when a sibling sub-decision is CONFIRMED."
    - "Budget-tagged Commercial Payment Terms classify into the budget subfacet rather than payments when no checkout payment provider context is present."
    - "Legitimate redundant MISSING items already answered by confirmed evidence in that dimension are still pruned without introducing duplicate clarification questions."
    - "Compatible budget constraints containing tension cues such as only, never, or exclusively (e.g., Total budget cap $10,000 + Phase 1 budget $8,000 only, or Never exceed $10,000 + $8,000 exclusively) never emit false POSSIBLE_CONFLICT findings or downgrade CONFIRMED requirements."
  artifacts:
    - path: "backend/app/services/evidence_verifier.py"
      provides: "Capability-scoped exclusion matching aligned with brief_builder.py semantics and scoped future-phase/out-of-scope downgrade guard"
    - path: "backend/tests/test_evidence_verifier.py"
      provides: "Regression tests for unrelated PDF export exclusion vs confirmed Spreadsheet Export alongside preserved legitimate exclusions"
    - path: "backend/app/services/completeness.py"
      provides: "Subfacet guard for budget-tagged Commercial Payment Terms and dimension-scoped distinct MISSING sub-decision preservation across payments, budget, timeline_constraints, and users_roles"
    - path: "backend/tests/test_completeness.py"
      provides: "Regression tests for all 6 Finding 2 sub-decision and classification scenarios plus redundant MISSING pruning positive controls"
    - path: "backend/app/services/conflict_analyzer.py"
      provides: "Never-exceed upper-bound interval parsing, currency-comparable compatible-budget helper, and guard preventing false POSSIBLE_CONFLICT emissions and CONFIRMED downgrades on cue words"
    - path: "backend/tests/test_conflict_analyzer.py"
      provides: "Regression tests for compatible budget constraints with only/never/exclusively, _is_mutually_exclusive_possible_conflict guard, and cross-currency safety"
  key_links:
    - from: "backend/app/services/evidence_verifier.py"
      to: "backend/app/services/brief_builder.py"
      via: "Mirrored self-contained capability-scoped exclusion matching (no import back to brief_builder.py, avoiding circular import since brief_builder.py imports evidence_verifier.py)"
      pattern: "_is_scope_exclusion_applicable_to_text"
    - from: "backend/app/services/completeness.py"
      to: "backend/app/services/brief_builder.py"
      via: "Aligned decision-level sub-topic and canonical payment provider semantics so completeness.py does not prune distinct MISSING items needed downstream by brief_builder.py"
      pattern: "_confirmed_evidence_answers_missing_decision"
    - from: "backend/app/services/conflict_analyzer.py"
      to: "backend/app/services/evidence_verifier.py"
      via: "Conflict resolution guarantees compatible budget sentences remain RESOLVED with zero false POSSIBLE_CONFLICT or CONFIRMED downgrades"
      pattern: "_are_compatible_non_conflicting_budgets"
---

# Plan 01-06: Cross-Wave Integration Cleanup Plan

**Goal:** Resolve the two cross-wave Major defects and one Minor defect identified during the Final Integrated Code Audit of Waves A-D while strictly preserving Round 2 behavior, API contracts, schemas, and all Wave A-D guarantees.

**Execution Scope:**
- Modify ONLY:
  - `backend/app/services/evidence_verifier.py`
  - `backend/tests/test_evidence_verifier.py`
  - `backend/app/services/completeness.py`
  - `backend/tests/test_completeness.py`
  - `backend/app/services/conflict_analyzer.py`
  - `backend/tests/test_conflict_analyzer.py`
- MUST NOT modify:
  - `backend/app/schemas/` (all schema files)
  - `backend/app/services/analyzer.py`
  - `backend/app/services/gemini_client.py`
  - `backend/app/services/brief_builder.py`
  - `frontend/` (all frontend files)

**Cross-Wave Integration Architecture:**
- **Finding 1 alignment without circularity:** `brief_builder.py` already imports from `evidence_verifier.py` (and `completeness.py` imports `OUT_OF_CURRENT_SCOPE_RE` from `evidence_verifier.py`). Therefore `evidence_verifier.py` must mirror `brief_builder.py`'s Wave D capability-scoped exclusion logic internally rather than importing from `brief_builder.py`, preserving a clean DAG (`evidence_verifier -> completeness -> conflict_analyzer -> brief_builder`). Keeping both modules aligned eliminates the discrepancy where `brief_builder.py` preserved `Spreadsheet Export` as a deliverable while `evidence_verifier.py` risked downgrading it to `UNCLEAR` upstream.
- **Finding 2 alignment without premature suppression:** `completeness.py` runs before `brief_builder.py` and prunes `MISSING` items via `_confirmed_evidence_answers_missing_decision()`. Wave D added sub-decision preservation in `brief_builder.py`, which was ineffective whenever `completeness.py` pruned those `MISSING` items earlier in the pipeline. Aligning `completeness.py` (`infer_requirement_subfacet` + `_confirmed_evidence_answers_missing_decision`) guarantees distinct `MISSING` decisions survive into `brief_builder.py` without modifying `brief_builder.py`.
- **Finding 3 alignment with Wave A & Wave C:** `conflict_analyzer.py` runs after evidence verification and guards both Gemini-proposed conflicts and `CONFIRMED` requirement status during post-classification reconciliation. Handling `"never exceed"` upper-bound intervals and guarding comparable compatible budget pairs before `_WEAK_TENSION_CUE_RE` and `_has_asymmetric_polarity_opposition` prevents cue words (`only`, `never`, `exclusively`) from generating spurious `POSSIBLE_CONFLICT` items or downgrading `CONFIRMED` budget requirements.

---

## Task 1 — Finding 1 (MAJOR): Capability-Scoped Exclusion Matching in `evidence_verifier.py`

**Files:**
- `backend/app/services/evidence_verifier.py`
- `backend/tests/test_evidence_verifier.py`

**Observed Root Cause:**
1. `_SCOPE_CLAUSE_SPLIT_RE` splits only on `[.;!\n]+` and `\s+(?:but|however|though|although|while)\s+`, leaving comma-preceded contrast clauses and compound `, and (?:it|this|that|these|those|they|which)\b` / `\band\b` pronoun+auxiliary clauses unsplit.
2. `_GENERIC_SCOPE_SUBJECT_TOKENS` and `_normalize_subject_tokens()` do not separate wrapper/proposal/temporal/subject-filler words from generic capability action heads (`export`, `download`, `integration`, `module`, `system`, `workflow`, `tool`, `service`, `file`, `support`, `sync`, `mode`, `report`), do not strip trailing `for ...` context, do not apply a conservative plural normalization mapping, and do not split conjunction fragments before comparing capability tokens.
3. `_is_scope_exclusion_clause_applicable()` checks any single-token overlap (`bool(subject_tokens & target_tokens)`), causing `"PDF export is not part of the current scope"` (`subject_tokens={"pdf", "export"}`) to match `"Spreadsheet Export"` (`target_tokens={"spreadsheet", "export"}`) via the generic action head `"export"`.
4. `_is_scope_exclusion_applicable_to_text()` currently short-circuits immediately (`return True`) on raw `OUT_OF_CURRENT_SCOPE_RE.search(item_description)` and `OUT_OF_CURRENT_SCOPE_RE.search(confirmed_clause_text)` without checking capability-scoped applicability, AND computes `target_tokens` from `f"{item_title} {item_description} {confirmed_clause_text}"` without filtering out exclusion-containing clauses/passages. Case B pronominal/empty-subject exclusion clauses (`"This feature is not part of the current scope."`) also unconditionally return `True` even if the preceding clause in the same passage names a foreign capability.
5. In `verify_requirements()` (`proposed_status == CONFIRMED`), the branch `elif OUT_OF_CURRENT_SCOPE_RE.search(...) and _FUTURE_CONSIDERATION_RE.search(...)` triggers on raw concatenated `title + description + quotes` without verifying capability-scoped applicability, and allows a foreign future-phase passage (`"PDF export in a future phase"`) to affect an unrelated `CONFIRMED` item while also needing clean independent handling when either an applicable future-phase clause (`"Google Analytics (Future Phase)"`) or an applicable out-of-scope clause (`"PDF export is not part of the current scope."`) applies to the target requirement.

**Exact Implementation Changes in `backend/app/services/evidence_verifier.py`:**
1. Mirror `brief_builder.py`'s Wave D capability-scoped exclusion normalization internally in `evidence_verifier.py` (no cross-import from `brief_builder.py`):
   - Update `_SCOPE_CLAUSE_SPLIT_RE` to split on sentence delimiters `[.;!\n]+`, optional comma contrast delimiters `(?:\s*,\s*|\s+)\b(?:but|however|though|although|while)\b\s+`, `,\s*\band\b\s+(?=(?:it|this|that|these|those|they|which)\b)`, and `\s+\band\b\s+(?=(?:it|this|that|these|those|they|which)\s+(?:is|are|will|can|may|might|could|should|would|does|do)\b)`.
   - Define `_SCOPE_TRAILING_CONTEXT_RE`, `_SCOPE_FRAGMENT_SPLIT_RE`, `_SCOPE_WRAPPER_AND_PROPOSAL_WORDS`, `_GENERIC_CAPABILITY_ACTION_HEADS` (`export`, `download`, `integration`, `module`, `system`, `workflow`, `tool`, `service`, `file`, `support`, `sync`, `mode`, `report`), and `_SCOPE_PLURAL_NORMALIZE` (`dict[str, str]` mapping), alongside `_GENERIC_SCOPE_SUBJECT_TOKENS`.
   - Implement `_normalize_scope_capability_tokens(text: str) -> set[str]` and `_clause_targets_positive_capability(clause_prefix: str, positive_tokens: set[str]) -> bool` matching `brief_builder.py` semantics:
     - **Case A (explicit named capability in exclusion prefix / pre-marker slice):** strip trailing `for ...` context, split conjunction fragments (`and`/`or`/`/`), strip wrapper/proposal/pronoun/auxiliary tokens, separate `specific_frag = frag_tokens - _GENERIC_CAPABILITY_ACTION_HEADS`, require `specific_frag <= target_tokens` when `specific_frag` is non-empty (or `frag_tokens <= target_tokens` only when `frag_tokens` consists purely of action heads), and return `False` when `"PDF export"` shares only `"export"` with `"Spreadsheet Export"`.
     - **Case B (anaphoric/pronoun or empty subject in exclusion clause, e.g. `"This feature is not part of the current scope."`):** inspect preceding clause(s) within the same passage; if a preceding clause names specific non-target capability tokens absent from `target_tokens`, return `False`; if a preceding clause targets `target_tokens` or no preceding clause names a foreign capability, return `True`.
2. Harden `_is_scope_exclusion_applicable_to_text(...)`:
   - **Remove** the raw `if OUT_OF_CURRENT_SCOPE_RE.search(item_description): return True` and `if OUT_OF_CURRENT_SCOPE_RE.search(confirmed_clause_text): return True` early exits!
   - Build `target_tokens` strictly from exclusion-free clauses of `item_title`, `item_description`, `confirmed_clause_text`, and `passages` (excluding any clause matching `OUT_OF_CURRENT_SCOPE_RE` or `_FUTURE_CONSIDERATION_RE` unless every candidate clause is an exclusion/future clause — in which case fall back to `_normalize_scope_capability_tokens(item_title)` so standalone excluded/future items like `"Google Analytics (Future Phase)"` or `"PDF Export"` retain target tokens).
   - Scan clauses per source text (`item_description`, `confirmed_clause_text`, and each string in `passages`) in order, passing preceding clauses of that same string into Case B pronoun/empty-subject evaluation.
   - Return `True` if any clause matching `OUT_OF_CURRENT_SCOPE_RE` (or scoped exclusion pattern passed to helper) targets `target_tokens`.
   - Keep existing `_split_mixed_unclear_item()`, `_split_mixed_domain_hosting_item()`, and `_is_scope_exclusion_applicable_to_item()` public/internal contracts intact.
3. Update `verify_requirements()` (`proposed_status == CONFIRMED` out-of-scope / future-phase guard):
   - Replace the raw `OUT_OF_CURRENT_SCOPE_RE.search(...) and _FUTURE_CONSIDERATION_RE.search(...)` branch with capability-scoped checks over candidate `title`, `description`, and `verified_evidence_items`:
     - `applicable_out_of_scope = _is_scope_exclusion_applicable_to_text(candidate.title, candidate.description, verified_quotes)`
     - `applicable_future_consideration`: true when `candidate.title` or `candidate.description` expresses future consideration for the item OR when a clause containing `_FUTURE_CONSIDERATION_RE` in `verified_quotes` targets the candidate's `target_tokens` via `_clause_targets_positive_capability` / Case B preceding-clause inspection (not merely any unrelated `"PDF export in a future phase"` sentence occurring in a multi-sentence verified quote).
     - Use `applicable_out_of_scope or applicable_future_consideration` (with targeted `evidence_note` wording matching whether future consideration, out-of-scope exclusion, or both applied) so BOTH `"Google Analytics (Future Phase)"` (future consideration only) AND targeted `"PDF export is not part of the current scope."` (out-of-scope only) downgrade to `UNCLEAR`, while `"Spreadsheet Export"` stays `CONFIRMED` when `"PDF export"` is future-phase or out-of-scope.

**Regression Tests to Add in `backend/tests/test_evidence_verifier.py`:**
1. `test_unrelated_pdf_export_exclusion_does_not_downgrade_confirmed_spreadsheet_export`:
   - Request containing `"Users must be able to run Spreadsheet Export for monthly accounting. We may add PDF export in a future phase, and it is not part of the current scope."`
   - Candidate `"Spreadsheet Export"` (`proposed_status=CONFIRMED`) with verified spreadsheet evidence (including multi-sentence or co-located quote variant referencing PDF export as future/out-of-scope) remains `CONFIRMED` and is NOT downgraded to `UNCLEAR`.
2. `test_targeted_pdf_export_exclusion_still_downgrades_to_unclear`:
   - Same request with candidate `"PDF Export"` (`proposed_status=CONFIRMED`) IS downgraded to `UNCLEAR`.
3. `test_mixed_spreadsheet_and_pdf_exclusion_splits_cleanly_without_losing_spreadsheet`:
   - Mixed item mentioning `"Spreadsheet export"` + `"PDF export is not part of the current scope."` preserves `"Spreadsheet export"` capability cleanly without misclassifying it due to shared `"export"` action head.
4. `test_pronominal_exclusion_following_foreign_capability_does_not_downgrade_unrelated_item`:
   - Passage `"PDF export might be useful. This feature is not part of the current scope."` checked against `"Spreadsheet Export"` returns `False` from `_is_scope_exclusion_applicable_to_text` and preserves `CONFIRMED` in `verify_requirements`.
5. Positive control: verify existing `Google Analytics (Future Phase)` and existing `Browser Support and UI` / `Domain and Hosting` mixed-item tests pass unchanged.

**Acceptance Criteria:**
- `_is_scope_exclusion_applicable_to_text("Spreadsheet Export", "Generate spreadsheet export", ["PDF export is not part of the current scope."])` returns `False`.
- `_is_scope_exclusion_applicable_to_text("PDF Export", "Generate PDF export", ["PDF export is not part of the current scope."])` returns `True`.
- `verify_requirements` preserves `CONFIRMED` on `"Spreadsheet Export"` when `"PDF export"` is excluded or deferred in the request, while keeping `UNCLEAR` on `"PDF Export"` and `"Google Analytics (Future Phase)"`.
- Circular imports are zero (`evidence_verifier.py` never imports `brief_builder.py`).

---

## Task 2 — Finding 2 (MAJOR): Subfacet & Distinct `MISSING` Sub-Decision Preservation in `completeness.py`

**Files:**
- `backend/app/services/completeness.py`
- `backend/tests/test_completeness.py`

**Observed Root Cause:**
1. `infer_requirement_subfacet()` executes `if _PAYMENT_INTEGRATION_CONTEXT_RE.search(text) and not has_non_payment_integration: return "payments"` BEFORE inspecting `cat == "budget"` (`cat in _ALL_DIMENSION_IDS`), causing budget-tagged items such as `"Commercial Payment Terms"` (which contain `"payment"` without checkout gateways/methods) to misclassify into `"payments"`.
2. `_confirmed_evidence_answers_missing_decision()` over-prunes distinct `MISSING` sub-decisions across BOTH its confirmed-item branch AND its `original_request` fallback branch, and uses `confirmed_ctx = _confirmed_decision_context(...)` which pulls all `CONFIRMED` items across unrelated dimensions plus raw `original_request` prose:
   - `budget`: `if has_confirmed_budget: return True` AND the `original_request` fallback branch (`return any(...)`) prune `MISSING` `"Pricing Structure and Milestone Retainer"` solely because a total budget cap (`"$10,000"`) is confirmed.
   - `timeline_constraints`: `if has_confirmed_timeline: return True` AND the `original_request` fallback branch (`return any(...)`) prune `MISSING` `"Release Milestones and Cadence"` solely because a target launch window (`"6 weeks"`) is confirmed.
   - `users_roles`: returns `_users_roles_covered(...)` directly for every `users_roles` missing decision, pruning `MISSING` `"Granular Permissions and RBAC"` once coarse roles (e.g., `"Admin dashboard and customer accounts"`) satisfy `_users_roles_covered`.
   - `payments`: checks only 4 coarse topic regexes against cross-dimension/raw `confirmed_ctx` (`_MISSING_PAYMENT_REFUND_TOPIC_RE`, `_MISSING_PAYMENT_TAX_TOPIC_RE`, `_MISSING_PAYMENT_BILLING_TOPIC_RE`, `_MISSING_PAYMENT_CURRENCY_TOPIC_RE`) and returns `True` for all other `payments` `MISSING` items once `_has_non_deferred_concrete_payment` is true. Consequently, `CONFIRMED` `"Accept UPI"` prunes `MISSING` `"Stripe Integration"` (even when `"We might add Stripe later"` is tentative/deferred or unconfirmed), while `"Refund Window Policy"` must be verified against dimension-scoped confirmed payment evidence (never leaked or negated prose).

**Exact Implementation Changes in `backend/app/services/completeness.py`:**
1. **Fix `infer_requirement_subfacet()` for budget commercial/payment terms:**
   - Define `_BUDGET_PRICING_SUBTOPIC_RE` matching commercial/pricing structure terms AND milestone payment splits: `pricing\s+(?:structure|model|tiers?)`, `commercial\s+payment\s+terms?`, `milestone\s+(?:retainer|payments?|payment\s+terms?)`, `retainer`, `invoicing\s+schedule`, `fee\s+structure`, `deposit`, `\badvance\b`, `on\s+delivery`, `payment\s+split`, `payment\s+schedule`, `billing\s+schedule`, `payment\s+terms?`.
   - Define `_CHECKOUT_PAYMENT_PROVIDER_RE` matching checkout payment providers/methods (`upi`, `stripe`, `razorpay`, `paypal`, `payu`, `cashfree`, `phonepe`, `paytm`, `cod`, `cash\s+on\s+delivery`, `credit\s+card`, `debit\s+card`, `cards?`, `net\s*banking`, `wallets?`, `checkout\s+gateway`, `payment\s+gateway`).
   - Guard `_PAYMENT_INTEGRATION_CONTEXT_RE` in `infer_requirement_subfacet()` so that when `cat == "budget"` and `_BUDGET_PRICING_SUBTOPIC_RE.search(text)` matches WITHOUT `_CHECKOUT_PAYMENT_PROVIDER_RE.search(text)`, `infer_requirement_subfacet()` keeps `"budget"` instead of returning `"payments"`.
2. **Eliminate cross-dimension & raw-indecision leakage in `_confirmed_evidence_answers_missing_decision()`:**
   - Build a helper `_dimension_confirmed_evidence_text(dim_id, requirements, resolved_categories, original_request)` that combines ONLY:
     - `CONFIRMED` requirement texts classified in `dim_id` (plus non-deferred clauses thereof), AND
     - When `uncontested` and `_confirmed_items_for_dimension(dim_id, requirements, resolved_categories)` is empty (preserving fallback behavior when requests omit separate extracted `CONFIRMED` items), non-deferred, non-negated/non-indecision clauses of `original_request` (`_strip_deferred_clauses` + excluding clauses matching `_INDECISION_OR_DEFERRAL_RE` or `"undecided"`/`"tbd"`/`"not mentioned"`).
   - Never check raw cross-dimension `_confirmed_decision_context()` for budget pricing, timeline milestones, payment policies, or RBAC permissions.
3. **Add upfront sub-decision guards inside `_confirmed_evidence_answers_missing_decision()` (covering BOTH confirmed-item and fallback paths):**
   - **`budget`:** Gate the entire `if inferred_dim == "budget":` block upfront: if `_BUDGET_PRICING_SUBTOPIC_RE.search(item_text)` is True, return `True` ONLY when `_BUDGET_PRICING_SUBTOPIC_RE.search(budget_confirmed_text)` is ALSO True; otherwise immediately return `False` (preventing fallback `return any(...)` from pruning `"Pricing Structure and Milestone Retainer"` when only `"$10,000"` budget cap is confirmed, while still pruning when `"50% advance and 50% on delivery"` is confirmed).
   - **`timeline_constraints`:** Define `_TIMELINE_MILESTONE_SUBTOPIC_RE` (`milestones?|release\s+cadence|phase\s+breakdown|sprint\s+(?:plan|cadence|schedule)|delivery\s+(?:phases?|schedule|cadence)|uat\s+(?:window|phase|handoff)`). Gate the entire `if inferred_dim == "timeline_constraints":` block upfront: if `_TIMELINE_MILESTONE_SUBTOPIC_RE.search(item_text)` is True, return `True` ONLY when `_TIMELINE_MILESTONE_SUBTOPIC_RE.search(timeline_confirmed_text)` is ALSO True; otherwise immediately return `False` (so `CONFIRMED` `"Launch within 6 weeks"` preserves `MISSING` `"Release Milestones and Cadence"`).
   - **`users_roles`:** Define `_ROLE_GRANULAR_PERMISSIONS_RE` (`granular\s+permissions?|rbac|role[- ]based\s+access(?:\s+control)?|permission\s+matrix|access\s+control\s+(?:matrix|rules?)|approval\s+hierarch(?:y|ies)|(?:view|edit|delete|create)\s+permissions?`) and `_ROLE_PERMISSION_EVIDENCE_RE` (confirmed evidence explicitly specifying RBAC/granular permissions/matrix/hierarchies/action-level access rules). Gate `if inferred_dim == "users_roles":` upfront: if `_ROLE_GRANULAR_PERMISSIONS_RE.search(item_text)` is True, check `_ROLE_PERMISSION_EVIDENCE_RE.search(roles_confirmed_text)`; if not present, immediately return `False` BEFORE calling `_users_roles_covered(...)`.
   - **`payments`:** Add canonical payment provider extraction `_canonical_payment_providers(text: str) -> set[str]` inside `completeness.py` (normalizing `upi`, `stripe`, `razorpay`, `paypal`, `payu`, `cashfree`, `cod`, `card`, `netbanking`, `wallet`):
     - Build `non_deferred_payment_text` from `confirmed_payment_items` (falling back to stripped non-deferred `original_request` clauses when `confirmed_payment_items` is empty, preserving Wave B behavior).
     - Extract `confirmed_providers = _canonical_payment_providers(non_deferred_payment_text)` and `missing_providers = _canonical_payment_providers(item_text)`.
     - If `missing_providers` is non-empty, return `True` ONLY when `missing_providers <= confirmed_providers` (so `CONFIRMED` `"Accept UPI"` preserves `MISSING` `"Stripe Integration"`, including when `"We might add Stripe later"` is present, while pruning redundant `MISSING` `"UPI Support"`).
     - Check policy subtopics (`_MISSING_PAYMENT_REFUND_TOPIC_RE`, `_MISSING_PAYMENT_TAX_TOPIC_RE`, `_MISSING_PAYMENT_BILLING_TOPIC_RE`, `_MISSING_PAYMENT_CURRENCY_TOPIC_RE`, ensuring refund/cancellation/chargeback/payout/settlement/refund window policy terms match cleanly) strictly against `payment_confirmed_text` (dimension-scoped & non-negated/non-indecision), NOT cross-dimension `confirmed_ctx`. Thus `CONFIRMED` `"Accept UPI"` preserves `MISSING` `"Refund Window Policy"`.
     - Preserve pruning for redundant broad payment questions (`"Payment Gateway or Checkout Support"` / `"Payment Method Selection"` when `missing_providers` is empty, no policy subtopic regex matches, and `_has_non_deferred_concrete_payment` is true).

**Regression Tests to Add in `backend/tests/test_completeness.py`:**
1. `test_confirmed_upi_preserves_missing_stripe_integration`:
   - `CONFIRMED` `"Accept UPI"` (both standalone and with `"We might add Stripe later."`) + `MISSING` `"Stripe Integration"` -> `Stripe Integration` survives `evaluate_completeness()`.
2. `test_confirmed_upi_preserves_missing_refund_window_policy`:
   - `CONFIRMED` `"Accept UPI"` + `MISSING` `"Refund Window Policy"` -> `Refund Window Policy` survives `evaluate_completeness()`.
3. `test_confirmed_budget_amount_preserves_missing_pricing_structure_and_retainer`:
   - `CONFIRMED` `"Budget is $10,000"` (plus `original_request`-only budget `"Budget is $10,000"` without confirmed item fallback test) + `MISSING` `"Pricing Structure and Milestone Retainer"` -> survives `evaluate_completeness()`.
4. `test_confirmed_timeline_preserves_missing_release_milestones_and_cadence`:
   - `CONFIRMED` `"Launch within 6 weeks"` (plus `original_request`-only timeline fallback test) + `MISSING` `"Release Milestones and Cadence"` -> survives `evaluate_completeness()`.
5. `test_confirmed_roles_preserve_missing_granular_permissions_and_rbac`:
   - Both `"Admin dashboard and customer accounts"` (where `_users_roles_covered()` returns `True`) AND explicit confirmed role `RequirementItem`s + `MISSING` `"Granular Permissions and RBAC"` -> `Granular Permissions and RBAC` survives `evaluate_completeness()`.
6. `test_budget_tagged_commercial_payment_terms_not_classified_as_payments`:
   - Requirement/missing item tagged `category="budget"` with title `"Commercial Payment Terms"` classifies as `"budget"` in `infer_requirement_subfacet()` and is preserved under `budget` in `evaluate_completeness()`.
7. `test_redundant_missing_decisions_still_pruned_positive_controls`:
   - `CONFIRMED` `"Accept UPI"` prunes redundant `MISSING` `"UPI Support"` and redundant generic `MISSING` `"Payment Methods"`.
   - `CONFIRMED` `"Budget is $10,000"` prunes redundant `MISSING` `"Project Budget"`.
   - `CONFIRMED` `"Launch within 6 weeks"` prunes redundant `MISSING` `"Launch Timeline"`.
   - `CONFIRMED` `"Budget is $10,000 with 50% advance and 50% on delivery"` prunes redundant `MISSING` `"Pricing Structure and Milestone Retainer"`.

**Acceptance Criteria:**
- All 6 Finding 2 `MISSING` preservation & classification scenarios pass across both confirmed-item and fallback paths without altering `brief_builder.py`, `analyzer.py`, or `schemas/`.
- All existing Wave B and Round 2 `test_completeness.py` tests remain passing without weakening assertions.

---

## Task 3 — Finding 3 (MINOR): Compatible Budget Constraint Guard in `conflict_analyzer.py`

**Files:**
- `backend/app/services/conflict_analyzer.py`
- `backend/tests/test_conflict_analyzer.py`

**Observed Root Cause:**
1. `_extract_budget_interval()` (`conflict_analyzer.py`) currently matches `\b(?:up\s+to|maximum|max|under|below|not\s+exceed|at\s+most|no\s+more\s+than|cap(?:ped\s+at)?|ceiling)\b` for upper-bound `[0.0, amount]` intervals, omitting `"never exceed"` (as well as `"cannot exceed"` / `"do(?:es)? not exceed"`). Consequently `"Never exceed $10,000 total budget."` parses as exact `[10000.0, 10000.0]` instead of `[0.0, 10000.0]` and collides deterministically against `"Phase 1 budget is $8,000 exclusively."`.
2. `_has_disjoint_candidate_budgets(quotes)` returns `tuple[bool, bool]` (`(has_comparable_pair, has_disjoint_pair)`), yet currently returns `len(parsed) >= 2` as `has_comparable` even when extracted budget intervals have different non-`GENERIC` currencies (e.g., USD vs INR).
3. In `_classify_candidate_relationship()`:
   - Under `proposed == ConflictRelationship.CONTRADICTION`, compatible overlapping budget quotes containing `"only"`, `"never"`, or `"exclusively"` skip timeline compatibility checks and fall into `if _WEAK_TENSION_CUE_RE.search(combined):`, emitting a false `POSSIBLE_CONFLICT` (`NEEDS_REVIEW`).
   - Under `proposed == ConflictRelationship.POSSIBLE_CONFLICT`, the final `return proposed, ConflictResolutionStatus.NEEDS_REVIEW, candidate.explanation` lets compatible budget pairs emit false `POSSIBLE_CONFLICT` items.
4. In `_is_mutually_exclusive_possible_conflict(conflict)`:
   - When `disjoint_budgets` is `False` (compatible budget constraints), execution falls through to `return _has_asymmetric_polarity_opposition(quotes)`, treating `"only"`/`"never"`/`"exclusively"` as asymmetric polarity opposition and downgrading `CONFIRMED` budget requirements to `UNCLEAR`.

**Exact Implementation Changes in `backend/app/services/conflict_analyzer.py`:**
1. Update `_extract_budget_interval()` upper-bound `[0.0, amount]` regex pattern to include `(?:never|cannot|do(?:es)?\s+not)\s+exceed` alongside `not\s+exceed` so `"Never exceed $10,000 total budget"` parses cleanly as `("USD", 0.0, 10000.0)`.
2. Extract `_is_universal_free_shipping_vs_base_fee(quotes: Sequence[str]) -> bool` wrapping the universal-free-shipping vs base-shipping-fee opposition check currently duplicated inline in `_has_verifiable_opposing_evidence()` and `_is_mutually_exclusive_possible_conflict()` (using `_FREE_SHIPPING_RE`, `_UNIVERSAL_QUANTIFIER_RE`, `_SCOPED_CONDITION_RE`, and `_is_base_shipping_fee_quote`), and reuse `_is_universal_free_shipping_vs_base_fee(quotes)` across `_has_verifiable_opposing_evidence()`, `_is_mutually_exclusive_possible_conflict()`, and the new budget compatibility helper.
3. Fix `_has_disjoint_candidate_budgets(quotes)` to track `has_comparable_pair = False`: set `has_comparable_pair = True` only inside the comparable-currency branch (`cur_a == cur_b or cur_a == "GENERIC" or cur_b == "GENERIC"`), returning `(has_comparable_pair, False)` when all comparable pairs overlap, or `(False, False)` when no comparable currency pair exists.
4. Add `_are_compatible_non_conflicting_budgets(quotes: Sequence[str]) -> bool`:
   - Calls `_has_disjoint_candidate_budgets(quotes)` -> requires `has_comparable_budgets and not disjoint_budgets`.
   - Safeguards genuine conflicts: returns `False` if `_is_explicit_exclusion_inclusion_pair(quotes)` is True, if `_evaluate_candidate_timelines(quotes)` reports `is_incompatible`, or if `_is_universal_free_shipping_vs_base_fee(quotes)` is True.
   - Verify `"Phase 1 budget is $8,000 only."` vs `"Total budget cap is $10,000."` does not match `_is_explicit_exclusion_inclusion_pair` (`only` is not an exclusion-vs-inclusion pair).
5. Apply `_are_compatible_non_conflicting_budgets(quotes)` in `_classify_candidate_relationship()`:
   - When `proposed in {ConflictRelationship.CONTRADICTION, ConflictRelationship.POSSIBLE_CONFLICT}` and `_are_compatible_non_conflicting_budgets(quotes)` is True -> return `(None, ConflictResolutionStatus.RESOLVED, candidate.explanation)`.
   - Preserve genuine disjoint budget conflicts and non-budget `POSSIBLE_CONFLICT` items.
6. Apply `_are_compatible_non_conflicting_budgets(quotes)` in `_is_mutually_exclusive_possible_conflict(conflict)`:
   - Return `False` when `_are_compatible_non_conflicting_budgets(quotes)` is True BEFORE calling `_has_asymmetric_polarity_opposition(quotes)` so compatible budget constraints with `"only"`/`"never"`/`"exclusively"` never downgrade `CONFIRMED` requirements.

**Regression Tests to Add in `backend/tests/test_conflict_analyzer.py`:**
1. `test_compatible_budget_constraints_with_only_never_exclusively_produce_no_conflict_or_downgrade`:
   - Request with `"Total budget cap is $10,000. Phase 1 budget is $8,000 only."` and second case `"Never exceed $10,000 total budget. Phase 1 budget is $8,000 exclusively."`, with `CONFIRMED` budget requirements evaluated through `analyze_conflicts()` when Gemini proposes `CONTRADICTION` or `POSSIBLE_CONFLICT`: zero conflicts emitted and all `CONFIRMED` requirements remain `CONFIRMED`.
2. `test_is_mutually_exclusive_possible_conflict_false_for_compatible_budgets_with_cue_words`:
   - Direct unit test on `_is_mutually_exclusive_possible_conflict` for a synthetic `POSSIBLE_CONFLICT` over `"Total budget cap is $10,000."` vs `"Phase 1 budget is $8,000 only."` returning `False`.
3. `test_has_disjoint_candidate_budgets_respects_currency_comparability`:
   - Quotes `"Budget is $10,000"` vs `"Phase 1 budget is INR 8,000 only"` return `has_comparable=False, is_disjoint=False`.
4. Positive controls: incompatible budgets (`"Maximum budget is $5,000."` vs `"Minimum Phase 1 budget is $8,000."` matching `_BUDGET_CONTEXT_RE`, and existing `$10,000` / `$3,000` / `$6,000` fixture) continue generating verified conflicts.

**Acceptance Criteria:**
- Compatible budget constraints containing `"only"`, `"never"`, or `"exclusively"` emit zero `POSSIBLE_CONFLICT`/`CONTRADICTION` findings and never downgrade `CONFIRMED` requirements.
- Existing timeline, shipping/handling, requirement-ID validation, and budget contradiction tests remain 100% passing.

---

## Task 4 — Cross-Wave Integration & Full Verification

**Verification Sequence (after Tasks 1-3 are executed in a later approved step):**
1. **Focused Regression Suites (Standard Sandbox first):**
   ```powershell
   cd c:\BriefReady\backend; .\.venv\Scripts\python.exe -m pytest tests/test_evidence_verifier.py tests/test_completeness.py tests/test_conflict_analyzer.py -v
   ```
2. **Complete Backend Test Suite (Standard Sandbox first; rerun with `BypassSandbox: true` if Windows sandbox restricts async/socket behavior):**
   ```powershell
   cd c:\BriefReady\backend; .\.venv\Scripts\python.exe -m pytest -v
   ```
3. **Python Syntax / Bytecode Check:**
   ```powershell
   cd c:\BriefReady\backend; .\.venv\Scripts\python.exe -m compileall app tests
   ```
4. **Frontend Read-Only Verification (confirming zero regressions; run `npm run build` with `BypassSandbox: true` per `STATE.md` for `next/font/google` access):**
   ```powershell
   cd c:\BriefReady\frontend; npm run lint
   cd c:\BriefReady\frontend; npx tsc --noEmit
   cd c:\BriefReady\frontend; node --test src/lib/api.test.mjs src/lib/export.test.mjs
   cd c:\BriefReady\frontend; npm run build
   ```
5. **Scope & Git Hygiene Verification:**
   ```powershell
   git status --short
   git diff --name-only
   git diff --check
   ```
   Verify only the 6 approved files in `files_modified` (plus GSD state/summary documentation after execution verification) are changed, and none of `schemas/`, `analyzer.py`, `gemini_client.py`, `brief_builder.py`, or `frontend/` were modified.

**Risks & Rollback Considerations:**
- **Risk 1 (Pronominal exclusion false negative in `evidence_verifier.py`):** Restricting Case B `"This feature is not part of the current scope."` could miss genuine exclusions if an item's own sentence preceded the pronoun clause without naming tokens inside `target_tokens`. *Mitigation:* Compare preceding clause capability tokens against `target_tokens` conservatively — reject Case B only when a preceding clause introduces a distinct domain capability absent from `target_tokens`; keep `test_evidence_verifier.py` existing mixed-item tests green.
- **Risk 2 (Over-preserving redundant `MISSING` items in `completeness.py`):** Adding sub-topic/provider checks could preserve duplicate questions when the original request clearly confirmed all required aspects. *Mitigation:* Narrowly scope subtopic patterns to commercial pricing/retainer, release milestones/cadence, granular RBAC permissions, named providers, and policy subtopics using dimension-scoped confirmed evidence; validate against all existing `test_completeness.py` duplicate-suppression fixtures.
- **Risk 3 (Hiding genuine conflicts in `conflict_analyzer.py`):** Treating overlapping budgets as compatible must not mask explicit feature exclusions or genuine incompatible timelines that co-occur in the same pair. *Mitigation:* Guard `_are_compatible_non_conflicting_budgets` against `_is_explicit_exclusion_inclusion_pair`, incompatible timelines, and `_is_universal_free_shipping_vs_base_fee` before returning `RESOLVED`/`False`.
- **Rollback:** Changes are isolated strictly to `evidence_verifier.py`, `completeness.py`, `conflict_analyzer.py`, and their 3 unit test modules; any individual task can be reverted with `git checkout -- <file>` without affecting `brief_builder.py`, `schemas/`, `analyzer.py`, `gemini_client.py`, or `frontend/`.
