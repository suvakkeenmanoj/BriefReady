---
phase: 01-evidence-intelligence-reconciliation
plan: 05-C
type: execute
wave: 3
depends_on:
  - "01-01"
  - "01-02"
  - "01-03"
  - "01-05-WAVE-A"
  - "01-05-WAVE-B"
files_modified:
  - backend/app/services/conflict_analyzer.py
  - backend/app/services/gemini_client.py
  - backend/tests/test_conflict_analyzer.py
  - backend/tests/test_gemini_client.py
autonomous: true
requirements:
  - R2-01
  - R2-02
  - R2-03
  - L3
  - L4
  - I1-03
  - I1-04
must_haves:
  truths:
    - "Repeated identical statements across one or more sources (e.g., three identical 'no online payments' spans without opposing evidence, including outer punctuation variants like 'no online payments.') never produce a CONTRADICTION, CONDITIONAL_OVERLAP, or POSSIBLE_CONFLICT and never downgrade CONFIRMED requirements, while repeated-span offset resolution continues working cleanly across sources."
    - "A weaker Gemini-proposed POSSIBLE_CONFLICT candidate never suppresses a deterministic CONTRADICTION or CONDITIONAL_OVERLAP covering the same evidence pair; stronger deterministic findings upgrade/replace weaker candidate conflicts while preserving a single conflict and single linked question target, and non-exclusive POSSIBLE_CONFLICT items do not strip CONFIRMED scope via bare 'only'/'never'/'exclusively' matching."
    - "Timeline extraction parses upper-bound deadlines (within, under, up to, at most, before when not preceded by not, no later than -> [0, days]), lower-bound deadlines (at least, minimum / minimum of, no earlier than, not before, forward-looking after -> [days, inf)), approximate durations (around, about, approximately), and exact deadlines (in N days/weeks/months -> [days, days]); compatible overlapping bounds (such as 'within 2 weeks' and 'within 6 weeks') never emit CONTRADICTION, while genuinely incompatible intervals ('within 2 weeks' vs 'no earlier than 3 months', 'within 2 weeks' vs 'not before 3 months', 'in 2 weeks' vs 'in 8 weeks') emit CONTRADICTION; historical 'after N years of ...' phrases and overflow/unrepresentable durations skip cleanly without crashing."
    - "Deterministic conflict detection preserves exact selected _Clause (and verified EvidenceItem) offsets directly against active sources instead of re-searching from offset 0, and deduplicates requirement-backed spans by overlapping source coordinates."
    - "Universal or scoped free shipping vs. a separate appliance/special-item handling surcharge emits CONDITIONAL_OVERLAP (NEEDS_REVIEW) rather than CONTRADICTION across both deterministic detection and Gemini-proposed CONTRADICTION candidates (unless stacking is explicitly stated), keeps CONFIRMED scope intact, never treats handling-only surcharges as opposing base shipping evidence, and still emits CONDITIONAL_OVERLAP alongside base-fee CONTRADICTION when universal free shipping + base shipping fee + unstacked handling surcharge coexist."
    - "Conflict requirement attribution always validates against verified evidence spans/quotes via _match_involved_requirements(), preventing under-attribution when Gemini names only one side and blocking unverified model-supplied requirement IDs from downgrading unrelated CONFIRMED requirements."
    - "Threshold partition checking distinguishes inclusive (<=, >=, at least) from strict (<, below, under, above) bounds so overlapping equality boundaries ('at least $200' vs '<= $200') trigger review while strict partitions ('at least $200' vs 'below $200') stay disjoint; budget extraction parses cap/capped at/ceiling bounds as [0, amount]; budget and timeline pairwise loops compare all pairs inside a currency/scope group regardless of statement order; analyze_conflicts() validates source keys cleanly against EvidenceSourceId upfront."
    - "Malformed optional conflict candidates returned by Gemini inside conflicts[] are discarded individually with sanitized warnings during _parse_extracted_payload() rather than triggering a whole-payload 502 ai_response_invalid that drops valid requirements and clarification_questions, while invalid core requirements/clarification_questions continue raising 502."
  artifacts:
    - path: "backend/app/services/conflict_analyzer.py"
      provides: "Upfront source validation, exact-offset _Clause verification, inclusive/exclusive threshold disjoint check, timeline interval semantics with overflow handling, base-shipping vs handling-surcharge separation, all-pairs budget/timeline comparison, distinct/opposing evidence validation, stronger-conflict precedence upgrade, and evidence-verified involved_requirement_ids attribution"
      contains: "_extract_timeline_interval"
    - path: "backend/app/services/gemini_client.py"
      provides: "Contained per-entry conflicts[] validation preserving valid core requirements on malformed conflict stubs, plus updated single-call _SYSTEM_INSTRUCTION rules for attribution, intervals, and non-blank conflict fields"
      contains: "_parse_extracted_payload"
    - path: "backend/tests/test_conflict_analyzer.py"
      provides: "Separated repeated-span verification test alongside updated c-multi-src opposing fixture, updated incompatible timeline fixture ('within 2 weeks' vs 'no earlier than 3 months'), and regression tests for Majors #7-#12, Security Finding 1, and Minors 401, 485, 673, 911-912"
      contains: "test_compatible_timeline_upper_bounds_do_not_contradict_while_incompatible_bounds_do"
    - path: "backend/tests/test_gemini_client.py"
      provides: "Regression tests proving malformed optional conflicts[] (blank title, invalid relationship, bad sub-object) are discarded cleanly without failing valid core requirements while invalid core requirements still raise 502 ai_response_invalid"
      contains: "test_extract_discards_malformed_optional_conflicts_while_preserving_valid_requirements"
  key_links:
    - from: "backend/app/services/gemini_client.py"
      to: "backend/app/services/analyzer.py"
      via: "ExtractedAnalysisPayload returned with response_schema=ExtractedAnalysisPayload unchanged and malformed optional conflicts filtered safely"
      pattern: "ExtractedAnalysisPayload"
    - from: "backend/app/services/conflict_analyzer.py"
      to: "backend/app/services/analyzer.py"
      via: "analyze_conflicts() returning ConflictAnalysisOutcome with verified spans, downgraded CONFIRMED->UNCLEAR items, and 1:1 conflict_target_by_id without touching brief_builder.py"
      pattern: "analyze_conflicts"
