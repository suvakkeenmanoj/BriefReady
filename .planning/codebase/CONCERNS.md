# Codebase Concerns

**Analysis Date:** 2026-12-10

## Tech Debt

**Monolithic Regex-Based Completeness Module (L2):**
- Issue: `backend/app/services/completeness.py` (1,570 lines) mixes domain trigger heuristics, comparative/idiom stripping, exclusion parsing, coverage rules, and question builders in a single module. Seven of the 12 dimensions in `COMPLETENESS_DIMENSIONS` (`budget`, `timeline_constraints`, `users_roles`, `functional_scope`, `infrastructure_hosting`, `maintenance_support`, `acceptance_criteria`) use `_always_applicable` regardless of project domain. Additionally, `_users_roles_covered()` requires `distinct_role_groups >= 2` unless `_ROLE_MODEL_EXPLICIT_RE` or `_is_confirmed_portfolio_single_owner()` matches, risking false `MISSING` findings on valid single-role apps (such as internal single-role tools).
- Files: `backend/app/services/completeness.py`
- Impact: Generic applicability rules and rigid regex heuristics can misclassify domain-specific projects, emit unnecessary `req-gap-*` gaps, and omit context-grounded explanations of why a finding matters.
- Fix approach: Modularize `completeness.py` into domain/context profiling, internal `NOT_APPLICABLE` tracking (preserving the public three-state contract), evidence-aware coverage checks, and contextual explanations (Milestone 2).

**Dead Human Reclassification Code:**
- Issue: `ReclassificationRequest` and `verify_reclassification()` are implemented and unit-tested, but never wired into any FastAPI route or frontend component.
- Files: `backend/app/schemas/brief.py`, `backend/app/services/evidence_verifier.py`, `backend/app/api/__init__.py`, `frontend/src/components/RequirementCard.tsx`
- Impact: Developers cannot review or reclassify requirements through the API or UI despite domain validation already existing.
- Fix approach: Expose a validated reclassification endpoint (optional in Milestone 3) and add human review/reclassification controls in `RequirementCard.tsx` synchronized with brief, checklist, and questions.

**Single-Passage Evidence Model Without Source Traceability:**
- Issue: `RequirementItem` supports only a single `evidence_quote: str | None` field, with no `source_id`, multi-passage evidence array, or character offsets (`start_offset`, `end_offset`).
- Files: `backend/app/schemas/brief.py`, `backend/app/services/evidence_verifier.py`, `frontend/src/types/brief.ts`
- Impact: Multiple supporting passages cannot be attached to one requirement, and quotes cannot be traced to distinct sources (`original_request` vs. `latest_clarification_response`) or exact character spans.
- Fix approach: Introduce source-aware `EvidenceItem` (`source_id`, `quote`, `start_offset`, `end_offset`, `verification_status`) while preserving backward-compatible summary compatibility for Round 2 `/api/analyze` consumers (Milestone 1 & Milestone 3).

**Process-Local In-Memory Cooldown Registry (L4):**
- Issue: `_DEFAULT_MODEL_COOLDOWN_REGISTRY` (`ModelCooldownRegistry`) stores `429` model cooldown timestamps in process-local Python memory.
- Files: `backend/app/services/gemini_client.py`
- Impact: Multi-worker production deployments do not share quota-exhaustion cooldown state across worker processes.
- Fix approach: Document single-worker assumptions or share cooldown metadata across workers if multi-worker scaling is adopted.

**Missing `"type": "module"` in Frontend Package Manifest:**
- Issue: `frontend/package.json` omits `"type": "module"`, causing `node --experimental-strip-types --test src/lib/export.test.mjs` to emit `MODULE_TYPELESS_PACKAGE_JSON` reparsing warnings.
- Files: `frontend/package.json`, `frontend/src/lib/export.test.mjs`
- Impact: Unnecessary module reparsing overhead and noisy test output when running Node's built-in test runner.
- Fix approach: Evaluate setting `"type": "module"` or using explicit `.mts` extension without breaking Next.js / ESLint configuration.

