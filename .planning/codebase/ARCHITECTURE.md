<!-- refreshed: 2026-12-11 -->
# Architecture

**Analysis Date:** 2026-12-11

## System Overview

```text
┌────────────────────────────────────────────────────────────────────────────┐
│                Frontend Client Workspace (Next.js / React)                 │
├──────────────────────┬──────────────────────────┬──────────────────────────┤
│  RequestInputForm    │  BriefReadyWorkspace     │  Review & Export Panels  │
│  `frontend/src/      │  `frontend/src/          │  `OriginalRequestPanel`  │
│   components/        │   components/            │  `RequirementsBoard`     │
│   RequestInputForm.  │   BriefReadyWorkspace.   │  `ClarificationQuestions │
│   tsx`               │   tsx`                   │   Panel`, `EditableBrief │
│                      │                          │   Panel`, `Deliverables  │
│                      │                          │   ChecklistPanel`        │
└──────────┬───────────┴────────────┬─────────────┴────────────┬─────────────┘
           │                        │                          │
           ▼                        ▼                          ▼
┌────────────────────────────────────────────────────────────────────────────┐
│              Client API & Export Utilities (`frontend/src/lib/`)           │
│     `api.ts` (validation, 60s timeout, runtime type guards) | `export.ts`  │
└───────────────────────────────────┬────────────────────────────────────────┘
                                    │ HTTPS / REST JSON (`POST /api/analyze`)
                                    ▼
┌────────────────────────────────────────────────────────────────────────────┐
│             Backend HTTP & Security Middleware (`backend/app/`)            │
│   `main.py` (TrustedHost, CORS, 64KB body cap, sanitized error handlers)   │
│   `api/analyze.py` (`POST /api/analyze`) | `api/health.py` (`GET /health`) │
└───────────────────────────────────┬────────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────────┐
│               Orchestration & Domain Pipeline (`services/`)                │
│  `analyzer.py` ─► `gemini_client.py` ─► `evidence_verifier.py`             │
│                      (untusted AI)       (deterministic quote & splits)    │
│                                              │                             │
│                                              ▼                             │
│                   `brief_builder.py` ◄── `completeness.py`                 │
│                    (questions, brief,     (12-dimension gap & exclusion    │
│                     deliverables)          checks)                         │
└───────────────────────────────────┬────────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────────┐
│             External AI Provider & Browser Outputs                         │
│   Google Gemini API (`google-genai`, structured JSON) | Clipboard / Files  │
└────────────────────────────────────────────────────────────────────────────┘
```

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| App Shell & Font Setup | Configures `Plus Jakarta Sans` and `Geist Mono`, metadata, and root HTML shell | `frontend/src/app/layout.tsx` |
| Page Entrypoint | Renders the client workspace at `/` | `frontend/src/app/page.tsx` |
| Workspace Coordinator | Owns ephemeral React state, abort control, section jump nav, and panel props | `frontend/src/components/BriefReadyWorkspace.tsx` |
| Typed API Client | Client-side validation, 60s `AbortController` fetch, `isAnalysisResponse` runtime guards | `frontend/src/lib/api.ts` |
| Export & Checklist Helpers | Plain-text/Markdown formatting, clipboard copy, Blob download, checklist math | `frontend/src/lib/export.ts` |
| FastAPI App Factory | Configures `TrustedHostMiddleware`, `CORSMiddleware`, body size cap, and error handlers | `backend/app/main.py` |
| Runtime Settings | Typed `BaseSettings` with `SecretStr` key, CSV list parsing, and fallback model order | `backend/app/core/config.py` |
| Route Handlers | Exposes `GET /health` and `POST /api/analyze` with `get_gemini_extractor` DI | `backend/app/api/health.py`, `backend/app/api/analyze.py` |
| Domain & API Contracts | Enforces Pydantic v2 schemas, `extra="forbid"`, and evidence/cross-ref invariants | `backend/app/schemas/brief.py` |
| Analysis Orchestrator | Validates configured length bounds and sequences extraction through brief assembly | `backend/app/services/analyzer.py` |
| Gemini Integration | Structured JSON extraction, model fallback, `429` cooldowns, bounded retries, error mapping | `backend/app/services/gemini_client.py` |
| Evidence Verifier | Deterministic Unicode/punctuation quote matching, compound splitting, reclassification guard | `backend/app/services/evidence_verifier.py` |
| Completeness Engine | 12-dimension applicability, exclusion pruning, and `req-gap-*` injection | `backend/app/services/completeness.py` |
| Brief & Deliverable Builder | Builds deduplicated questions, deliverable-eligible checklist, and confirmed-only brief | `backend/app/services/brief_builder.py` |

