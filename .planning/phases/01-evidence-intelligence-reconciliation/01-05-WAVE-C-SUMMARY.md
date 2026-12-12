# Plan 01-05 Wave C Summary — Conflict Intelligence, Interval Semantics & Gemini Containment

**Executed & Verified:** 2026-12-12
**Plan:** `.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-C-PLAN.md` (Wave C only)
**Branch:** `round3-development`
**Commits/Pushes/Deploys:** None (per developer instruction)

---

## Implemented Behaviour

1. **Task C1 — Source Contract Validation & Exact Selected Offsets (`backend/app/services/conflict_analyzer.py`)**
   - Added `_VALID_SOURCE_IDS` and `_validate_sources_contract(sources)` at entry to `analyze_conflicts()`, `_detect_deterministic_conflicts()`, `_verify_candidate_conflict_passages()`, and `_verify_selected_spans()`, raising `ValueError` upfront for unsupported source keys (Minors `401`, `439`) instead of failing mid-verification.
   - Introduced `_SelectedSpan` and `_verify_selected_spans()` so deterministic `_Clause` and `EvidenceItem` selections verify directly against exact `(source_id, start_offset, end_offset)` coordinates when present rather than falling back to index-0 searches (fixing Major `#10` skipped `Phase 2` substring hijacking).
   - Updated sentence splitting (`_SENTENCE_BREAK_RE`) so period-terminated clauses ending in digits (e.g., `orders below ₹2,000.`, `orders at least $200.`) split cleanly while preserving decimal numbers (`3.5`) and abbreviations (`Rs.`, `Mr.`, `approx.`, `e.g.`, `i.e.`), and updated requirement-backed `budget_entries` / `timeline_entries` deduplication to check overlapping span coordinates via `_spans_overlap()`.

2. **Task C2 — Threshold Inclusiveness, Separated Timeline Interval Semantics, Overflow Safety & All-Pairs Comparison (`backend/app/services/conflict_analyzer.py`)**
   - Updated `_UPPER_THRESHOLD_RE`, `_LOWER_THRESHOLD_RE`, `_SCOPED_CONDITION_RE`, `_extract_threshold_bounds()`, and `_is_cleanly_disjoint_rules()` (Minor `485`) to track inclusive (`>=`, `<=`, `at least`, `minimum of`, `up to`, `at most`, `N+`, `N and above`) vs. strict (`>`, `<`, `above`, `over`, `below`, `under`, `less than`) bounds so overlapping boundary equality (`at least $200` vs `<= $200`) surfaces for review while strict partitions (`below $200`) remain disjoint.
   - Replaced fixed-day extraction with `_extract_timeline_interval()` (preserving backward-compatible `_extract_timeline_days` wrapper): upper bounds (`within`, `under`, `up to`, `at most`, `(?<!\bnot\s)before`, `no later than`, `no more than` → `(0.0, days)`), lower bounds (`at least`, `minimum`, `minimum of`, `min`, `no earlier than`, `not before`, `after` → `(days, inf)` while guarding historical `after <N> <unit> of ...` phrases via `_HISTORICAL_AFTER_RE`), approximate (`around`, `about`, `approx`, `approximately` → `(0.85d, 1.15d)`), and fixed deadlines (`in N ...`, `for N ...`, unqualified → `(days, days)`), with digit-length/magnitude/exception guards preventing `OverflowError` and Python 3.12 `int_max_str_digits` `ValueError` (Minor `673`).
   - Separated timeline interval evaluation into 3 explicit steps (`_TimelinePairAssessment` & `_assess_timeline_intervals()`, per developer clarification):
     1. **Mathematical incompatibility (`is_incompatible`):** `hi1 < lo2 or hi2 < lo1` (`gap_days = higher_lo - lower_hi`, `ratio = higher_lo / max(1.0, lower_hi)`). Intersecting intervals (`[0, 14]` vs `[0, 42]`, `[14, inf)` vs `[0, 42]`) return compatible (`None`).
     2. **Material significance (`is_materially_significant`):** `gap_days >= 7.0 and ratio >= 1.5`.
     3. **Resulting classification:** Materially significant disjoint intervals emit `CONTRADICTION` (`UNRESOLVED`); mathematically disjoint intervals with narrow gaps (`< 7` days or `< 1.5x`, such as `Complete within 10 days.` vs `Complete no earlier than 12 days.`) emit `POSSIBLE_CONFLICT` (`NEEDS_REVIEW`, with narrow-gap justification and scope protection via `_is_mutually_exclusive_possible_conflict()`) and are **never** classified as compatible.
   - Extended `_extract_budget_interval()` upper bounds with `cap(?:ped\s+at)?|ceiling|at\s+most|no\s+more\s+than`, and upgraded both budget (`L910-930`) and timeline (`L953-970`) loops to all-pairs `(i, j)` comparison prioritizing materially significant incompatibilities first (Minor `911-912`, Major `#9`).