---

<objective>
Plan Wave C hardening across `backend/app/services/conflict_analyzer.py`, `backend/app/services/gemini_client.py`, `backend/tests/test_conflict_analyzer.py`, and `backend/tests/test_gemini_client.py` to resolve PR #1 CodeRabbit Majors #7–#12, Security Architecture Findings 1 & 2, and related Minors (`conflict_analyzer.py:401, 485, 673, 911-912`, `gemini_client.py:58`, `test_conflict_analyzer.py:335`), plus Decision 1 timeline semantics and `test_conflict_analyzer.py:102` fixture alignment — strictly preserving Wave A, Wave B, `brief_builder.py`, `analyzer.py`, `schemas/brief.py`, frontend, and Round 2 API contracts.
</objective>

<execution_context>
@ANTIGRAVITY.md
@.planning/STATE.md
@.planning/phases/01-evidence-intelligence-reconciliation/01-05-PLAN.md
@.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-A-SUMMARY.md
@.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-B-SUMMARY.md
@backend/app/services/conflict_analyzer.py
@backend/app/services/gemini_client.py
@backend/app/schemas/brief.py
@backend/app/services/analyzer.py
@backend/tests/test_conflict_analyzer.py
@backend/tests/test_gemini_client.py
</execution_context>

<context>
Waves A (`evidence_verifier.py`) and B (`completeness.py`) are complete and verified (`201 passed`).
During Wave C:
- Do NOT touch Wave A (`evidence_verifier.py`), Wave B (`completeness.py`), Wave D (`brief_builder.py`), `analyzer.py`, `schemas/brief.py`, or frontend files.
- Keep `ExtractedAnalysisPayload` as `response_schema` in `gemini_client.py` (`test_all_verified_fallback_models_preserve_extracted_analysis_schema_and_config` asserts `cfg.response_schema is ExtractedAnalysisPayload`).
- Note Wave C -> Wave D handoff: Wave C fixes `conflict_analyzer.py` and `gemini_client.py` cleanly; Wave D (`brief_builder.py`) will subsequently reserve conflict question targets in `build_clarification_questions()` (Major #3) without requiring any schema change.
</context>

<tasks>

<task type="auto">
  <name>Task C1: Validate sources contract upfront and preserve exact selected clause/evidence offsets (Minors 401/439 + Major #10)</name>
  <files>backend/app/services/conflict_analyzer.py</files>
  <action>
    1. **Explicit `sources` key validation at `analyze_conflicts()` entry (Minors `401, 439`):**
       - Validate keys in `sources: Mapping[str, str]` immediately at the start of `analyze_conflicts()` (and inside deterministic helpers if called standalone) against `{e.value for e in EvidenceSourceId}` (`"original_request"`, `"latest_clarification_response"`). Raise a clear `ValueError` upfront if an unsupported source key is provided rather than failing midway inside `EvidenceSourceId(resolved_source)`.
    2. **Preserve exact `_Clause` / `EvidenceItem` offsets in `_add_conflict` (Major #10, `L701-L727`):**
       - Introduce a lightweight internal span carrier `_SelectedSpan(source_id: str, text: str, start_offset: int | None = None, end_offset: int | None = None)` (or accept `_Clause | EvidenceItem | tuple[str, str]`).
       - Implement `_verify_selected_spans(sources, spans)`:
         - When `start_offset is not None and end_offset is not None` and `0 <= start_offset < end_offset <= len(sources[source_id])` and `sources[source_id][start_offset:end_offset] == text`, construct verified `EvidenceItem` directly with those exact offsets (deduplicated by `(source_id, start_offset, end_offset)` in `used_spans`) — never falling back to a first-match search from index `0` that could select a skipped Phase 2 draft occurrence!
         - Otherwise (when offsets are missing), verify strictly via `verify_quote_in_sources(sources, text, source_id=source_id, excluded_spans=used_spans)`.
       - Update all deterministic checks in `_detect_deterministic_conflicts` (`online_excl`/`online_incl`, `cod_excl`/`cod_incl`, `ship_excl`/`ship_incl`, `onprem_only`/`cloud_host`, `analytics_excl`/`analytics_incl`, `universal_free_ship`, `scoped_free_ship`, `shipping` fee pools, `budget_entries`, `timeline_entries`) to pass selected `_Clause` objects (and preserve `ev.start_offset`/`ev.end_offset` for requirement-backed `budget_entries`/`timeline_entries`, deduplicating entries against already-collected spans by overlapping `(source_id, start_offset, end_offset)` coordinates rather than text casefold alone).
  </action>
  <verify>Focused tests confirming invalid `sources` keys fail upfront at `analyze_conflicts()` entry with `ValueError`, and Phase 2 draft mentions before a skipped-then-selected current clause preserve the later clause's exact `start_offset`/`end_offset`.</verify>
  <done>`sources` validation is explicit at entry and selected deterministic conflict clauses keep exact source offsets.</done>
</task>

<task type="auto">
  <name>Task C2: Implement threshold inclusiveness, timeline interval semantics, overflow safety, and pairwise budget/timeline checks (Major #9 + Minors 485, 673, 911-912)</name>
  <files>backend/app/services/conflict_analyzer.py</files>
  <action>
    **Depends on:** Task C1 (uses `_SelectedSpan` for budget and timeline entries).
    1. **Inclusive vs. exclusive boundary tracking in `_is_cleanly_disjoint_rules()` (Minor `485`):**
       - Update `_UPPER_THRESHOLD_RE` and `_LOWER_THRESHOLD_RE` / extraction helper `_extract_threshold_bounds(text)` to distinguish:
         - Lower bounds of the higher tier: inclusive (`>=`, `at least`, `minimum(?: of)?`, `N+`, `N and above/over`) vs. strict (`above`, `over`, `>`).
         - Upper bounds of the lower tier: inclusive (`<=`) vs. strict (`below`, `under`, `less than`, `<`).
       - Return `True` (cleanly disjoint) only when `upper_val > lower_val` OR (`upper_val == lower_val` and `not (upper_inclusive and lower_inclusive)`). Keep `"at least $200"` vs `"below $200"` disjoint (`True`), while `"at least $200"` vs `"<= $200"` reports boundary overlap (`False`) so review is preserved.
    2. **Timeline interval semantics & overflow safety in `_extract_timeline_interval()` (Decision 1, Major #9 `687`, Minor `673`):**
       - Update `_DURATION_RE` and `_extract_timeline_interval(clause_text, *, require_project_context=True) -> tuple[float, float] | None` to capture optional deadline bound qualifiers before the duration (`within|under|up\s+to|at\s+most|(?<!\bnot\s)before|no\s+later\s+than`, `at\s+least|minimum(?:\s+of)?|min|no\s+earlier\s+than|not\s+before|after`, `around|approx(?:imately)?|about`, or `in|for`):
         - Upper-bound deadlines (`within`, `under`, `up to`, `at most`, `before` when NOT preceded by `not`, `no later than`) -> `(0.0, days)`.
         - Lower-bound deadlines (`at least`, `minimum`, `minimum of`, `min`, `no earlier than`, `not before`, `after`) -> `(days, float("inf"))`, while explicitly guarding historical background phrases like `"after 5 years of ..."` (e.g., `after <N> <unit> of`) from being parsed as launch lower bounds.
         - Approximate deadlines (`around`, `about`, `approx`, `approximately`) -> `(days * 0.85, days * 1.15)`.
         - Exact/fixed deadlines (`in N days/weeks/months/years` or bare project timeline duration without bound qualifier) -> `(days, days)`.
       - Guard integer/float parsing (`m.group("digits")`, `days = float(val * multiplier)`) against huge values (`OverflowError`, `ValueError` including Python 3.12 `int_max_str_digits`, `math.isinf(days)`, or unreasonable bounds like `len(digits) > 12` / `val > 10_000_000`) by returning `None` (skipping only that clause rather than raising 500!).
       - Retain legacy wrapper `_extract_timeline_days` if referenced internally or replace cleanly with `_extract_timeline_interval` (preserving any module exports if needed).
    3. **Budget upper-bound `"cap"` support & all-pairs comparison for budgets (Minor `911-912`) and interval-disjoint timelines (Major #9):**
       - In `_extract_budget_interval()` (`conflict_analyzer.py:653`), extend the upper-bound qualifier regex to include `\b(?:up\s+to|maximum|max|under|below|not\s+exceed|cap(?:ped\s+at)?|ceiling)\b` (matching prefix/suffix phrasing like `"budget cap of $10,000"`, `"$10,000 cap"`, `"cost ceiling $10,000"` -> `("USD", 0.0, 10000.0)` so budget caps do not collapse to point intervals `[val, val]`).
       - In the budget loop (`L910-L930`), compare all distinct pairs `(i, j)` (`i < j`) within comparable currencies (`cur1 == cur2 or "GENERIC" in {cur1, cur2}`) rather than anchoring solely on `budget_entries[0]`, checking `hi1 < lo2 or hi2 < lo1` and `lower_hi > 0 and (higher_lo - lower_hi) / lower_hi > 0.10`.
       - In the timeline loop (`L953-L970`), compare all distinct pairs `(i, j)` (`i < j`), check genuine disjointness `disjoint = hi1 < lo2 or hi2 < lo1` (`lower_hi = min(hi1, hi2)`, `higher_lo = max(lo1, lo2)`), and emit `"Conflicting Project Launch Timelines"` (`CONTRADICTION`) only when `disjoint` AND `higher_lo - lower_hi >= 7.0` AND `higher_lo / max(1.0, lower_hi) >= 1.5` (ensuring compatible bounds like `"within 2 weeks"` `[0, 14]` vs `"within 6 weeks"` `[0, 42]` or `"at least 2 weeks"` `[14, inf)` vs `"within 6 weeks"` `[0, 42]` do NOT contradict, while `"within 2 weeks"` `[0, 14]` vs `"no earlier than 3 months"` `[90, inf)`, `"within 2 weeks"` vs `"not before 3 months"`, or `"in 2 weeks"` `[14, 14]` vs `"in 8 weeks"` `[56, 56]` DO contradict!).
  </action>
  <verify>Unit assertions verifying `"within 2 weeks"` vs `"within 6 weeks"` emits no timeline contradiction; `"within 2 weeks"` vs `"no earlier than 3 months"` / `"not before 3 months"` / `"minimum of 3 months"` and `"in 2 weeks"` vs `"in 8 weeks"` emit `CONTRADICTION`; `"after 5 years of spreadsheets"` does not trigger a launch lower bound; `"Total budget cap is $10,000. Target MVP budget is $3,000. Alternate budget is $6,000."` emits conflict evidence quoting `"$3,000"` and `"$6,000"` (not `"$10,000"`); `at least $200` + `<= $200` is not discarded while `below $200` stays disjoint; both `10**309 days` (`OverflowError`) and `>4300`-digit durations (`int_max_str_digits` `ValueError`) skip safely without crashing.</verify>
  <done>Interval semantics, inclusive boundary checks, overflow guards, and order-independent pairwise budget/timeline checks operate accurately.</done>
</task>

<task type="auto">
  <name>Task C3: Separate base shipping fees from appliance/special handling surcharges (Major #11)</name>
  <files>backend/app/services/conflict_analyzer.py</files>
  <action>
    **Depends on:** Task C1, Task C2.
    1. Partition `_FEE_CLAUSE_RE` shipping/handling clauses in `_detect_deterministic_conflicts()` (`L834-L885`) using explicit handling/special-surcharge detection (`_HANDLING_SURCHARGE_RE` matching `handling (?:charge|fee)`, `appliances?`, `heavy items?`, `special (?:item|handling)s?`, `surcharge`):
       - `base_shipping_fee_clauses`: clauses mentioning base shipping/delivery context (`_SHIPPING_BASE_FEE_CONTEXT_RE`: `shipping|delivery|courier|dispatch`) + `_FEE_CLAUSE_RE` where `_HANDLING_SURCHARGE_RE` does NOT classify the clause as an appliance/special handling surcharge.
       - `handling_surcharge_clauses`: clauses matching `_HANDLING_SURCHARGE_RE` and `_FEE_CLAUSE_RE`.
       - Extract shared helper `_is_free_shipping_vs_handling_only(quotes)` returning `True` when quotes contain free shipping (`_FREE_SHIPPING_RE`) + handling-surcharge clause(s) (`_HANDLING_SURCHARGE_RE` + `_FEE_CLAUSE_RE`), contain NO non-handling `base_shipping_fee_clauses`, and contain NO `_STACKING_EXPLICIT_RE`.
    2. Restrict `"Universal Free Shipping vs. Conditional Fee Contradiction"` (`CONTRADICTION`, `UNRESOLVED`) strictly to `universal_free_ship and base_shipping_fee_clauses`, citing `(universal_free_ship[0], base_shipping_fee_clauses[0])` — NEVER emitting `CONTRADICTION` from an appliance/handling surcharge on either the deterministic path or Gemini candidate path.
    3. Make both `_is_conditional_exception_guardrail_hit(quotes)` (`L505-L516`) and deterministic conditional pooling (`L859-L885`) handle free-shipping + handling combinations explicitly across all 4 matrix cases:
       - **Gemini candidate path (`_is_conditional_exception_guardrail_hit` at `L509`):** Even when a quote matches `_UNIVERSAL_QUANTIFIER_RE` (like `"Shipping is free for all orders."`), if `_is_free_shipping_vs_handling_only(quotes)` is `True` (universal free shipping + handling-only surcharge without a non-handling base shipping fee and without `_STACKING_EXPLICIT_RE`), do NOT abort at `L509`: return `True` so `_classify_candidate_relationship()` reclassifies Gemini-proposed `CONTRADICTION` -> `CONDITIONAL_OVERLAP` (`NEEDS_REVIEW`, keeping confirmed scope intact). If `_STACKING_EXPLICIT_RE` IS present on a free-shipping + handling pair (and no conflicting base shipping fee exists), suppress both `CONTRADICTION` and `CONDITIONAL_OVERLAP`. Universal free shipping + non-handling `base_shipping_fee_clauses` keeps returning `False` at `L509` so `CONTRADICTION` is preserved.
       - **Deterministic pool matrix (`L859-L885`)** (after applying `_is_cleanly_disjoint_rules` and `_STACKING_EXPLICIT_RE` filters to non-contradictory conditional pairs):
         - `u + b` (universal free shipping + base shipping fee, no unstacked handling surcharge): emit ONLY `CONTRADICTION (u[0], b[0])` (plus `CONDITIONAL_OVERLAP` only if `scoped_free_ship` + `base_shipping_fee_clauses` themselves form `> 2` overlapping conditional slabs).
         - `u + h` (universal free shipping + unstacked handling surcharge, no base shipping fee): emit ONLY `CONDITIONAL_OVERLAP` (`NEEDS_REVIEW`) citing `[u[0], *handling_surcharge_clauses]` (or `[u, scoped, handling]`).
         - `u + b + h` (universal free shipping + base shipping fee + unstacked handling surcharge, `ANTIGRAVITY.md:177-185`): emit **both** `CONTRADICTION (u[0], b[0])` AND `CONDITIONAL_OVERLAP` (`NEEDS_REVIEW`) covering `[u[0], *base_shipping_fee_clauses, *handling_surcharge_clauses]` (explicitly bypassing the `L875` `u + b` suppression gate whenever unstacked `handling_surcharge_clauses` is non-empty!).
         - `scoped_free_ship + b/h` (no universal free shipping): emit `CONDITIONAL_OVERLAP` (`NEEDS_REVIEW`) unless cleanly disjoint or explicitly stacked.
  </action>
  <verify>Confirm `"Shipping is free for all orders. Large appliances have an additional ₹100 handling charge."` emits `CONDITIONAL_OVERLAP` (`NEEDS_REVIEW`, keeping confirmed scope intact) rather than `CONTRADICTION` across BOTH deterministic detection and Gemini-proposed `CONTRADICTION` candidates; confirm universal free shipping + base ₹50 shipping + unstacked handling surcharge emits `CONTRADICTION` (citing ₹50 base fee) alongside `CONDITIONAL_OVERLAP` (`NEEDS_REVIEW`), while explicitly stacked free shipping + handling emits no spurious conflict.</verify>
  <done>Handling surcharges never trigger false base-shipping contradictions while ambiguous free-shipping + handling interactions still surface for review.</done>
</task>

<task type="auto">
  <name>Task C4: Require opposing evidence, upgrade suppressed POSSIBLE_CONFLICT, and enforce evidence-verified requirement attribution (Majors #7, #8, #12 + Security Finding 1)</name>
  <files>backend/app/services/conflict_analyzer.py</files>
  <action>
    **Depends on:** Task C1, Task C2, Task C3.
    1. **Distinct passages & opposing-evidence validation (Major #7, `L518-L537, L1040-L1060`):**
       - Before accepting *any* candidate (`CONTRADICTION`, `CONDITIONAL_OVERLAP`, `POSSIBLE_CONFLICT`), normalize each verified passage by collapsing whitespace AND stripping outer punctuation (`" ".join(q.casefold().split()).strip(" .,;:!?\"'")`). If fewer than `2` distinct normalized statements exist (e.g., 3 occurrences of `"no online payments"` or `"no online payments."` with no opposing statement), ignore the candidate with a clear warning (`"fewer than two distinct statements"`).
       - In `_classify_candidate_relationship()`, preserve existing `_is_cleanly_disjoint_rules(quotes)` (reject) and updated `_is_conditional_exception_guardrail_hit(quotes)` (reclassify `CONTRADICTION -> CONDITIONAL_OVERLAP`, including free-shipping vs handling-only pairs without `_STACKING_EXPLICIT_RE`, while rejecting explicitly stacked free-shipping + handling pairs).
       - For remaining `proposed == ConflictRelationship.CONTRADICTION`: implement `_has_verifiable_opposing_evidence(quotes) -> bool` checking whether the verified passages genuinely express two opposing/incompatible positions (explicitly excluding `_is_free_shipping_vs_handling_only(quotes)` and explicitly stacked handling pairs):
         - Known domain opposition (`_is_explicit_exclusion_inclusion_pair(quotes)`), OR
         - Universal free shipping vs non-handling base shipping fee (`base_shipping_fee_clauses`), OR
         - Disjoint numeric budget or timeline intervals (via `_extract_budget_interval` / `_extract_timeline_interval`), OR
         - Asymmetric polarity/exclusivity opposition across distinct passages: strictly require ONE passage expressing negation/prohibition/exclusion (such as `no ...`, `never`, `without`, `not required/allowed/offered`, `excluded`, `only`, `exclusively`, `offline-first`) paired with a DIFFERENT passage expressing positive inclusion/requirement/conflicting mode on overlapping subject tokens (never flagging two same-side negative passages like `"no online payments"` vs `"online payments are not allowed"` as `CONTRADICTION`!).
       - If `_has_verifiable_opposing_evidence(quotes)` is True -> emit `CONTRADICTION` (`UNRESOLVED`).
       - If False (e.g., two non-identical passages with unclear tension or compatible features): emit `POSSIBLE_CONFLICT` (`NEEDS_REVIEW`) ONLY if weak tension cues exist, or reject with a warning if zero tension exists between plain additive statements.
       - **Tighten `_is_mutually_exclusive_possible_conflict()` (`conflict_analyzer.py:975-985`, Major #7):** Replace bare single-word `re.findall(r"\b(?:only|never|exclusively)\b", ...)` at `L984` so non-exclusive `POSSIBLE_CONFLICT` candidates mentioning `"only"`/`"never"`/`"exclusively"` do NOT falsely strip `CONFIRMED` scope: strip `CONFIRMED` on `POSSIBLE_CONFLICT` ONLY when `_is_explicit_exclusion_inclusion_pair(quotes)` is True, negation + numeric fee clash holds (`L980-L982`), OR one passage states an exclusive restriction (`only`, `never`, `exclusively`) while a distinct passage proposes an incompatible/alternative mode on overlapping domain scope (preserving existing `test_conflict_analyzer.py:230-274` express online-only vs phone COD behavior while protecting ordinary non-exclusive `POSSIBLE_CONFLICT` scope).
    2. **Prevent `POSSIBLE_CONFLICT` from suppressing stronger deterministic findings (Major #8, `L579-L602, L1090-L1097`):**
       - Define relationship priority (`CONTRADICTION: 3`, `CONDITIONAL_OVERLAP: 2`, `POSSIBLE_CONFLICT: 1`).
       - Refactor overlap resolution cleanly: when `_detect_deterministic_conflicts()` identifies a finding (`CONTRADICTION` or `CONDITIONAL_OVERLAP`) with `>= 2` overlapping spans against an existing accepted `POSSIBLE_CONFLICT` candidate, **upgrade/replace** that weaker `POSSIBLE_CONFLICT` entry in `accepted_conflicts` (reusing or cleaning up `candidate_question_by_conflict_id[existing.conflict_id]` so only one conflict and one linked question remain!) instead of letting `_conflict_already_covered()` drop the deterministic contradiction! Keep `{CONTRADICTION, CONDITIONAL_OVERLAP}` coexistence untouched.
    3. **Evidence-verified requirement attribution & downgrade authorization (Major #12 + Security Finding 1, `L1062-L1088, L1117-L1120`):**
       - Always compute `evidence_matched_ids = _match_involved_requirements(verified_evidence, requirements)`!
       - Populate `filtered_involved` directly from `evidence_matched_ids` (guaranteeing BOTH quoted sides are included even when the model supplied only one ID, closing Major #12!).
       - Validate every model-supplied ID `rid` in `raw_involved`: only allow `rid` if `rid in set(evidence_matched_ids)` (i.e., `item`'s verified spans/quotes deterministically connect to `verified_evidence` via `_spans_overlap` or normalized quote containment). Drop unlinked/unrelated model-supplied IDs with a warning (`"Ignored unverified requirement association '...' for conflict '...'."`) so untrusted LLM `involved_requirement_ids` can **never** downgrade an unrelated `CONFIRMED` requirement out of confirmed scope or deliverables!
  </action>
  <verify>Verify: (a) 3 identical `"no online payments"` candidate quotes emit 0 conflicts + warning; (b) `POSSIBLE_CONFLICT` on `"Launch in 2 weeks"` & `"Completion in 8 weeks"` upgrades to `CONTRADICTION` (`UNRESOLVED`) and downgrades both timelines; (c) candidate quoting both `"no online payments"` & `"accept UPI"` with `involved_requirement_ids=["req-no-pay", "req-unrelated-confirmed"]` links & downgrades BOTH payment requirements while leaving `req-unrelated-confirmed` `CONFIRMED` in deliverables.</verify>
  <done>Candidates require distinct/opposing evidence, stronger deterministic conflicts upgrade weaker POSSIBLE_CONFLICT records, and requirement downgrades are strictly gated on verified evidence attribution.</done>
</task>

<task type="auto">
  <name>Task C5: Contain malformed optional conflicts[] in Gemini payload parsing and refine single-call conflict prompt (Security Finding 2 & Minor 58)</name>
  <files>backend/app/services/gemini_client.py</files>
  <action>
    1. **Contain optional `conflicts[]` validation failures inside `_parse_extracted_payload()` (`L336-L386`):**
       - Keep `response_schema=ExtractedAnalysisPayload` in `_build_generation_config()` (`L330`) untouched so `test_all_verified_fallback_models_preserve_extracted_analysis_schema_and_config` passes.
       - Inside `_parse_extracted_payload()`:
         - Parse `raw_text` using `json.loads(raw_text)`. If parsing fails or top-level JSON is not a JSON `dict`, log and raise `_InvalidStructuredOutputError` (`502 ai_response_invalid`).
         - Extract `raw_conflicts = raw_obj.get("conflicts")`. Validate the core payload (`{**raw_obj, "conflicts": []}`) against `ExtractedAnalysisPayload.model_validate(...)` first: if core fields (`requirements`, `clarification_questions`) fail validation, raise `_InvalidStructuredOutputError` (`502 ai_response_invalid`) identically to Round 2/M1 behavior.
         - If `isinstance(raw_conflicts, list)`: validate each conflict item individually via `ExtractedConflictCandidate.model_validate(entry)`; keep valid candidates and drop malformed items (e.g., blank `title`, blank `explanation`, invalid `proposed_relationship`, non-dict entry) while logging a sanitized count (`stage=gemini_optional_conflict_discarded request_id=%s model=%s dropped=%d` — never logging raw client text or secrets!). If `raw_conflicts` is neither `None` nor `list` (e.g., wrong primitive type), treat as `[]` with the sanitized warning rather than discarding valid core `requirements`.
         - Return `ExtractedAnalysisPayload(requirements=core.requirements, clarification_questions=core.clarification_questions, conflicts=valid_conflicts)`.
    2. **Refine `_SYSTEM_INSTRUCTION` Rule 11 (`gemini_client.py:58-63`):**
       - Clarify in Rule 11 that:
         - Every item in `conflicts` must use non-empty `title` and `explanation` strings (omit uncertain stubs rather than emitting blank strings).
         - `involved_requirement_ids` must cite only extracted requirement IDs whose verified `evidence_passages` actually conflict.
         - Compatible timeline bounds (such as `"within 2 weeks"` and `"within 6 weeks"`) and repeated identical phrases are not conflicts, while free shipping alongside a separate appliance handling surcharge should be classified as `CONDITIONAL_OVERLAP` (not `CONTRADICTION`).
       - Preserve single-call behavior (`call_count == 1`), `VERIFIED_STRUCTURED_MODEL_ORDER`, and all error/fallback semantics (`429`, `503`, `504`, `ai_response_invalid` when core requirements fail).
  </action>
  <verify>Verify via unit tests that an extraction JSON containing valid requirements plus `{"title": "", ...}` or malformed `conflicts` returns valid `ExtractedAnalysisPayload` with `conflicts` safely filtered and `requirements` intact, while malformed `requirements` still triggers 502 `ai_response_invalid`.</verify>
  <done>Malformed optional conflict entries no longer cause whole-payload 502 rejections when core requirements and questions are valid.</done>
</task>

<task type="auto">
  <name>Task C6: Update c-multi-src and test_conflict_analyzer.py:102 fixtures and add comprehensive Wave C regression tests</name>
  <files>backend/tests/test_conflict_analyzer.py, backend/tests/test_gemini_client.py</files>
  <action>
    **Depends on:** Tasks C1–C5.
    1. **Update `test_conflict_analyzer.py:102` (Decision 1):**
       - Change `"and launch must finish within 2 weeks, while legal sign-off needs launch within 3 months."` to `"and launch must finish within 2 weeks, while legal sign-off requires the launch to happen no earlier than 3 months."`, verifying genuine incompatible interval detection across paragraphs.
    2. **Update `c-multi-src` fixture & separate repeated-span test (`test_conflict_analyzer.py:312-345` + Minor `335`, Implementation Requirement #10):**
       - Test `_verify_candidate_conflict_passages()` directly on repeated identical spans (`"no online payments"` x2 in `original_request` + x1 in `latest_clarification_response`), verifying all 3 distinct spans/offsets resolve accurately.
       - Update `c-multi-src` in `analyze_conflicts()` to include genuine opposing evidence (`"accept UPI"` in `original_request`) alongside the repeated `"no online payments"` spans across `original_request` and `latest_clarification_response`, updating the `test_conflict_analyzer.py:336-344` assertions to expect `len(c_multi.evidence_items) == 4` (`spans[:3]` verifying all three distinct `"no online payments"` offsets across both sources and `spans[3]` verifying `"accept UPI"`).
       - Add a separate negative repeated-phrase test in `analyze_conflicts()` using **isolated `sources`** containing `"no online payments"` x3 *without* `"accept UPI"` (and *without* inheriting `"wait—accept UPI."` from `L280-L286`), asserting `0` conflicts emitted and a distinct-passage warning recorded.
    3. **Add Wave C conflict regression tests in `backend/tests/test_conflict_analyzer.py`:**
       - `test_candidate_contradiction_rejected_without_opposing_evidence_and_protects_confirmed_scope` (Major #7: covers repeated identical spans including punctuation variants, same-side double-negation pair `"no online payments"` + `"online payments are not allowed"` NOT contradicting, and non-exclusive `POSSIBLE_CONFLICT` mentioning `"only"` leaving `CONFIRMED` scope intact while preserving online-only vs phone COD exclusion).
       - `test_possible_conflict_upgraded_by_stronger_deterministic_contradiction_with_single_question` (Major #8).
       - `test_compatible_timeline_upper_bounds_do_not_contradict_while_incompatible_bounds_do` (Decision 1 + Major #9 + Minor `673`: `"within 2 weeks"` + `"within 6 weeks"` -> no contradiction; `"at least 2 weeks"` + `"within 6 weeks"` -> no contradiction; `"after 5 years of spreadsheets"` historical phrase skipped cleanly; `"within 2 weeks"` + `"no earlier than 3 months"`, `"within 2 weeks"` + `"minimum of 3 months"`, `"within 2 weeks"` + `"not before 3 months"`, `"within 2 weeks"` + `"at least 6 weeks"`, `"in 2 weeks"` + `"in 8 weeks"` -> `CONTRADICTION`; plus BOTH float overflow `"1" + "0" * 309 + " days"` AND Python 3.12 `int_max_str_digits` `ValueError` `"9" * 4500 + " days"` skipped cleanly without crash).
       - `test_deterministic_conflict_preserves_selected_clause_offsets_after_skipped_phase2_match` (Major #10: `"Phase 2 may offer nationwide shipping. No shipping in MVP. Offer nationwide shipping."` selects the 3rd clause's exact `start_offset == text.index("Offer nationwide shipping.")`, NOT the 1st).
       - `test_free_shipping_and_handling_surcharge_emit_conditional_overlap_not_contradiction` (Major #11: tests BOTH deterministic detection AND Gemini `proposed_relationship=CONTRADICTION` candidate paths for universal free shipping + appliance handling charge -> `CONDITIONAL_OVERLAP` (`NEEDS_REVIEW`, keeping confirmed scope intact); universal free shipping + base fee + unstacked handling charge -> `CONTRADICTION` citing base fee AND `CONDITIONAL_OVERLAP`; explicitly stacked free shipping + handling -> no spurious conflict).
       - `test_conflict_attribution_completes_missing_side_and_ignores_unrelated_model_requirement_ids` (Major #12 + Security Finding 1).
       - `test_inclusive_threshold_overlap_reviewed_budget_all_pairs_and_invalid_source_key_rejected` (Minors `485`, `911-912`, `401`: `"at least $200"` vs `"<= $200"` not dropped, `"below $200"` dropped; `"Total budget cap is $10,000. Target MVP budget is $3,000. Alternate budget is $6,000."` asserts emitted conflict `evidence_items` quote `"$3,000"` and `"$6,000"` and NOT `"$10,000"`; unsupported key in `sources` raises `ValueError` cleanly).
    4. **Add Wave C Gemini containment tests in `backend/tests/test_gemini_client.py`:**
       - `test_extract_discards_malformed_optional_conflicts_while_preserving_valid_requirements` (Security Finding 2 & Minor `58`: blank conflict `title=""`, invalid `proposed_relationship`, non-list `conflicts` -> valid `requirements` and `clarification_questions` returned intact without triggering fallback/502, while bogus `requirements` still raises 502 `ai_response_invalid`).
  </action>
  <verify>Run `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_conflict_analyzer.py -v` (Standard Sandbox), `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_gemini_client.py -v` (`BypassSandbox: true` due to `asyncio.run()`), and complete backend test suite `backend\.venv\Scripts\python.exe -m pytest backend/tests -v` (`BypassSandbox: true`).</verify>
  <done>All Wave C tests and all existing Round 2 + Wave A + Wave B backend tests pass with 0 failures, 0 skips, and clean `git diff --check`.</done>
</task>

</tasks>

<verification>
After Wave C implementation:
1. `git diff --check` (Standard Sandbox: 0 errors)
2. `backend\.venv\Scripts\python.exe -m compileall -q backend/app backend/tests` (Standard Sandbox: exited 0)
3. Sandboxed sync unit tests (`Standard Sandbox`):
   `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_conflict_analyzer.py backend/tests/test_evidence_verifier.py backend/tests/test_schemas.py backend/tests/test_brief_builder.py -v`
4. Async Gemini + Completeness + Full backend regression suite (`BypassSandbox: true` for Windows `asyncio.run()` / `TestClient` `socketpair()`):
   `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_gemini_client.py backend/tests/test_completeness.py backend/tests/test_analyze_api.py -v`
   `backend\.venv\Scripts\python.exe -m pytest backend/tests -v`
</verification>

<success_criteria>
- All 6 tasks implemented cleanly inside `conflict_analyzer.py`, `gemini_client.py`, `test_conflict_analyzer.py`, and `test_gemini_client.py`.
- Zero regressions across Round 2, Wave A, Wave B, `test_brief_builder.py`, and `test_analyze_api.py`.
- `response_schema=ExtractedAnalysisPayload` preserved, single-call `call_count == 1` preserved, zero secrets/user text logged, and API contracts preserved.
- No changes to Wave A (`evidence_verifier.py`), Wave B (`completeness.py`), Wave D (`brief_builder.py`), `analyzer.py`, `schemas/brief.py`, or frontend.
</success_criteria>

<risks_and_rollback>
- **Risk 1 — Semantic non-regex contradictions (Major #7):** Requiring opposing-evidence signals must not silently discard genuine domain contradictions expressed without exact keyword templates; handled via `_has_verifiable_opposing_evidence` + safe fallback to `POSSIBLE_CONFLICT` (`NEEDS_REVIEW`, without degrading unrelated confirmed scope) when distinct tense passages don't match regexes, while strictly discarding identical/non-conflicting duplicates.
- **Risk 2 — `brief_builder.py` conflict question link behavior before Wave D:** Until Wave D (`brief_builder.py:538`) reserves `target_to_conflict` targets against competing ordinary `clarification_questions`, an ordinary candidate sharing the conflict target ID can still override the conflict prompt in `build_clarification_questions()`. Keep Wave C's scope cleanly isolated and finalize that link protection in Wave D.
- **Risk 3 — Handling surcharge vs base fee classification (`_HANDLING_SURCHARGE_RE`):** Clauses explicitly combining both `"shipping fee"` AND `"handling surcharge"` on all orders vs separate `"Large appliances have an additional ₹100 handling charge"` must be separated cleanly so base shipping fees stay classified as `base_shipping_fee_clauses`.
- **Rollback:** Wave C touches only `conflict_analyzer.py`, `gemini_client.py`, `test_conflict_analyzer.py`, and `test_gemini_client.py`; reverting Wave C leaves Waves A & B, schemas, `analyzer.py`, and `brief_builder.py` untouched.
</risks_and_rollback>

<output>
After Wave C implementation & verification, update `.planning/STATE.md`, `.planning/phases/01-evidence-intelligence-reconciliation/01-05-PLAN.md`, and create `.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-C-SUMMARY.md`, then stop for developer review before Wave D.
</output>