## Pattern Overview

**Overall:** Stateless two-tier client–server web application with a hybrid AI-extraction + deterministic-verification pipeline.

**Key Characteristics:**
- **Untrusted AI, Deterministic Truth:** Gemini outputs (`ExtractedAnalysisPayload`) are treated as untrusted (`extra="ignore"`) and never accepted as `CONFIRMED` until `verify_quote()` matches a verbatim substring in `original_request` (`backend/app/services/evidence_verifier.py`).
- **Dual-Enforced Invariants:** Evidence rules are enforced procedurally in `backend/app/services/evidence_verifier.py` and structurally via Pydantic `model_validator`s in `backend/app/schemas/brief.py` (`RequirementItem.enforce_evidence_invariants` and `AnalysisResponse.enforce_cross_references`).
- **Stateless MVP Boundary:** No database, authentication, or server-side session storage exists (`AGENTS.md` Section 10). All request state lives ephemerally in React client state (`frontend/src/components/BriefReadyWorkspace.tsx`).
- **Round 3 Roadmap Alignment:** Planned Round 3 extensions (multi-passage `EvidenceItem`, conflict analysis, deterministic impact scoring, `POST /api/clarify`, and IndexedDB minimal snapshot storage without full chat archiving) are specified in `ANTIGRAVITY.md` and audited in `ROUND3_BASELINE.md`, and are not yet implemented in `backend/app/` or `frontend/src/`.

## Layers

**Frontend Presentation Layer:**
- Purpose: Collects verbatim client requests, renders three-state requirements, highlights evidence quotes, supports Markdown brief editing, and drives copy/download actions.
- Location: `frontend/src/app/`, `frontend/src/components/`
- Contains: Next.js App Router layout/page (`layout.tsx`, `page.tsx`), styling (`globals.css`), and 10 UI components (`BriefReadyWorkspace.tsx` and child panels).
- Depends on: `frontend/src/lib/`, `frontend/src/types/brief.ts`
- Used by: End-user browser sessions.

**Frontend Domain Utility & Contract Layer:**
- Purpose: Mirrors backend contracts in TypeScript, validates input before network calls, checks untrusted JSON shapes at runtime, and formats exports.
- Location: `frontend/src/lib/`, `frontend/src/types/brief.ts`
- Contains: `api.ts`, `export.ts`, `useTimedFeedback.ts`, `brief.ts`.
- Depends on: Browser `fetch`, `AbortController`, `navigator.clipboard`, `Blob`/`URL.createObjectURL`, `process.env.NEXT_PUBLIC_API_BASE_URL`.
- Used by: `frontend/src/components/`.

**Backend HTTP & Security Middleware Layer:**
- Purpose: Hosts FastAPI routes with host allowlisting, explicit CORS, request byte limits, and sanitized JSON error responses.
- Location: `backend/app/main.py`, `backend/app/api/`
- Contains: `create_app()`, `enforce_max_body_size`, global exception handlers, `health_router`, `analyze_router`.
- Depends on: `backend/app/core/config.py`, `backend/app/schemas/brief.py`, `backend/app/services/`.
- Used by: Frontend HTTP client and health/OpenAPI consumers.

**Backend Schema & Invariant Layer:**
- Purpose: Defines strict API boundaries (`extra="forbid"`), untrusted AI extraction containers (`extra="ignore"`), and structural evidence invariants.
- Location: `backend/app/schemas/brief.py`, `backend/app/schemas/__init__.py`
- Contains: `RequirementStatus`, `EvidenceStatus`, `AnalysisRequest`, `RequirementItem`, `ReclassificationRequest`, `ClarificationQuestion`, `DeliverableItem`, `ProjectBrief`, `AnalysisResponse`, `ErrorResponse`, and `Extracted*` models.
- Depends on: Pydantic v2 (`pydantic`).
- Used by: `backend/app/api/`, `backend/app/services/`, `backend/app/main.py`.