3. **Task C3 — Base Shipping Fees vs. Appliance/Handling Surcharges (`backend/app/services/conflict_analyzer.py`)**
   - Partitioned fee clauses via `_is_base_shipping_fee_quote()` and `_is_handling_surcharge_quote()`, keeping `"Universal Free Shipping vs. Conditional Fee Contradiction"` (`CONTRADICTION`, `UNRESOLVED`) restricted to `universal_free_ship` paired with `base_shipping_fee_clauses`.
   - Added `_is_free_shipping_vs_handling_only()` and `_is_explicit_free_shipping_handling_stack()`, updated `_is_conditional_exception_guardrail_hit()` so universal free shipping paired with handling-only surcharge (when Gemini proposes `CONTRADICTION`) also reclassifies cleanly to `CONDITIONAL_OVERLAP` (`NEEDS_REVIEW`, preserving `CONFIRMED` scope), rejected explicitly stacked pairs cleanly, and updated deterministic pooling across all 4 matrix cases (`u + b` → `CONTRADICTION`; `u + h` → `CONDITIONAL_OVERLAP`; `u + b + h` → both `CONTRADICTION (u, b)` and `CONDITIONAL_OVERLAP` unless explicitly stacked; `scoped_free_ship + b/h` → `CONDITIONAL_OVERLAP`) (Major `#11`).

4. **Task C4 — Opposing-Evidence Validation, Precedence Upgrade & Evidence-Verified Attribution (`backend/app/services/conflict_analyzer.py`)**
   - Added `_normalize_conflict_statement()` (whitespace collapse + outer punctuation strip) rejecting candidates with fewer than `2` distinct normalized statements (`"fewer than two distinct statements"`).
   - Added `_has_verifiable_opposing_evidence()`, `_has_asymmetric_polarity_opposition()`, `_evaluate_candidate_timelines()`, and `_has_disjoint_candidate_budgets()`, preventing repeated duplicates, same-side double negations, plain additive features, and handling-only surcharges from emitting false `CONTRADICTION`s while downgrading weak tension or narrow disjoint timeline candidates appropriately (Major `#7`).
   - Tightened `_is_mutually_exclusive_possible_conflict()` so bare single-word `"only"`/`"never"`/`"exclusively"` matches no longer strip `CONFIRMED` scope unless backed by explicit domain exclusion/inclusion, disjoint budgets/timelines, base-fee vs universal free shipping, or asymmetric mode polarity clash.
   - Replaced static suppression with priority-aware `_resolve_overlap_with_existing()` (`CONTRADICTION: 3`, `CONDITIONAL_OVERLAP: 2`, `POSSIBLE_CONFLICT: 1`), allowing stronger deterministic findings to supersede overlapping weaker `POSSIBLE_CONFLICT` items (and clean up `candidate_question_by_conflict_id`) while preserving `{CONTRADICTION, CONDITIONAL_OVERLAP}` coexistence (Major `#8`).
   - Enforced evidence-verified `involved_requirement_ids` attribution via `_match_involved_requirements()`, completing omitted opposing-side IDs (Major `#12`) while dropping unrelated LLM-supplied IDs with warnings so untrusted IDs never downgrade unrelated `CONFIRMED` requirements (Security Finding 1).

