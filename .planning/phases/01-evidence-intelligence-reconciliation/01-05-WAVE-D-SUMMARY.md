# Plan 01-05 Wave D Summary — Brief Builder Clarification Reconciliation & Scoped Exclusions

**Executed & Verified:** 2026-12-12
**Plan:** `.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-D-PLAN.md` (Wave D only)
**Branch:** `round3-development`
**Commits/Pushes/Deploys:** None (per developer instruction)

---

## Implemented Behaviour

1. **Task D1 — Conflict Target Reservation & Loop 2 Conflict Precedence (`backend/app/services/brief_builder.py`)**
   - Reserved requirements mapped in `target_to_conflict` inside `build_clarification_questions()` Loop 1 (`if is_conflict_target: continue`), preventing competing ordinary `candidates` from consuming `covered_item_ids`, `seen_question_keys`, or `seen_topic_tokens` or setting non-conflict prompts on conflict targets.
   - Kept `conflict_questions_map` and `suggested_questions_map` separate in Loop 2 so conflict-assigned items strictly follow `conflict_questions_map` -> deterministic `conflict_by_id` fallback -> `suggested_questions_map` -> standard `UNCLEAR`/`MISSING` fallback (`Major #3`).

2. **Task D2 — Sub-Decision Semantic Deduplication & Paraphrased Fallback Recovery (`backend/app/services/brief_builder.py`)**
   - Expanded `_TOKEN_STEM_MAP` with hosting/ops, payments, and delivery inflections (`own`/`owns`/`ownership` -> `owner`, `handles`/`handling` -> `handle`, `invoicing` -> `invoice`, `deploy`/`deployed`/`deploying` -> `deployment`, `refunds` -> `refund`, `partners` -> `partner`, etc.), and added `"defined"` to `_STOPWORDS` to prevent Loop 2 template words from colliding across unpartitioned domains.
   - Added `_SUBFACET_DECISION_TOPICS`, `_SINGLE_TOPIC_INTENT_ALIASES`, `_question_decision_topics()`, `_CONCRETE_PAYMENT_PROVIDER_TOKENS`, and `_effective_question_subfacet()` (preserving `category="budget"` for commercial/milestone payment-term items) so distinct hosting (`hosting_provider` vs `deployment_ownership` vs `cicd_dns_ssl`), payment (`payment_methods` vs `refunds` vs `tax_invoicing` vs `billing_cadence` vs `currency`), and delivery (`delivery_zones` vs `delivery_charges` vs `courier_method` vs `special_handling`) sub-decisions stay distinct.
   - Removed the blanket subfacet intent shortcut in `_is_semantically_duplicate_question()` and aligned Loop 1 semantic suppression with exact-key suppression (`if target_item.id not in suggested_questions_map:`) so paraphrased duplicate AI candidates allow distinct completeness fallbacks in Loop 2 (`Major #1`).

3. **Task D3 — Decision-Level Confirmed-State Suppression Reusing `completeness.py` Read-Only (`backend/app/services/brief_builder.py`)**
   - Updated `_is_answered_in_confirmed_state()` to reuse `completeness._confirmed_evidence_answers_missing_decision()` and `completeness.infer_requirement_dimension()` read-only over an isolated `eval_requirements` slice (excluding `UNSUPPORTED` `UNCLEAR` siblings and disjoint-subdecision `UNCLEAR` siblings so `_is_dimension_uncontested_by_unclear()` never falsely disables duplicate suppression).
   - Added explicit `brief_builder.py` guards for canonicalized payment providers (`_UNCONFIRMED_PAYMENT_PROVIDER_RE` + `_canonical_payment_providers()` mapping `cash on delivery` <-> `cod`, plurals, and netbanking), `infrastructure_hosting` ops sub-topics, `budget` pricing/retainer/milestone-payment terms (`_BUDGET_PRICING_SUBTOPIC_RE`), `timeline_constraints` milestones/cadence (`_TIMELINE_MILESTONE_SUBTOPIC_RE`), and `users_roles` granular RBAC/permissions (`_ROLE_GRANULAR_PERMISSIONS_RE`) while preserving conflict target exemption (`Major #2` + Wave B handoff).