**Backend AI Integration & Deterministic Service Layer:**
- Purpose: Encapsulates all business logic outside route handlers—Gemini structured extraction, deterministic quote verification, 12-dimension completeness evaluation, and confirmed-only brief/deliverable assembly.
- Location: `backend/app/services/`
- Contains: `analyzer.py`, `gemini_client.py`, `evidence_verifier.py`, `completeness.py`, `brief_builder.py`.
- Depends on: `backend/app/core/config.py`, `backend/app/schemas/brief.py`, `google-genai`, `anyio`, `httpx`.
- Used by: `backend/app/api/analyze.py`.

## Data Flow

### Primary Request Path (`POST /api/analyze`)

1. **Client Validation & Submission:** `RequestInputForm` validates input live via `validateClientRequest()` and submits on button click or `Ctrl/Cmd+Enter` (`frontend/src/components/RequestInputForm.tsx:31-50`).
2. **Typed Fetch & Abort Guard:** `BriefReadyWorkspace.handleAnalyze()` creates an `AbortController` (`frontend/src/components/BriefReadyWorkspace.tsx:84-101`) and calls `analyzeClientRequest()` in `frontend/src/lib/api.ts:182-279`, which applies a 60s timeout and `POST`s `{ client_request }` to `${NEXT_PUBLIC_API_BASE_URL}/api/analyze`.
3. **HTTP Security & Size Enforcement:** `TrustedHostMiddleware`, `CORSMiddleware`, and `enforce_max_body_size` inspect `Host`, `Origin`, `Content-Length`, and body bytes up to `settings.max_body_bytes` (default `65536`) (`backend/app/main.py:38-88`).
4. **Route & Schema Binding:** FastAPI validates the JSON body into `AnalysisRequest` (rejecting null bytes, `< 10` trimmed chars, `> 15000` chars, `< 5` non-space printable chars, and extra fields) and invokes `analyze_request()` (`backend/app/api/analyze.py:33-43`).
5. **Runtime Limit Check & AI Extraction:** `analyze_client_request()` verifies `settings.min_request_chars` / `settings.max_request_chars` (`backend/app/services/analyzer.py:44-61`) and calls `GeminiRequirementExtractor.extract()` (`backend/app/services/gemini_client.py:619-861`), which wraps `client_request` inside `<client_request>...</client_request>` (`gemini_client.py:114-120`) and requests structured JSON matching `ExtractedAnalysisPayload` with `temperature=0.0` and `AutomaticFunctionCallingConfig(disable=True)` (`gemini_client.py:319-328`).
6. **Deterministic Verification & Splitting:** `verify_requirements()` checks every `CONFIRMED`/`UNCLEAR` quote via `verify_quote()` using NFKC, combining-character clustering, curly-punctuation mapping, whitespace collapsing, casefolding, and word-boundary checks (`backend/app/services/evidence_verifier.py:133-227`). Unsupported `CONFIRMED` claims are downgraded to `UNCLEAR (UNSUPPORTED)`, `MISSING` quotes are stripped, and mixed platform/UI, capacity/scaling, or domain/hosting items are split (`evidence_verifier.py:245-391,422-578`).
7. **Completeness Evaluation:** `evaluate_completeness()` checks 12 software dimensions (`COMPLETENESS_DIMENSIONS`), prunes explicitly excluded `MISSING` items (e.g., excluded payments, delivery, or integrations), and emits synthetic `req-gap-*` `MISSING` requirements (`backend/app/services/completeness.py:1261-1374,1503-1570`).
8. **Question, Deliverable, and Brief Assembly:** `build_clarification_questions()` deduplicates and links questions strictly to in-scope `UNCLEAR`/`MISSING` items (`backend/app/services/brief_builder.py:212-320`). `build_project_brief()` filters deliverables via `is_deliverable_eligible()` (excluding budgets, timelines, preconditions, and exclusions), marks unresolved items `[To be confirmed]`, and renders deterministic Markdown (`brief_builder.py:323-502`).
9. **Response Validation & Client Rendering:** `AnalysisResponse.enforce_cross_references()` validates unique IDs and referential integrity (`backend/app/schemas/brief.py:241-270`). Frontend `isAnalysisResponse()` validates the JSON shape (`frontend/src/lib/api.ts:141-152`), and `BriefReadyWorkspace` stores the result in React state and renders all panels.