5. **Task C5 — Contained Optional `conflicts[]` Parsing & Prompt Alignment (`backend/app/services/gemini_client.py`)**
   - Updated `_parse_extracted_payload()` to parse JSON cleanly, strictly validate `{**parsed_obj, "conflicts": []}` against `ExtractedAnalysisPayload` (preserving `502 ai_response_invalid` when core `requirements` or `clarification_questions` are invalid), and validate each optional `conflicts[]` entry individually via `ExtractedConflictCandidate.model_validate()`, discarding malformed conflict entries with a sanitized warning (`stage=gemini_optional_conflict_discarded request_id=%s model=%s dropped=%d`) without logging client text or API secrets (Security Finding 2 & Minor `58`).
   - Refined `_SYSTEM_INSTRUCTION` Rule 11 on non-blank conflict `title`/`explanation`, evidence-linked `involved_requirement_ids`, compatible bounds/duplicates omission, and handling surcharge `CONDITIONAL_OVERLAP`, while preserving `response_schema=ExtractedAnalysisPayload` and single-call execution (`call_count == 1`).

6. **Task C6 — Fixture Updates & Wave C Regression Tests (`backend/tests/test_conflict_analyzer.py`, `backend/tests/test_gemini_client.py`)**
   - Updated `test_conflict_analyzer.py:102` to use genuinely incompatible timeline phrasing (`"while legal sign-off requires the launch to happen no earlier than 3 months"`).
   - Separated direct repeated-span verification (`_verify_candidate_conflict_passages()`), isolated negative `"no online payments"` x3 opposition test (`0` conflicts + warning), and updated `c-multi-src` with opposing `"accept UPI"` (`len == 4` verified spans) (`test_conflict_analyzer.py:312-345`, Minor `335`).
   - Added 7 new regression tests in `backend/tests/test_conflict_analyzer.py` covering Majors `#7`–`#12`, Security Finding 1, Decision 1 intervals & narrow-gap separation (`_assess_timeline_intervals`, `"within 10 days"` vs `"no earlier than 12 days"`, `minimum of`, `not before`, historical `"after 5 years of spreadsheets"`), Minors `401`, `485`, `673` (`OverflowError` + `>4300`-digit `ValueError`), `911-912` (`"Total budget cap is $10,000..."` asserting `"$3,000"` and `"$6,000"` evidence).
   - Added `test_extract_discards_malformed_optional_conflicts_while_preserving_valid_requirements` in `backend/tests/test_gemini_client.py` (Security Finding 2 & Minor `58`).

---

## Verification Results

- `git diff --check`: exited `0` (clean diff hygiene).
- `backend\.venv\Scripts\python.exe -m compileall -q backend/app backend/tests`: exited `0`.
- `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_conflict_analyzer.py -v` (Standard Sandbox, Python `3.12.10`): **13 passed**.
- `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_conflict_analyzer.py backend/tests/test_evidence_verifier.py backend/tests/test_schemas.py backend/tests/test_brief_builder.py -v` (Standard Sandbox, Python `3.12.10`): **81 passed in 0.17s** (`0` failures, `0` skipped).
- `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_gemini_client.py backend/tests/test_completeness.py backend/tests/test_analyze_api.py -v` (`BypassSandbox: true`, Python `3.12.10`): **117 passed in 2.84s** (`0` failures, `0` skipped).
- `backend\.venv\Scripts\python.exe -m pytest backend/tests -v` (`BypassSandbox: true`, all 9 backend test suites, Python `3.12.10`): **209 passed in 2.95s** (`0` failures, `0` skipped).

---

## Cross-Wave Boundary & Next Step
- Wave A (`evidence_verifier.py`, `test_evidence_verifier.py`), Wave B (`completeness.py`, `test_completeness.py`), Wave D (`brief_builder.py`), `analyzer.py`, schemas, and frontend remain untouched.
- Wave D (`brief_builder.py`) remains pending (Majors `#1`–`#4` plus `test_brief_builder.py:1078-1081`, including reserving `target_to_conflict` IDs in `build_clarification_questions()` so ordinary candidate questions cannot overwrite conflict prompts).
- Next step: review Wave C results and prepare/approve the Wave D implementation plan.
