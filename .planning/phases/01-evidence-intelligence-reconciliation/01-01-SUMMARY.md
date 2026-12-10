# Plan 01-01 (M1A) Summary — Multi-Passage Evidence & Offset Verification

**Executed:** 2026-12-10
**Plan:** `.planning/phases/01-evidence-intelligence-reconciliation/01-01-PLAN.md` (Wave 1 / M1A only)
**Requirements Completed:** `R2-01`, `R2-02`, `I1-01`, `I1-02`
**Commits/Pushes/Deploys:** None (per developer instruction)

---

## Implemented Behaviour

1. **Source-Aware Multi-Passage Evidence Schemas (`backend/app/schemas/brief.py`, `backend/app/schemas/__init__.py`)**
   - Added `EvidenceSourceId` (`"original_request"`, `"latest_clarification_response"`) and `EvidenceItem` (`source_id`, `quote`, `start_offset`, `end_offset`, `verification_status`) with strict offset invariants (`0 <= start_offset < end_offset` required when `VERIFIED`; offsets forbidden when `UNSUPPORTED` or `NOT_APPLICABLE`; leading/trailing whitespace preserved on non-blank quotes).
   - Extended `RequirementItem` with `evidence_items: list[EvidenceItem] = []`, keeping 100% Round 2 compatibility when legacy callers instantiate `RequirementItem` with `evidence_quote` alone (never fabricating offsets), while syncing `evidence_quote` / `evidence_status` and enforcing invariants when `evidence_items` is provided.
   - Updated `ReclassificationRequest.validate_reclassification()` and `apply()` to propagate `evidence_items` across `UNCLEAR <-> CONFIRMED` and clear `evidence_items=[]` on transition to `MISSING`.
   - Extended `ExtractedRequirementCandidate` (`extra="ignore"`) with `evidence_quotes: list[str] = []` (including `None -> []` normalization).

2. **Offset-Populated, Source-Isolated Verification (`backend/app/services/evidence_verifier.py`, `backend/app/services/__init__.py`)**
   - Extended `QuoteVerificationResult` with defaulted `start_offset`, `end_offset`, and `source_id`.
   - Added `find_all_quote_matches()` over `_normalize_with_spans()` and `_has_word_boundaries()` to locate all non-overlapping occurrences with exact Python codepoint offsets.
   - Added `verify_quote_in_sources()` enforcing strict `source_id` isolation (zero cross-source fallback) and `excluded_spans` disambiguation for repeated identical phrases; refactored `verify_quote()` as a compatible wrapper.
   - Added `_verify_candidate_passages()` and updated `verify_requirements()` to verify `[candidate.evidence_quote, *candidate.evidence_quotes]`, deduplicate spans by `(source_id, start_offset, end_offset)`, emit warnings for unverified extra quotes while keeping verified passages, downgrade to `UNCLEAR(UNSUPPORTED)` only when zero quotes verify, strip all quotes from `MISSING` items, and attach verified `EvidenceItem` offsets in mixed-clause splitters and `OUT_OF_CURRENT_SCOPE_RE` handling.
   - Updated `verify_reclassification()` to re-verify multi-passage `evidence_items` per `source_id` and clear `evidence_items=[]` on `MISSING`.

3. **Tests Added (`backend/tests/test_schemas.py`, `backend/tests/test_evidence_verifier.py`)**
   - Added 4 schema tests (`EvidenceItem` offset/whitespace bounds, legacy vs synced `RequirementItem`, `ReclassificationRequest` propagation/clear, `ExtractedRequirementCandidate.evidence_quotes`).
   - Added 6 verification tests (codepoint offsets after emojis/accents, `find_all_quote_matches` + `excluded_spans` repeated phrases, strict `source_id` isolation, multi-passage dedup + partial-quote warnings + `MISSING` stripping, multi-source `verify_reclassification`, and splitter offset population).

---

## Verification Results

- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_evidence_verifier.py tests/test_brief_builder.py -v` (Standard Sandbox): **59 passed in 0.31s**.
- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_evidence_verifier.py tests/test_brief_builder.py tests/test_completeness.py -v` (`BypassSandbox: true` for `asyncio.run()` in `test_completeness.py`): **107 passed in 0.50s**.
- `cd backend; .\.venv\Scripts\python.exe -m pytest -v` (`BypassSandbox: true`): **168 passed in 3.35s** (all 158 Round 2 tests + 10 new M1A tests, 0 failures).

---

## Next Step
Waiting for developer approval before proceeding to **M1B (`01-02-PLAN.md`)**.