### Client-Side Review, Editing, and Export Flow

1. **Quote Inspection:** Clicking `Highlight in request` on a `RequirementCard` (`frontend/src/components/RequirementCard.tsx:89-95`) sets `highlightedQuote` in `BriefReadyWorkspace` (`frontend/src/components/BriefReadyWorkspace.tsx:165-173`) and highlights the matching span in `OriginalRequestPanel` (`frontend/src/components/OriginalRequestPanel.tsx:10-33`).
2. **Requirement Navigation:** Clicking `View requirement` in `ClarificationQuestionsPanel` (`frontend/src/components/ClarificationQuestionsPanel.tsx:134-140`) or `Source` in `DeliverablesChecklistPanel` (`frontend/src/components/DeliverablesChecklistPanel.tsx:163-169`) sets `highlightedRequirementId` and scrolls/focuses `#req-{id}` (`BriefReadyWorkspace.tsx:160-163`).
3. **Local Editing & Checklist Progress:** `EditableBriefPanel` edits `briefDraft` independently of `analysis.original_request` and offers `Restore generated brief` (`frontend/src/components/EditableBriefPanel.tsx:22-59,186-212`). `DeliverablesChecklistPanel` toggles `completed` flags via `toggleDeliverableById()` (`frontend/src/lib/export.ts:46-53`).
4. **Copy & Download:** Panels format text/Markdown via `export.ts` (`formatClarificationQuestionsText`, `formatDeliverablesText`) and call `copyTextToClipboard()` or `downloadTextFile()`, displaying timed status/alert banners via `useTimedFeedback()` (`frontend/src/lib/useTimedFeedback.ts:6-32`).

**State Management:**
- Workspace state (`requestText`, `analysis`, `briefDraft`, `deliverables`, `highlightedQuote`, `highlightedRequirementId`, `isLoading`, `errorMessage`, `errorDetails`) is held solely in React `useState` inside `BriefReadyWorkspace` (`frontend/src/components/BriefReadyWorkspace.tsx:39-48`). Refreshing or resetting (`handleResetWorkspace`) clears all client state; the backend retains no project data between requests.

## Key Abstractions

**Strict API Contracts vs. Untrusted AI Containers:**
- Purpose: Isolate untrusted LLM JSON from verified API responses.
- Examples: `backend/app/schemas/brief.py` (`ExtractedAnalysisPayload` uses `extra="ignore"`; `AnalysisRequest`, `RequirementItem`, `AnalysisResponse`, and `ErrorResponse` use `extra="forbid"`).
- Pattern: Boundary validation with Pydantic v2 `@model_validator(mode="after")` cross-reference invariants.

**Deterministic Quote Verifier (`verify_quote` & `_normalize_with_spans`):**
- Purpose: Guarantee that every `VERIFIED` quote exists verbatim in `original_request` despite Unicode/punctuation/whitespace differences from LLM output.
- Examples: `backend/app/services/evidence_verifier.py:133-227`.
- Pattern: Character-cluster span mapping (`list[tuple[int, int]]`) + word-boundary assertion returning `original_request[orig_start:orig_end]`.

**Multi-Model Resilience & Cooldown Registry:**
- Purpose: Survive Gemini `429` rate limits, `503`/`504`/connection errors, and malformed JSON within a bounded request deadline.
- Examples: `backend/app/services/gemini_client.py:148-209,523-861`.
- Pattern: Thread-safe `ModelCooldownRegistry` keyed by `(sha256(api_key)[:16], model_name)`, bounded `anyio.fail_after` deadline propagation, single transient retry (`max_transient_retries=1`), and single invalid-output model fallback (`max_invalid_output_fallbacks=1`).