**Undocumented / Conflicting Backend Deployment Target & Missing Manifests:**
- Issue: No deployment manifests (`vercel.json`, `.vercel/`, `.github/workflows/`, `Dockerfile`, `Procfile`, `render.yaml`) are committed in the repository, and documentation conflicts on the live backend host: `README.md` (lines 282–287) documents Microsoft Azure App Service, `AGENTS.md` (line 45) lists Render, and `ANTIGRAVITY.md` explicitly warns not to assume Azure or Render without verifying live deployment configuration. `frontend/.env.local` points to `http://127.0.0.1:8000` (not inspected for secrets).
- Files: `README.md`, `AGENTS.md`, `ANTIGRAVITY.md`, `ROUND3_BASELINE.md`
- Impact: Risk of misconfiguring CORS, `ALLOWED_HOSTS`, or production deployment targets during Milestone 5.
- Fix approach: Confirm the live backend provider and production URLs with the developer / platform dashboard before any Milestone 5 deployment changes, keeping existing Round 2 Vercel and backend deployments intact.

## Known Bugs

**Quote Highlighting Fragility:**
- Symptoms: Clicking an evidence quote highlights only the first occurrence if the exact phrase appears multiple times, and cannot distinguish or highlight spans across multiple sources (`original_request` vs. `latest_clarification_response`).
- Files: `frontend/src/components/OriginalRequestPanel.tsx`
- Trigger: `renderHighlightedText()` calls `text.indexOf(quote)` on `originalRequest` without character offsets or `source_id`.
- Workaround: None; relies on unique substring matches within `original_request`.

**Incomplete Evidence-to-Question Reconciliation & Semantic Duplicate Questions (L1):**
- Symptoms: The system can emit synthetic `req-gap-*` `MISSING` findings for decisions already conveyed in the client request, or emit semantically duplicate clarification questions across overlapping extracted items and synthetic gaps.
- Files: `backend/app/services/completeness.py`, `backend/app/services/brief_builder.py`
- Trigger: `evaluate_completeness()` checks regex coverage patterns (`_budget_covered`, `_timeline_covered`, `_users_roles_covered`, etc.) and `category_by_id`; phrasing outside those regexes when Gemini omits `category` triggers a false `MISSING` gap. `build_clarification_questions()` deduplicates only by `target_item_id` and exact normalized string (`_normalize_question_key()`), allowing differently worded duplicates.
- Workaround: Manual developer review and removal/editing in the brief/questions UI.

**Single-Model Local Configuration Disables Fallback & Cooldowns (L4):**
- Symptoms: Local runs do not fall back to secondary models or activate `ModelCooldownRegistry` when `429` quota errors occur.
- Files: `backend/app/core/config.py`, `backend/app/services/gemini_client.py`
- Trigger: Local `backend/.env` configures only `GEMINI_MODEL` while leaving `GEMINI_MODELS` unset (documented in `ROUND3_BASELINE.md` Sections 7 and 10), so `resolved_gemini_models()` returns a single-element list and `use_cooldown = len(configured_models) > 1` evaluates to `False`.
- Workaround: Set `GEMINI_MODELS` to a comma-separated fallback list (e.g., `VERIFIED_STRUCTURED_MODEL_ORDER`) in environment configuration.

## Security Considerations

**Untrusted JSON Import Validation (M3 Planned Feature):**
- Risk: Planned project JSON import could introduce oversized payloads, malformed schemas, unsupported `schema_version`, duplicate `project_id` overwrites, or unsafe HTML/Markdown injection when rendering imported fields.
- Files: `ROUND3_BASELINE.md` (Sections 12 & 14), `ANTIGRAVITY.md` (Sections 4 & 6)
- Current mitigation: Not yet implemented; Round 2 has no JSON import/export.
- Recommendations: Implement strict validation in `frontend/src/lib/project_io.ts` enforcing file/byte size bounds, `schema_version` checks, required field types/lengths, explicit duplicate-ID conflict handling (never silently overwrite an existing project), atomic rollback on failure, and plain React text rendering (avoiding `dangerouslySetInnerHTML`).

