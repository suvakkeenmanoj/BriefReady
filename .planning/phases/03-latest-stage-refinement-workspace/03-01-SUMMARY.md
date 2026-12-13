# Plan 03-01 Summary — M3 Contracts, Dual-Source Verifier & Clarification Gemini Extractor

**Executed:** 2026-12-12
**Plan:** `.planning/phases/03-latest-stage-refinement-workspace/03-01-PLAN.md` (Wave 1 only)
**Requirements Covered:** `R2-01`, `R2-02`, `R2-03`, `L4`, `I3-02`, `I3-03`
**Commits/Pushes/Deploys:** None (per developer instructions)

---

## Implemented Behaviour

1. **Route-Scoped Body Limits & Config (`backend/app/core/config.py`, `backend/app/main.py`)**
   - Added `Settings.max_clarify_body_bytes: int = Field(default=524288, ge=1024, le=2097152)` (`512 KB` default) while keeping `max_body_bytes` (`65536`) unchanged for `/api/analyze`.
   - Added `get_max_body_bytes_for_path(path, settings)` in `main.py` and wired `enforce_max_body_size` so `POST`/`PUT`/`PATCH` requests to `/api/clarify` and `/api/reclassify` enforce `max_clarify_body_bytes`, while `/api/analyze` retains `max_body_bytes`.

2. **M3 Pydantic Schemas & Minimal Snapshot Contracts (`backend/app/schemas/brief.py`, `backend/app/schemas/__init__.py`)**
   - Added `EvidenceSourceId.PREVIOUS_ACCEPTED_STAGE = "previous_accepted_stage"` alongside `ORIGINAL_REQUEST` and `LATEST_CLARIFICATION_RESPONSE` for carried-forward Stage `N-1` clarification evidence without storing a chat-history archive.
   - Added `ClarificationResolutionStatus` (`ANSWERED`, `PARTIALLY_ANSWERED`, `UNANSWERED`, `SUPERSEDED`), `RequirementChangeStatus` (`UNCHANGED`, `NEW`, `CHANGED`, `SUPERSEDED`, `CONFLICTED`), `QuestionResolutionRecord`, `RequirementChangeRecord`, `ClarificationSummary`, `ClarifyRequest` (validating `original_request`, baseline parity `previous_analysis.original_request == original_request`, and concise `>= 2` printable non-whitespace char `latest_clarification_response`), and `ReclassifyApiRequest` (validating non-blank `requirement_id` and `current_analysis.original_request == original_request`).
   - Added optional backwards-compatible M3 fields `RequirementItem.change_status`, `AnalysisResponse.latest_clarification_response`, and `AnalysisResponse.clarification_summary` (defaulting to `None`; `change_history` and `conversation_history` intentionally absent).
   - Preserved `change_status=self.item.change_status` across both `MISSING` and non-`MISSING` return branches in `ReclassificationRequest.apply()`.
   - Added untrusted extraction schemas (`ConfigDict(extra="ignore")`): `ExtractedSourceEvidenceCandidate`, `ExtractedClarificationRequirementCandidate`, `ExtractedClarificationUpdateCandidate`, and `ExtractedClarificationPayload` (re-exported in `app/schemas/__init__.py`).

3. **Dual-Source Evidence Verification & `change_status` Preservation (`backend/app/services/evidence_verifier.py`, `backend/app/services/conflict_analyzer.py`, `backend/app/services/__init__.py`)**
   - Added `verify_candidate_evidence_across_sources()` validating `(source_id, quote)` passages strictly against active named sources (`original_request` or `latest_clarification_response`) without cross-source fallback, tracking deduplicated `(source_id, start_offset, end_offset)` spans, and explicitly rejecting untrusted claims tagged `"previous_accepted_stage"` or unknown sources.
   - Extended `_validate_existing_verified_evidence_item()` so valid carried-forward `PREVIOUS_ACCEPTED_STAGE` spans (matching offset length, substantive alphanumeric content, and non-combining starting character) remain intact without requiring archived past turn text when omitted from active sources, while preserving full strict source slicing whenever the source is present and rejecting forged/tampered spans.
   - Updated all return paths in `verify_reclassification()` and conflict downgrade copies in `conflict_analyzer.py` to preserve `change_status`.
   - Exported `verify_candidate_evidence_across_sources` from `app/services/__init__.py`.

4. **Single-Call Clarification Gemini Extractor (`backend/app/services/gemini_client.py`)**
   - Parameterized `_build_generation_config()`, `_parse_structured_payload()` (preserving `_parse_extracted_payload()` for `ExtractedAnalysisPayload`), `_invoke_model_with_retries()`, and `_execute_structured_extraction()` cleanly to share bounded retries, `ModelCooldownRegistry`, fallback budgets, timeout enforcement, log sanitization, and malformed optional conflict filtering.
   - Added `_CLARIFICATION_SYSTEM_INSTRUCTION`, `_format_clarification_prompt()`, and `GeminiRequirementExtractor.extract_clarification()` running at most 1 structured Gemini call per clarification request against `<original_request>`, `<previous_analysis_summary>`, and `<latest_clarification_response>`.

5. **Wave 1 Regression Tests (`backend/tests/test_schemas.py`, `backend/tests/test_evidence_verifier.py`, `backend/tests/test_gemini_client.py`)**
   - Added `test_clarify_request_and_summary`, `test_reclassify_api_request_and_extracted_clarification_payload`, and `test_max_clarify_body_bytes_settings_and_route_limits` in `test_schemas.py`.
   - Added `test_verify_candidate_evidence_across_sources_enforces_strict_source_isolation` and `test_reclassification_preserves_change_status_and_valid_previous_accepted_stage` in `test_evidence_verifier.py`.
   - Added `test_extract_clarification_uses_single_call_wraps_sources_and_drops_bad_conflicts` and `test_extract_clarification_reuses_cooldown_fallback_timeout_and_bad_json` in `test_gemini_client.py`.

---

## Verification Results

- `cd backend; .\.venv\Scripts\python.exe -m compileall -q app tests` (Standard Sandbox): exited `0`.
- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_evidence_verifier.py tests/test_brief_builder.py tests/test_conflict_analyzer.py -v --tb=short -ra` (Standard Sandbox): **114 passed in 0.24s** (`0` failed, `0` skipped).
- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_evidence_verifier.py tests/test_gemini_client.py tests/test_health.py tests/test_config.py tests/test_analyze_api.py tests/test_brief_builder.py -v --tb=short -ra` (`BypassSandbox: true`, Windows `socketpair()` async/`TestClient` requirement): **156 passed in 2.72s** (`0` failed, `0` skipped).
- `cd backend; .\.venv\Scripts\python.exe -m pytest -v --tb=short -ra` (`BypassSandbox: true`, complete backend test suite): **264 passed in 3.12s** (`0` failed, `0` skipped).
- `git diff --check`: exited `0`.

---

## Known Limitations & Sequencing Note

- Only Wave 1 (`03-01-PLAN.md`) has been executed. Waves 2–4 (`03-02-PLAN.md` reconciliation engine & `/api/clarify` + `/api/reclassify` routes, `03-03-PLAN.md` frontend IndexedDB/JSON I/O/contracts/exporters, `03-04-PLAN.md` workspace UI integration & full M3 exit gate) are intentionally untouched and await developer approval before execution.
- Because `clarification_reconciler.py` and `api/clarify.py` belong to Wave 2 (`03-02-PLAN.md`), end-to-end HTTP tests for `/api/clarify` and `/api/reclassify` are scheduled in Wave 2.