**12-Dimension Completeness Framework:**
- Purpose: Detect domain-relevant missing decisions without flagging explicitly excluded capabilities.
- Examples: `backend/app/services/completeness.py:1261-1374,1503-1570`.
- Pattern: Declarative `CompletenessDimension` tuples pairing `is_applicable`, `is_covered`, and optional `question_builder` callables.

**Runtime-Guarded Frontend Fetch Client:**
- Purpose: Prevent malformed server payloads or hung network requests from crashing UI state.
- Examples: `frontend/src/lib/api.ts:84-161,182-279`.
- Pattern: TypeScript type predicates (`isAnalysisResponse`, `isErrorResponse`) + `AbortController` timeout + typed `ApiClientError`.

## Entry Points

**Frontend Root Page:**
- Location: `frontend/src/app/page.tsx` (wrapped by `frontend/src/app/layout.tsx`)
- Triggers: Browser navigation to `/` (Next.js App Router).
- Responsibilities: Renders `<BriefReadyWorkspace />` as the single-page client workspace.

**Backend ASGI Application:**
- Location: `backend/app/main.py` (`app = create_app()`)
- Triggers: Uvicorn/ASGI server startup and incoming HTTP requests (`GET /health`, `POST /api/analyze`, `GET /docs`, `GET /openapi.json`).
- Responsibilities: Registers security middleware, exception handlers, and `api_router` (`backend/app/api/__init__.py`).

## Architectural Constraints

- **Async / Concurrency Model:** FastAPI handles requests asynchronously on the ASGI event loop; `GeminiRequirementExtractor` uses `client.aio` inside `anyio.fail_after` and `anyio.CancelScope(shield=True)` for transport cleanup (`backend/app/services/gemini_client.py:91-111,571-577`). `ModelCooldownRegistry` uses `threading.Lock` (`gemini_client.py:153`). Next.js sets `experimental.turbopackPluginRuntimeStrategy: "forceWorkerThreads"` in `frontend/next.config.ts:7-9`.
- **Global / Module-Level State:**
  - `backend/app/services/gemini_client.py:199`: `_DEFAULT_MODEL_COOLDOWN_REGISTRY` is a process-local singleton (not shared across multiple server workers).
  - `backend/app/core/config.py:88-91`: `get_settings()` uses `@lru_cache` to cache `Settings`.
  - `backend/app/main.py:152`: module-level `app = create_app()` instance.
- **Circular Imports:** None detected; dependencies form a strict DAG (`api -> services -> schemas`, `services -> core`, `components -> lib -> types`).
- **Stateless MVP Scope Constraint:** Per `AGENTS.md` Section 10 and 12.3, Round 2 prohibits authentication, persistent databases, and autonomous client messaging. Planned Round 3 persistence (`ANTIGRAVITY.md` Section 4) is explicitly scoped to browser-local storage with only baseline + latest clarification + previous/current snapshot (no full chat history archive).
- **Dormant Reclassification Path:** `ReclassificationRequest` (`backend/app/schemas/brief.py:135-176`) and `verify_reclassification()` (`backend/app/services/evidence_verifier.py:581-627`) exist and are unit-tested, but no API route or UI control exposes them yet.

## Anti-Patterns

### Accepting Unverified AI Claims or Paraphrased Quotes

**What happens:** An LLM returns a `CONFIRMED` item with an invented, paraphrased, or missing `evidence_quote`, or a `MISSING` item with a fabricated quote.
**Why it's wrong:** Violates core BriefReady evidence rules (`AGENTS.md` Section 4) and misleads developers into treating AI assumptions as client commitments.
**Do this instead:** Route all AI candidates through `verify_requirements()` (`backend/app/services/evidence_verifier.py:422-578`) and validate outputs with `RequirementItem.enforce_evidence_invariants()` (`backend/app/schemas/brief.py:102-132`).

### First-Occurrence Substring Highlighting (`indexOf`)

**What happens:** `renderHighlightedText()` (`frontend/src/components/OriginalRequestPanel.tsx:10-33`) uses `text.indexOf(quote)`, highlighting only the first match even if the phrase appears multiple times, and cannot distinguish multiple sources.
**Why it's wrong:** Ambiguous highlighting misattributes evidence when phrases repeat across a long request or across clarification stages.
**Do this instead:** Track deterministic character offsets (`start_offset`, `end_offset`) and `source_id` during verification (planned for Round 3 M1 per `ROUND3_BASELINE.md` Section 10 & 13) rather than searching by plain string on the client.