**Browser-Local Storage Is Unencrypted & Non-Authoritative (M3 Planned Feature):**
- Risk: Users may mistake browser persistence (IndexedDB/`localStorage`) for encrypted storage, cloud backup, or multi-device synchronization.
- Files: `ANTIGRAVITY.md` (Sections 4 & 6), `ROUND3_BASELINE.md` (Section 12)
- Current mitigation: Round 2 holds state ephemerally in React memory only.
- Recommendations: Clearly document and surface in UI that IndexedDB storage is device/browser-specific, unencrypted, and not a cloud backup or security boundary; keep all Gemini API secrets strictly server-side (`SecretStr`, never via `NEXT_PUBLIC_*`).

**Missing Per-IP Rate Limiting on Analysis Endpoints:**
- Risk: Unthrottled calls to `POST /api/analyze` (and planned `POST /api/clarify`) can exhaust server-side Gemini quotas or incur excessive upstream latency.
- Files: `backend/app/main.py`, `backend/app/api/analyze.py`
- Current mitigation: `TrustedHostMiddleware`, explicit `CORS_ORIGINS` (rejecting `*` with `allow_credentials=False`), `MAX_BODY_BYTES=65536`, `MAX_REQUEST_CHARS=15000`, `<client_request>` prompt-injection delimiters, `AutomaticFunctionCallingConfig(disable=True)`, and secret scrubbing (`_sanitize_provider_text()`).
- Recommendations: Evaluate lightweight per-IP rate limiting or upstream gateway throttling during Milestone 5 production hardening.

## Performance Bottlenecks

**Chunked Request Body Buffering Before Size Rejection:**
- Problem: Requests omitting `Content-Length` (e.g., chunked transfer encoding) are read into memory before the size check rejects them.
- Files: `backend/app/main.py`
- Cause: `enforce_max_body_size()` checks the `Content-Length` header if present, then falls through to `await request.body()` before checking `len(body) > max_bytes`.
- Improvement path: Stream-check incoming body chunks up to `max_bytes + 1` and abort early with `413` if exceeded.

**Gemini Client Re-Instantiation Per Retry and Model Attempt:**
- Problem: Extra connection setup and teardown overhead on retries and multi-model fallback attempts.
- Files: `backend/app/services/gemini_client.py`
- Cause: `_invoke_model_with_retries()` invokes `self._client_factory(attempt_settings)` and enters/closes `_managed_async_client(client)` inside the `while True` retry loop on every attempt.
- Improvement path: Reuse client/transport resources cleanly per request or across attempts while preserving per-attempt timeout budgets and test `client_factory` injection.

## Fragile Areas

**Dense Regex Heuristics Across Domain & Exclusion Rules:**
- Files: `backend/app/services/completeness.py`
- Why fragile: 1,570 lines of tightly coupled regular expressions handle domain profiling (`_active_trigger_context()`), comparative reference stripping, negation/exclusion pruning, and coverage detection; subtle phrasing changes in client messages or Gemini outputs can cause false `MISSING` items or incorrect applicability.
- Safe modification: Run the full `backend/tests/test_completeness.py` suite (~94.5 KB) after any heuristic edit and refactor toward modular domain profiles and evidence-aware reconciliation (Milestones 1–2).
- Test coverage: Well-covered for Round 2 cases in `backend/tests/test_completeness.py`, but lacks tests for domain-contextual `NOT_APPLICABLE` suppression and contextual explanations (L2).

**Ephemeral Client-Only State Without Persistence or Snapshot Rollback:**
- Files: `frontend/src/components/BriefReadyWorkspace.tsx`
- Why fragile: All analysis output, edited Markdown brief text, and deliverable checkboxes live in React component state (311 lines); refreshing or closing the tab loses all work, and there is no last known-good snapshot layer to protect against failed refinement calls (L4 / M3).
- Safe modification: Extract state management and IndexedDB persistence into atomic transactional helpers (`frontend/src/lib/storage.ts`) so failed API or import operations never overwrite the last accepted snapshot.
- Test coverage: Zero automated component or workspace persistence tests exist.

