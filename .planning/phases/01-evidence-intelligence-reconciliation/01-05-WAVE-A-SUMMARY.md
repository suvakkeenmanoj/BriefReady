# Plan 01-05 Wave A Summary — Evidence Verifier Hardening

**Executed & Verified:** 2026-12-11
**Plan:** `.planning/phases/01-evidence-intelligence-reconciliation/01-05-PLAN.md` (Wave A only)
**Branch:** `round3-development`
**Commits/Pushes/Deploys:** None (per developer instruction)

---

## Implemented Behaviour

1. **Scope-Exclusion Protection & Extra-Passage Preservation in Splitters (`backend/app/services/evidence_verifier.py`)**
   - Added `_SCOPE_CLAUSE_SPLIT_RE`, `_GENERIC_SCOPE_SUBJECT_TOKENS`, `_normalize_subject_tokens()`, `_is_scope_exclusion_clause_applicable()`, `_is_scope_exclusion_applicable_to_text()`, and `_is_scope_exclusion_applicable_to_item()` to determine whether an `OUT_OF_CURRENT_SCOPE_RE` clause applies to the candidate/item itself (e.g., pronominal `"This feature is not part of the current scope."` or matching subject tokens) rather than an unrelated feature named in an extra passage.
   - Updated `verify_requirements()` (`out_of_scope_note` check) and both splitters (`_split_mixed_unclear_item()` for platform/UI + capacity/scaling branches, and `_split_mixed_domain_hosting_item()`) to abort `CONFIRMED` splitting and keep the intact `UNCLEAR(VERIFIED)` item + verified passages when an applicable scope exclusion exists.
   - Extracted `_find_quote_within_evidence_span()`, `_evidence_spans_overlap()`, `_collect_additional_verified_passages()`, and `_build_split_unclear_children()` so legitimate non-split supporting passages are preserved cleanly without duplication or leaking unrelated exclusions onto confirmed split children.

2. **Cross-Passage Domain Ownership & Hosting Indecision Splitting (`backend/app/services/evidence_verifier.py`)**
   - Updated `_split_mixed_domain_hosting_item()` to accumulate `domain_quote`/`domain_passage` and `hosting_quote`/`hosting_passage` across all candidate passages rather than resetting per quote, enabling compound items split across `evidence_quotes` to resolve into `CONFIRMED` domain ownership + `MISSING` hosting selection while retaining applicable extra domain passages.

3. **Strict Span Validation During Reclassification (`backend/app/services/evidence_verifier.py`)**
   - Added `_has_substantive_alnum_content()` (shared with `find_all_quote_matches()` and `verify_quote_in_sources()`), `_is_raw_span_boundary_aligned()`, and `_validate_existing_verified_evidence_item()` enforcing valid `EvidenceSourceId`, in-range offsets, exact source slice equality, minimum substantive alphanumeric content, and whole-word boundary alignment before preserving any pre-existing `VERIFIED` `EvidenceItem`.
   - Updated `verify_reclassification()` to pin valid existing spans first, deduplicate exact duplicate spans, and re-verify failing/stale/spanless items via `verify_quote_in_sources(..., excluded_spans=seen_spans)` so distinct repeated occurrences remain separated and tampered `VERIFIED` entries cannot bypass strict verification.

4. **Regression Tests Added (`backend/tests/test_evidence_verifier.py`)**
   - `test_split_mixed_unclear_aborts_when_applicable_scope_exclusion_passage_present`
   - `test_split_mixed_unclear_preserves_additional_supporting_passages_without_exclusion`
   - `test_split_compound_domain_and_hosting_across_separate_passages`
   - `test_verify_reclassification_preserves_repeated_occurrence_offsets_and_revalidates_tampered_spans`

---

## Verification Results

- `git diff --check`: exited `0` (clean whitespace/EOF/conflict-marker check).
- `backend\.venv\Scripts\python.exe -m compileall -q backend/app backend/tests`: exited `0`.
- `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_evidence_verifier.py backend/tests/test_schemas.py backend/tests/test_brief_builder.py backend/tests/test_conflict_analyzer.py -v` (Standard Sandbox, Python `3.12.10`): **74 passed in 0.28s** (`0` failures, `0` skipped).
- `backend\.venv\Scripts\python.exe -m pytest backend/tests -v` (`BypassSandbox: true` for Windows `socketpair()` in `TestClient`/`test_analyze_api.py`, Python `3.12.10`): **188 passed in 3.29s** across all 9 backend test suites (`0` failures, `0` skipped).

---

## Next Step
Present and approve the **Wave B (`completeness.py`)** implementation plan before modifying Wave B code.