### Buffering Chunked Bodies Before Checking Limits

**What happens:** `enforce_max_body_size` (`backend/app/main.py:51-88`) reads `await request.body()` into memory before checking `len(body) > max_bytes` when a `POST`/`PUT`/`PATCH` request omits `Content-Length` (e.g., chunked transfer encoding).
**Why it's wrong:** Allows oversized chunked payloads to buffer up to ASGI limits before returning HTTP 413 (`ROUND3_BASELINE.md` Section 10).
**Do this instead:** Stream-count incoming body chunks or enforce upstream proxy/ASGI body caps in addition to the middleware check.

### Placing Business Logic in Routes or UI Components

**What happens:** Embedding domain rules (completeness heuristics, deliverable filtering, export formatting) directly in FastAPI route handlers or React JSX components.
**Why it's wrong:** Violates `AGENTS.md` Sections 7 and `ANTIGRAVITY.md` Section 6 maintainability rules and prevents unit testing without HTTP/DOM harnesses.
**Do this instead:** Keep FastAPI routes (`backend/app/api/analyze.py`) thin and place domain rules in `backend/app/services/*` and pure client utilities in `frontend/src/lib/*`.

## Error Handling

**Strategy:** Fail-safe boundary translation with zero secret or stack-trace leakage.

**Patterns:**
- **Backend Exception Handlers (`backend/app/main.py:90-146`):** Translates `RequestValidationError` and `RequestLimitValidationError` to HTTP `422` (`error_code="validation_error"`), `GeminiIntegrationError` to its mapped HTTP status (`429`, `502`, `503`, `504`), `HTTPException` to `ErrorResponse`, and unhandled exceptions to sanitized HTTP `500` (`error_code="internal_error"`).
- **Gemini Error Mapping (`backend/app/services/gemini_client.py:387-520`):** Maps SDK/network failures into `GeminiIntegrationError` (`ai_not_configured` `503`, `rate_limited` `429`, `ai_timeout` `504`, `ai_response_invalid` `502`, `ai_service_unavailable` `502`), scrubbing `GEMINI_API_KEY` via `_sanitize_provider_text()`.
- **Frontend Error Normalization (`frontend/src/lib/api.ts:31-50,163-279`):** Wraps HTTP errors, non-JSON payloads, runtime shape mismatches, `AbortError` timeouts, and network failures into `ApiClientError`, rendered inline in `RequestInputForm.tsx:117-132`.

## Cross-Cutting Concerns

- **Logging:** Standard Python `logging` in `backend/app/main.py`, `backend/app/services/analyzer.py`, and `backend/app/services/gemini_client.py` logs structured stage/key-value metadata (`request_id`, `elapsed_ms`, `model`, `error_category`) while excluding client request bodies and redacting secrets.
- **Validation:** Symmetric request-length validation on client (`frontend/src/lib/api.ts:58-82`) and server (`backend/app/schemas/brief.py:48-72` + `backend/app/services/analyzer.py:28-41`), plus runtime response validation (`isAnalysisResponse` on client, `AnalysisResponse` on server).
- **Security & Prompt-Injection Defense:** `GEMINI_API_KEY` is isolated server-side as `SecretStr`; CORS forbids `*` and disables credentials; `TrustedHostMiddleware` enforces `allowed_hosts`; untrusted client text is wrapped in `<client_request>...</client_request>` with Gemini function calling disabled (`AutomaticFunctionCallingConfig(disable=True)`).
- **Accessibility & Motion Preferences:** Semantic landmarks, `aria-live` status/alert banners (`ActionFeedbackBanner.tsx`, `OriginalRequestPanel.tsx`, `RequestInputForm.tsx`), keyboard submit (`Ctrl/Cmd+Enter`), `focus-visible` rings, and `prefers-reduced-motion` handling in both `frontend/src/app/globals.css:19-23` and `frontend/src/components/BriefReadyWorkspace.tsx:25-31`.

---

*Architecture analysis: 2026-12-11*