**Offline Build Dependency on Google Fonts:**
- Files: `frontend/src/app/layout.tsx`
- Why fragile: `next/font/google` (`Plus_Jakarta_Sans`, `Geist_Mono`) fetches assets from `fonts.googleapis.com` during `npm run build`, causing production builds to fail in offline or network-restricted environments (`ROUND3_BASELINE.md` Section 9).
- Safe modification: Verify build environments have outbound font access or evaluate self-hosted font assets if offline builds are required.
- Test coverage: Caught only by running `npm run build` (`next build`).

## Scaling Limits

**Stateless Single-Request Payload & Concurrency Bounds:**
- Current capacity: `MAX_CLIENT_REQUEST_CHARS = 15000` (`backend/app/schemas/brief.py`), `MAX_BODY_BYTES = 65536`, `gemini_timeout_seconds = 45.0` (`backend/app/core/config.py`), and `60s` client fetch timeout (`frontend/src/lib/api.ts`).
- Limit: Multi-worker horizontal scaling leaves `ModelCooldownRegistry` isolated per process, and long/multi-stage requests must fit within single-request timeout budgets.
- Scaling path: Keep Gemini timeout budgets bounded across fallback models (`_has_fallback_budget`, `_can_retry_transient`) and coordinate cooldown state if scaling beyond one worker.

**Deliberate M3 Storage Boundary — No Full Conversation History:**
- Current capacity: Round 2 is completely stateless; Round 3 M3 deliberately constrains browser persistence to a minimal per-project snapshot (`project_id`, `name`, `schema_version`, `updated_at`, immutable `original_request`, `latest_clarification_response`, `previous_project_snapshot`, `current_project_snapshot`, and optional concise `change_summary`).
- Limit: BriefReady explicitly must NOT store an unlimited chronological chat transcript or message-by-message conversation archive (`ANTIGRAVITY.md` Section 4, M3 scope clarification).
- Scaling path: Retain only the baseline `original_request`, immediately `previous_project_snapshot` (for comparison/rollback), and `current_project_snapshot`; replace prior clarification stage data cleanly upon successful reconciliation.

## Dependencies at Risk

**Google Gemini API (`google-genai >=3.7.0,<4.0.0`) & Quota Limits (L4):**
- Risk: Free-tier quota exhaustion (`429` / `RESOURCE_EXHAUSTED`), transient unavailability (`503`), upstream timeouts (`504` / `DEADLINE_EXCEEDED`), and malformed structured JSON output can interrupt analysis—especially when `GEMINI_MODELS` is unconfigured locally. Round 3 M1 (conflict reasoning) and M3 (clarification reconciliation) increase reliance on structured Gemini extraction.
- Impact: Analysis or refinement calls fail or risk corrupting project state if AI output is trusted without validation.
- Migration plan: Maintain strict `extra="ignore"` Pydantic extraction schemas, deterministic post-verification against named sources (`original_request` / `latest_clarification_response`), configured multi-model fallback (`GEMINI_MODELS`), and snapshot rollback so failed AI calls never overwrite `current_project_snapshot`.

**Build-Time External Dependency on `fonts.googleapis.com`:**
- Risk: `next/font/google` in `frontend/src/app/layout.tsx` fails `next build` if `fonts.googleapis.com` is unreachable.
- Impact: CI/CD or sandboxed builds fail when offline.
- Migration plan: Ensure network access during build or bundle local font files if offline builds become mandatory.

## Missing Critical Features