4. **Task D4 — Capability-Scoped `OUT_OF_CURRENT_SCOPE_RE` Deliverable & Question Filtering (`backend/app/services/brief_builder.py`)**
   - Added `_SCOPE_EXCLUSION_SPLIT_RE` (including `, and (it|this|that|these|those|they|which)`), `_SCOPE_TRAILING_CONTEXT_RE`, `_SCOPE_WRAPPER_AND_PROPOSAL_WORDS` (generic scope-subject nouns such as `feature`, `functionality`, `capability`, `option`, `item`, `requirement`, auxiliaries, temporal modifiers, and proposal verbs), `_GENERIC_CAPABILITY_ACTION_HEADS`, `_normalize_scope_capability_tokens()`, `_clause_targets_positive_capability()`, and `_has_applicable_scope_exclusion()` reusing `OUT_OF_CURRENT_SCOPE_RE` read-only.
   - Built `positive_tokens` strictly from exclusion-free target texts (`item.title`, exclusion-free `item.description`, exclusion-free evidence quotes) to prevent introductory clauses inside exclusion passages from self-polluting unrelated deliverables (`"Spreadsheet Export"` stays eligible alongside `"PDF export is not part of the current scope."` and `"We consider PDF export. This feature is not part of the current scope."`, while explicit and anaphoric exclusions target the excluded capability cleanly).
   - Updated `_is_explicitly_out_of_current_scope()` and `is_deliverable_eligible()`, and added `export`/`exports`/`download`/`downloads`/`report`/`reports` to `_FEATURE_NOUN_GUARD_RE` (`Major #4`).

5. **Task D5 — Regression Tests Added & Updated (`backend/tests/test_brief_builder.py`)**
   - Updated `test_conditional_overlap_question_exempted_from_confirmed_subfacet_suppression()` with a competing ordinary candidate, exact conflict prompt assertion, and concretely confirmed `payments` subfacet exemption control (`Nitpick 1078-1081`).
   - Added `test_distinct_hosting_payment_and_delivery_subdecision_questions_not_deduplicated`.
   - Added `test_conflict_target_reservation_preserves_conflict_prompt_over_ordinary_candidate`.
   - Added `test_confirmed_subfacet_keeps_distinct_missing_and_unsupported_subdecisions`.
   - Added `test_capability_scoped_exclusion_retains_unrelated_deliverable_while_blocking_excluded_capability`.

---

## Verification Results

- `git diff --check` & `backend\.venv\Scripts\python.exe -m compileall -q backend/app backend/tests` (Standard Sandbox): **Exited 0**.
- `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_brief_builder.py -v` (Standard Sandbox, Python `3.12.10`): **24 passed in 0.16s** (`0` failures, `0` skipped).
- `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_brief_builder.py backend/tests/test_evidence_verifier.py backend/tests/test_schemas.py backend/tests/test_conflict_analyzer.py -v` (Standard Sandbox, Python `3.12.10`): **85 passed in 0.26s** (`0` failures, `0` skipped).
- `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_completeness.py backend/tests/test_gemini_client.py backend/tests/test_analyze_api.py -v` (`BypassSandbox: true`, Python `3.12.10`): **117 passed in 4.85s** (`0` failures, `0` skipped).
- `backend\.venv\Scripts\python.exe -m pytest backend/tests -v` (`BypassSandbox: true`, all 9 backend test suites, Python `3.12.10`): **213 passed in 3.75s** (`0` failures, `0` skipped).
- Frontend checks (`cd frontend`):
  - `npm run lint` (Standard Sandbox): **Exited 0**.
  - `npx tsc --noEmit` (Standard Sandbox): **Exited 0**.
  - `node --test src/lib/api.test.mjs src/lib/export.test.mjs` (Standard Sandbox): **9 passed in 177.619ms** (`0` failed, `0` skipped).
  - `npm run build` (`BypassSandbox: true` required for `next/font/google` fetch): **Exited 0** (`Compiled successfully in 1847ms`, `Finished TypeScript in 1696ms`).

---

## Remaining Risks & Next Step

- **Low residual risk:** Lexical/topic-based sub-decision partitioning and capability token subset checks assume English capability phrases aligned with the domain vocabularies; novel synonyms or multi-sentence anaphora across non-adjacent sentences without shared capability nouns could require additional stem entries if observed later.
- **No commit, push, merge, or deployment performed.** Phase 1 PR #1 hardening Waves A–D are complete and verified; ready for developer review before Milestone 2 (M2).