**Multi-Passage Evidence & Conditional Conflict Analysis (Improvement 1 / L3):**
- Problem: Only a single `evidence_quote` string is supported per requirement, and zero conflict-detection schemas, services, or UI components exist. Contradictions across distant passages, conditional rules/exceptions (e.g., general free shipping vs. fee under ₹2,000 vs. premium members vs. appliance handling), and cross-stage conflicts cannot be detected or explained.
- Blocks: Milestone 1 completion, L3 acceptance tests, and cross-stage conflict reconciliation in Milestone 3.

**Impact-Based Decision Prioritisation (Improvement 2):**
- Problem: Intentionally omitted from Round 2 (verified by `test_round3_features_are_absent_from_clarification_and_brief_models` in `backend/tests/test_brief_builder.py`); no `HIGH` / `MEDIUM` / `LOW` scoring engine, `reason` / `risk_if_unresolved` fields, deterministic tie-breaking, or priority UI/exports exist.
- Blocks: Milestone 2 completion and ranked unresolved decision workflows.

**Latest-Stage Clarification Reconciliation & Persistent Multi-Project Workspace (Improvement 3 / L1 / L4):**
- Problem: No `POST /api/clarify` endpoint or `clarification_reconciler.py` service exists to reconcile `latest_clarification_response` against `original_request` and `previous_project_snapshot` (tracking `answered`, `partially_answered`, `unanswered`, `superseded`, `changed`, `new`, and conditional overrides like COD `< ₹2,000`). On the frontend, no IndexedDB storage (`frontend/src/lib/storage.ts`), project CRUD/switching, custom checklist tasks, or JSON import/export (`frontend/src/lib/project_io.ts`) exist.
- Blocks: Milestone 3 completion, browser persistence across refreshes, and iterative refinement workflows.

## Test Coverage Gaps

**Zero Frontend Component, Integration, or E2E Tests:**
- What's not tested: All React UI components (`BriefReadyWorkspace.tsx`, `RequestInputForm.tsx`, `OriginalRequestPanel.tsx`, `RequirementsBoard.tsx`, `RequirementCard.tsx`, `ClarificationQuestionsPanel.tsx`, `DeliverablesChecklistPanel.tsx`, `EditableBriefPanel.tsx`, `Header.tsx`, `ActionFeedbackBanner.tsx`) and `frontend/src/lib/api.ts` runtime type guards (`isAnalysisResponse`). Only 5 helper tests exist in `frontend/src/lib/export.test.mjs`.
- Files: `frontend/src/components/*.tsx`, `frontend/src/lib/api.ts`, `frontend/src/lib/export.test.mjs`
- Risk: UI regressions, state synchronization bugs, and broken client-side validation or error handling can ship undetected.
- Priority: High

**Unimplemented Round 3 Mandatory Test Matrix (`ANTIGRAVITY.md` Section 8):**
- What's not tested: Multi-passage evidence verification, adjacent/distant/conditional/exception/ambiguous conflict cases, `HIGH`/`MEDIUM`/`LOW` impact scoring and tie-breaking, domain-contextual `NOT_APPLICABLE` completeness suppression, clarification reconciliation (including the COD `₹2,000` conditional override scenario), multi-project IndexedDB isolation, untrusted JSON import rejection, and preservation of last known-good snapshot on failed AI calls.
- Files: `backend/tests/`, `frontend/src/lib/`
- Risk: Round 3 milestones cannot pass exit gates without dedicated unit, API, and workspace tests for L1–L4 and Improvements 1–3.
- Priority: High

**Windows Network-Isolated Sandbox Incompatibility for Starlette `TestClient`:**
- What's not tested in standard sandbox: `backend/tests/test_analyze_api.py` hangs inside Starlette `TestClient` / `anyio` `socketpair` in network-isolated Windows sandboxes (`ROUND3_BASELINE.md` Section 9), requiring `BypassSandbox: true` to execute the full 158-test backend suite.
- Files: `backend/tests/test_analyze_api.py`, `backend/tests/test_health.py`, `backend/tests/conftest.py`
- Risk: Automated checks run inside restricted sandboxes may falsely time out unless run with appropriate socket permissions.
- Priority: Low

---

*Concerns audit: 2026-12-10*
