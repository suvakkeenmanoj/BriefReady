# BriefReady — Round 3 Baseline & Repository Audit (Milestone 0)

**Date:** 2026-12-10
**Branch:** `round3-development` (HEAD `f305ec5`, clean working tree)
**Remote:** `https://github.com/suvakkeenmanoj/BriefReady.git`
**Audit Scope:** Full read-only inspection of `backend/`, `frontend/`, root configuration, documentation, tests, and environment/deployment setup (excluding `node_modules`, `.next`, `.venv`, `__pycache__`, `build`, `dist`). No application code was modified.

---

## 1. Actual Project Architecture

BriefReady is a **stateless client–server web application** split into two independently hosted tiers:

1. **Frontend (`frontend/`)**: Next.js `16.5.0` (App Router, Turbopack), React `19.3.1`, TypeScript `5`, Tailwind CSS `4.3.3`. All workspace state currently lives ephemerally in React client state (`BriefReadyWorkspace.tsx`), communicating with the backend over REST (`fetch` to `${NEXT_PUBLIC_API_BASE_URL}/api/analyze`).
2. **Backend (`backend/`)**: Python `3.12.10`, FastAPI `>=0.165.0`, Pydantic v2 (`>=2.9.0`), `pydantic-settings`, and `google-genai` (`>=3.7.0,<4.0.0`). It exposes `GET /health`, OpenAPI/Swagger (`GET /docs`, `GET /openapi.json`), and `POST /api/analyze`.
3. **AI & Deterministic Pipeline (`backend/app/services/`)**:
   - Untrusted client text is wrapped in `<client_request>...</client_request>` delimiters and sent to Google Gemini with structured JSON output (`ExtractedAnalysisPayload`).
   - Deterministic Python services (`evidence_verifier.py`, `completeness.py`, `brief_builder.py`) verify verbatim quotes, prune excluded capabilities, add synthetic `req-gap-*` `MISSING` items across 12 software dimensions, link deduplicated clarification questions, and assemble a confirmed-only `ProjectBrief` and `DeliverableItem` checklist.

---

## 2. Backend Folder Structure and Assessment

```text
backend/
├── .env                          # Local runtime env (contains GEMINI_API_KEY, GEMINI_MODEL)
├── .env.example                  # Documented env var template
├── pyproject.toml                # Pytest configuration (testpaths=["tests"], pythonpath=["."], addopts="-v")
├── requirements.txt              # Runtime + pytest dependencies
├── app/
│   ├── __init__.py
│   ├── main.py                   # FastAPI factory create_app(), TrustedHost, CORS, max body size, error handlers
│   ├── api/
│   │   ├── __init__.py           # Registers health_router and analyze_router
│   │   ├── health.py             # GET /health
│   │   └── analyze.py            # POST /api/analyze + get_gemini_extractor DI
│   ├── core/
│   │   ├── __init__.py
│   │   └── config.py             # Settings (BaseSettings, SecretStr, CSV validators, resolved_gemini_models)
│   ├── schemas/
│   │   ├── __init__.py
│   │   └── brief.py              # API + domain Pydantic v2 schemas and cross-reference invariants
│   └── services/
│       ├── __init__.py
│       ├── analyzer.py           # analyze_client_request orchestration & runtime length checks
│       ├── gemini_client.py      # GeminiRequirementExtractor, ModelCooldownRegistry, fallback/retry/error mapping
│       ├── evidence_verifier.py  # verify_quote, verify_requirements, verify_reclassification, compound splitters
│       ├── completeness.py       # 12-dimension completeness & exclusion framework (1,570 lines)
│       └── brief_builder.py      # build_clarification_questions, is_deliverable_eligible, build_project_brief
└── tests/
    ├── __init__.py
    ├── conftest.py               # test_settings, app, client fixtures; autouse cooldown reset
    ├── test_analyze_api.py       # API integration tests with mocked Gemini client
    ├── test_brief_builder.py     # Brief, deliverable eligibility, and question linking tests
    ├── test_completeness.py      # Cross-domain completeness & exclusion tests (~94.5 KB)
    ├── test_config.py            # .env resolution, env precedence, GEMINI_MODELS parsing
    ├── test_evidence_verifier.py # Quote normalization, word boundaries, splitting, reclassification
    ├── test_gemini_client.py     # Retries, fallback, 429 cooldowns, secret redaction, timeout budgets
    ├── test_health.py            # /health, CORS, 413 body limit, SecretStr masking, sanitized 500
    └── test_schemas.py           # Validation bounds, evidence invariants, cross-references
```

### Assessment
- **Strengths**: Clean separation of routes (`api/`), strict contracts (`schemas/`), configuration (`core/`), and domain logic (`services/`). Evidence integrity invariants are enforced both procedurally (`evidence_verifier.py`) and structurally via Pydantic `model_validator`s (`brief.py`). Gemini resilience (`gemini_client.py`) has solid timeout budgeting, secret redaction, and mocked test coverage.
- **Weaknesses**:
  - `completeness.py` (1,570 lines) relies heavily on brittle regex heuristics for applicability, exclusion parsing, and coverage detection.
  - `evidence_verifier.py` supports only a single `evidence_quote` string per requirement without source IDs, multi-passage arrays, or character offsets.
  - No conflict detection, impact scoring, or clarification-stage reconciliation services exist.
  - `ReclassificationRequest` and `verify_reclassification` exist in schemas/services but have no API route.

---

## 3. Frontend Folder Structure and Assessment

```text
frontend/
├── .env.example                      # NEXT_PUBLIC_API_BASE_URL template
├── .env.local                        # Local API URL (http://127.0.0.1:8000)
├── .gitignore
├── AGENTS.md                         # Next.js 16.5 agent rule notice
├── eslint.config.mjs                 # eslint-config-next/core-web-vitals + typescript
├── next.config.ts                    # cacheComponents, partialPrefetching, turbopack rules
├── next-env.d.ts
├── package.json                      # Next 16.5.0, React 19.3.1, Tailwind 4.3.3, TS 5
├── package-lock.json
├── tsconfig.json                     # strict: true, bundler resolution, @/* -> ./src/*
├── public/                           # Static SVG assets
└── src/
    ├── app/
    │   ├── favicon.ico
    │   ├── globals.css               # Tailwind v4 theme variables & reduced-motion scroll rules
    │   ├── layout.tsx                # Plus Jakarta Sans & Geist Mono via next/font/google
    │   └── page.tsx                  # Renders <BriefReadyWorkspace />
    ├── components/
    │   ├── ActionFeedbackBanner.tsx  # Accessible status/alert banner
    │   ├── BriefReadyWorkspace.tsx   # Main client state container & layout (311 lines)
    │   ├── ClarificationQuestionsPanel.tsx # Linked questions list + Copy / .txt download
    │   ├── DeliverablesChecklistPanel.tsx  # Progress bar, checkboxes, Copy / .txt download
    │   ├── EditableBriefPanel.tsx    # Summary/scope/unresolved cards + Markdown editor + Copy/.md download
    │   ├── Header.tsx                # Brand header + "Start new request" reset button
    │   ├── OriginalRequestPanel.tsx  # Sticky verbatim request view + quote highlight + warnings list
    │   ├── RequestInputForm.tsx      # Textarea, live validation, char counter, Ctrl/Cmd+Enter submit
    │   ├── RequirementCard.tsx       # Requirement card with status/evidence badges & quote button
    │   └── RequirementsBoard.tsx     # Three-state grouping (Confirmed, Unclear, Missing)
    ├── lib/
    │   ├── api.ts                    # Typed fetch client, client validation, runtime type guards, 60s timeout
    │   ├── export.ts                 # Brief/question/deliverable formatters, clipboard, file download
    │   ├── export.test.mjs           # 5 unit tests for export/checklist helpers
    │   └── useTimedFeedback.ts       # Auto-clearing feedback banner hook
    └── types/
        └── brief.ts                  # TypeScript interfaces mirroring backend Round 2 schemas
```

### Assessment
- **Strengths**: Clean TypeScript types with runtime response-shape guards (`isAnalysisResponse`), accessible keyboard/ARIA markup, `prefers-reduced-motion` support, clean visual hierarchy, and strict no-secret client configuration.
- **Weaknesses**:
  - Single-screen, ephemeral React state only — refreshing the page destroys all work.
  - No project switcher, no browser persistence (IndexedDB/`localStorage`), no clarification submission UI, no requirement reclassification controls, no conflict cards, no priority badges, no custom checklist items, and no JSON import/export.
  - Zero component/integration tests (only `export.test.mjs` covering 5 helper tests).

---

## 4. Existing API Endpoints and Schemas

### Endpoints

| Method & Path | Request Model | Response Model | Error Statuses | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `GET /health` | — | `HealthResponse` | — | Returns `status`, `app_name`, `environment` |
| `GET /docs` | — | Swagger UI HTML | — | FastAPI OpenAPI docs |
| `GET /openapi.json` | — | OpenAPI JSON | — | OpenAPI schema (`['/health', '/api/analyze']`) |
| `POST /api/analyze` | `AnalysisRequest` | `AnalysisResponse` | `400`, `413`, `422`, `429`, `502`, `503`, `504`, `500` | Full Round 2 analysis pipeline |

### Backend Pydantic Schemas (`backend/app/schemas/brief.py`)
- **Enums**:
  - `RequirementStatus`: `"CONFIRMED" | "UNCLEAR" | "MISSING"`
  - `EvidenceStatus`: `"VERIFIED" | "UNSUPPORTED" | "NOT_APPLICABLE"`
- **`AnalysisRequest`** (`extra="forbid"`): `client_request: str` (no null bytes, `>= 10` non-whitespace chars, `<= 15000` total chars, `>= 5` printable non-space chars; preserved verbatim).
- **`RequirementItem`** (`extra="forbid"`): `id`, `title`, `description`, `status`, `evidence_quote: str | None`, `evidence_status`, `evidence_note: str | None`. Enforces:
  - `CONFIRMED` -> `evidence_status == VERIFIED` and non-empty `evidence_quote`.
  - `UNCLEAR` -> `VERIFIED` (with quote) or `UNSUPPORTED` (quote must be `None`); forbids `NOT_APPLICABLE`.
  - `MISSING` -> `evidence_quote is None` and `evidence_status == NOT_APPLICABLE`.
- **`ReclassificationRequest`** (`extra="forbid"`): `item: RequirementItem`, `target_status: RequirementStatus` (blocks promoting `UNSUPPORTED` or `MISSING` to `CONFIRMED`).
- **`ClarificationQuestion`** (`extra="forbid"`): `id`, `question`, `target_item_id`, `target_status` (`UNCLEAR | MISSING`), `rationale: str | None`.
- **`DeliverableItem`** (`extra="forbid"`): `id`, `title`, `description`, `source_requirement_id`, `completed: bool = False`.
- **`ProjectBrief`** (`extra="forbid"`): `summary`, `confirmed_scope: list[str]`, `unresolved_decisions: list[str]`, `deliverables: list[DeliverableItem]`, `rendered_markdown`.
- **`AnalysisResponse`** (`extra="forbid"`): `original_request`, `requirements`, `clarification_questions`, `project_brief`, `warnings`. Enforces unique requirement IDs, valid question `target_item_id`/`target_status` matches, and deliverables referencing only `CONFIRMED` requirements.
- **`ErrorResponse`** (`extra="forbid"`): `error_code`, `message`, `details: list[str]`.
- **Untrusted AI Extraction Containers** (`extra="ignore"`): `ExtractedAnalysisPayload`, `ExtractedRequirementCandidate`, `ExtractedClarificationCandidate`.

Frontend TypeScript types in `frontend/src/types/brief.ts` mirror `AnalysisRequest`, `AnalysisResponse`, `RequirementItem`, `ClarificationQuestion`, `DeliverableItem`, `ProjectBrief`, and `ErrorResponse` accurately.

---

## 5. Existing Working Functionality

Verified against code and tests:
1. **Verbatim Request Handling & Input Validation**: Client input is validated identically on client and server without mutating whitespace or formatting.
2. **Structured Gemini Extraction + Multi-Model Resilience**: `GeminiRequirementExtractor` supports `GEMINI_MODELS` (comma-separated fallback list) and `GEMINI_MODEL`, `ThinkingLevel.LOW` for `gemini-3*`, per-model `429` cooldown via `ModelCooldownRegistry` (when `> 1` model configured), bounded retries (`max_transient_retries=1`) on `503`/`504`/connection errors within remaining deadline, 1 fallback on invalid structured JSON, and fail-fast on `400`/`401`/`403`.
3. **Deterministic Quote Verification**: `verify_quote()` performs NFKC + combining-char + curly-punctuation + whitespace-collapsing + casefold normalization with original span tracking and word-boundary checks, returning the exact original substring. Unsupported `CONFIRMED` claims are downgraded to `UNCLEAR (UNSUPPORTED)` with warnings; `MISSING` items strip fabricated quotes.
4. **Compound Clause Splitting**: `verify_requirements()` deterministically splits mixed platform+UI, capacity+scaling, and domain-owned+hosting-undecided clauses into separate `CONFIRMED` and `UNCLEAR`/`MISSING` items.
5. **12-Dimension Completeness & Exclusion Pruning**: `completeness.py` checks 12 software dimensions, applies domain triggers (e.g., portfolio, backend-only, healthcare, SaaS, food delivery, e-commerce), strips comparative references (`simpler than Shopify`) and non-physical delivery idioms (`software delivery`), prunes explicitly excluded capabilities (`no online payments`, `not part of the current scope`), and emits synthetic `req-gap-*` items strictly as `MISSING`.
6. **Confirmed-Only Brief & Deliverables**: `brief_builder.py` excludes constraints/preconditions/exclusions/out-of-scope items from deliverables via `is_deliverable_eligible()`, marks unresolved items `[To be confirmed]`, and links clarification questions only to in-scope `UNCLEAR`/`MISSING` items.
7. **Frontend Review & Export Workspace**: Displays three-state requirements, verification warnings, click-to-highlight quotes in `OriginalRequestPanel`, jump-to-requirement navigation, live Markdown brief editing with restore, interactive deliverables progress checklist, and Copy / Download (`.md`, `.txt`).

---

## 6. Incomplete Functionality

Verified absent or unexposed in the codebase:
1. **Human Reclassification UI & Endpoint**: `ReclassificationRequest` and `verify_reclassification()` exist in the backend, but no FastAPI route exposes reclassification and no UI controls exist on `RequirementCard`.
2. **Multi-Passage Evidence & Source Traceability**: Only a single `evidence_quote: str | None` exists; no `source_id`, passage array, or character offsets exist.
3. **Conflict & Conditional Rule Analysis**: Zero implementation in backend schemas, services, or frontend.
4. **Impact-Based Prioritisation (HIGH/MEDIUM/LOW)**: Intentionally omitted in Round 2 (verified by `test_round3_features_are_absent_from_clarification_and_brief_models`); no scoring engine, reason/risk fields, or priority UI exist.
5. **Latest-Stage Clarification Reconciliation**: No endpoint or service accepts a new clarification response against a previous snapshot to track `answered` / `partially_answered` / `unanswered` / `superseded` / `new` / `changed` states.
6. **Multi-Project Browser Workspace & Persistence**: No IndexedDB/`localStorage` persistence, project CRUD/switching, custom checklist tasks, or JSON export/import.

---

## 7. Round 2 Limitations Assessment (L1–L4)

### L1 — Evidence-to-Question Reconciliation Is Incomplete
- **Observed Root Causes in Code**:
  - `completeness.py` checks coverage using keyword/regex patterns (`_budget_covered`, `_timeline_covered`, `_users_roles_covered`, etc.) plus `category_by_id`. If the client conveys a decision using phrasing outside the regexes and Gemini omits `category` or classifies differently, `evaluate_completeness()` still injects a synthetic `req-gap-*` item.
  - `build_clarification_questions()` deduplicates only by `target_item_id` and exact normalized question string (`_normalize_question_key()`). Semantic duplicates across an extracted `UNCLEAR`/`MISSING` item and a synthetic `req-gap-*` item—or across overlapping extracted items—are not suppressed if their wording differs.
  - There is no cross-stage reconciliation against a later clarification response, and `verify_requirements()` verifies against `original_request` only.
- **Required R3 Fix**: Build a canonical reconciled requirement representation, semantically map evidence/clarifications before emitting gaps/questions, and suppress duplicate or already-answered questions.

### L2 — Completeness Accuracy Is Limited
- **Observed Root Causes in Code**:
  - 7 of 12 dimensions in `COMPLETENESS_DIMENSIONS` use `_always_applicable` regardless of project domain (e.g., `maintenance_support`, `acceptance_criteria`, `infrastructure_hosting`, `users_roles`).
  - `_users_roles_covered()` requires `distinct_role_groups >= 2` unless `_ROLE_MODEL_EXPLICIT_RE` or `_is_confirmed_portfolio_single_owner()` matches, which can misclassify valid single-role systems (e.g., internal single-role tools).
  - Applicability uses regex signals in `_active_trigger_context()`, lacking structured domain/context profiling, explicit internal `NOT_APPLICABLE` distinction, and per-finding explanations of *why* the decision matters in context.
- **Required R3 Fix**: Make applicability and coverage context-aware and evidence-aware across domains (e-commerce, booking/healthcare, SaaS, internal tools, portfolio, API/CLI), attach context-grounded explanations, and preserve public compatibility.

### L3 — Complex Conflict Understanding Is Limited
- **Observed Root Causes in Code**:
  - No conflict detection logic or data model exists anywhere in the repository.
  - Distant contradictory passages, conditional overlaps/exceptions (e.g., general free shipping vs. fee under ₹2,000 vs. premium members vs. appliance handling), and cross-stage contradictions (original request vs. latest clarification) are unhandled.
- **Required R3 Fix**: Implement Improvement 1 (source-aware multi-passage evidence, conflict/conditional/exception classification, structured explanations, and focused clarification links).

### L4 — External AI Dependency and Reliability
- **Observed Current State**:
  - `gemini_client.py` already handles `429` cooldowns (multi-model), bounded `503`/`504`/network retries, single invalid-JSON fallback, fail-fast `400`/`401`/`403`, and sanitized `ErrorResponse` mapping.
- **Remaining Gaps**:
  - Local `backend/.env` only configures `GEMINI_MODEL=gemini-3.5-flash-lite` with `GEMINI_MODELS` unset, leaving fallback and `429` cooldown disabled (`use_cooldown = len(configured_models) > 1`) unless `GEMINI_MODELS` is set.
  - No persistent project snapshot exists yet, so failed refinement calls cannot yet be proven to preserve last known-good saved state.
  - Clarification reconciliation (`M3`) and conflict reasoning (`M1`) need the same strict Pydantic validation, deterministic post-verification, and failure isolation so failed AI calls never overwrite or fabricate state.

---

## 8. Round 3 Implementation Gaps

| Improvement | Current State | Gaps to Implement |
| :--- | :--- | :--- |
| **Improvement 1: Advanced Evidence Intelligence & Conditional Conflict Analysis** | Single `evidence_quote` per item; no source IDs/offsets; no conflict model or detector. | Source-aware `EvidenceItem` (`source_id`, `quote`, `start_offset`, `end_offset`, `verification_status`); multi-passage support on requirements; deterministic + AI-assisted conflict analyzer distinguishing `CONTRADICTION`, `CONDITIONAL_OVERLAP`, `POSSIBLE_CONFLICT`, and compatible rules; conflict resolution status (`UNRESOLVED`, `RESOLVED`, `NEEDS_REVIEW`) & linked questions; UI conflict panel and multi-source highlighting. |
| **Improvement 2: Impact-Based Decision Prioritisation** | Explicitly excluded in Round 2; no impact fields or scoring rules. | Deterministic, transparent scoring engine over scope, budget/cost, timeline, technical architecture, and operational risk producing `HIGH` / `MEDIUM` / `LOW`, context-grounded `reason`, `risk_if_unresolved`, deterministic ordering/tie-breaking, and exclusion of `CONFIRMED` items; UI priority badges, sorting, and reason/risk display. |
| **Improvement 3: Interactive Client Clarification & Persistent Project Refinement Workspace** | Stateless backend; ephemeral React state; no project workspace or clarification loop. | **Deliberate minimal storage model (NO full chat archive)**: `project_id`, `name`, `schema_version`, `updated_at`, `original_request` (immutable), `latest_clarification_response`, `previous_project_snapshot` (comparison/rollback only), `current_project_snapshot`, and concise `change_summary`. Backend `POST /api/clarify` (or refinement endpoint) reconciling latest response against original + previous snapshot (detecting conflicts, conditional overrides, answered/partially answered/unanswered/superseded questions, new requirements, and synchronizing brief/priorities/completeness/checklist). Frontend IndexedDB project store (with atomic transactions and fallback/error safety), project CRUD/switcher, custom checklist tasks, Markdown/plain-text export, and untrusted JSON import/export with schema/size/version/duplicate-ID validation. |

---

## 9. Existing Test Results

All checks were executed without modifying any code or configuration.

| Check | Command | Environment | Exact Result |
| :--- | :--- | :--- | :--- |
| **Backend Unit Check (no `TestClient`)** | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py -v` | Standard Sandbox | **14 passed in 0.07s** (exit 0) |
| **Backend Full Suite** | `cd backend; .\.venv\Scripts\python.exe -m pytest -v` | Standard Sandbox | Hung on `tests/test_analyze_api.py::test_analyze_endpoint_runs_full_pipeline_and_preserves_original_request` (Starlette `TestClient` / `anyio` `socketpair` blocked in Windows network-isolated sandbox; cancelled task) |
| **Backend Full Suite** | `cd backend; .\.venv\Scripts\python.exe -m pytest -v` | `BypassSandbox: true` | **158 passed in 3.75s** across all 8 test files (exit 0) |
| **Health & OpenAPI Verification** | `cd backend; .\.venv\Scripts\python.exe -c "from fastapi.testclient import TestClient; ..."` | `BypassSandbox: true` | `health: 200 {'status': 'ok', 'app_name': 'BriefReady API', 'environment': 'development'}`, `docs: 200`, `openapi paths: ['/health', '/api/analyze']` (exit 0) |
| **Frontend Lint** | `cd frontend; npm run lint` | Standard Sandbox | **Passed** (0 errors, exit 0) |
| **Frontend Typecheck** | `cd frontend; npx tsc --noEmit` | Standard Sandbox | **Passed** (0 errors, exit 0) |
| **Frontend Unit Tests** | `cd frontend; node --experimental-strip-types --test src/lib/export.test.mjs` | Standard Sandbox | **5 passed, 0 failed** in 181.75ms (exit 0; emits `MODULE_TYPELESS_PACKAGE_JSON` warning) |
| **Frontend Production Build** | `cd frontend; npm run build` | Standard Sandbox | **Failed** — Turbopack `next/font/google` failed to fetch `Geist Mono` and `Plus Jakarta Sans` from `fonts.googleapis.com` in offline sandbox |
| **Frontend Production Build** | `cd frontend; npm run build` | `BypassSandbox: true` | **Passed** — Compiled in 879ms, TypeScript in 2.2s, 4/4 static pages in 255ms; static routes `/` and `/_not-found` (exit 0) |

---

## 10. Known Bugs and Technical Debt

1. **Quote Highlighting Fragility (`frontend/src/components/OriginalRequestPanel.tsx`)**: `renderHighlightedText()` uses `text.indexOf(quote)`, which highlights only the first occurrence if a phrase appears multiple times, and has no support for multi-source highlighting (`original_request` vs. `latest_clarification_response`) or character offsets.
2. **Dead Reclassification Code (`backend/app/schemas/brief.py`, `backend/app/services/evidence_verifier.py`)**: `ReclassificationRequest` and `verify_reclassification()` are implemented and unit-tested, but never wired into any FastAPI route or frontend component.
3. **Single-Model Local Config (`backend/.env`)**: Only `GEMINI_MODEL=gemini-3.5-flash-lite` is set while `GEMINI_MODELS` is unset, meaning multi-model fallback and `ModelCooldownRegistry` (`use_cooldown = len(configured_models) > 1`) are inactive in local runs unless configured.
4. **In-Memory Process-Local Cooldown Registry (`backend/app/services/gemini_client.py`)**: `_DEFAULT_MODEL_COOLDOWN_REGISTRY` is per-process memory; multi-worker deployments will not share cooldown state.
5. **Client Re-Instantiation per Attempt (`backend/app/services/gemini_client.py`)**: `_invoke_model_with_retries` creates and closes a new `genai.Client` on each retry/model attempt.
6. **Chunked Request Body Buffering (`backend/app/main.py`)**: `enforce_max_body_size` checks `Content-Length` if present, then calls `await request.body()` before checking `len(body) > max_bytes`. A chunked request omitting `Content-Length` is buffered in memory up to ASGI limits prior to rejection.
7. **Offline Build Font Dependency (`frontend/src/app/layout.tsx`)**: `next/font/google` requires external access to `fonts.googleapis.com` during `next build`.
8. **Missing `"type": "module"` Warning (`frontend/package.json`)**: Running `node --experimental-strip-types --test src/lib/export.test.mjs` triggers `MODULE_TYPELESS_PACKAGE_JSON` reparsing overhead warning.
9. **Monolithic Regex Completeness Module (`backend/app/services/completeness.py`)**: 1,570 lines mixing domain signals, exclusion parsing, coverage rules, and question builders. Also, `_users_roles_covered()` requires `>= 2` distinct role groups unless explicit RBAC/portfolio heuristics match, risking false `MISSING` findings on legitimate single-role apps.
10. **No Frontend Component/E2E Tests**: UI interactions (`BriefReadyWorkspace.tsx`, `RequestInputForm.tsx`, etc.) have no automated DOM/component tests.

---

## 11. Deployment Architecture

- **Committed Deployment Manifests**: None found in the repository (no `vercel.json`, `.vercel/`, `.github/workflows/`, `Dockerfile`, `Procfile`, or `render.yaml`).
- **Frontend Host (Documented)**: Vercel (`https://brief-ready-opal.vercel.app/` reported in `ANTIGRAVITY.md` and `README.md`), configured with `NEXT_PUBLIC_API_BASE_URL`.
- **Backend Host (Discrepancy Across Docs — Unverified Against Live Host)**:
  - `README.md` (lines 283–287) documents **Microsoft Azure App Service**.
  - `AGENTS.md` (line 27) lists **Render**.
  - `ANTIGRAVITY.md` explicitly instructs not to assume Azure or Render without verifying actual live deployment configuration.
  - Because no backend deployment manifest or production URL is present in the repo (`frontend/.env.local` points to `http://127.0.0.1:8000`), the live backend provider/URL should be confirmed with the developer / platform dashboard before M5 deployment.

---

## 12. Security Observations

### Positive Controls Already Present
- `GEMINI_API_KEY` is stored as Pydantic `SecretStr`, never serialized to responses, and scrubbed (`[REDACTED]`) by `_sanitize_provider_text()`.
- Frontend has zero API keys (`NEXT_PUBLIC_API_BASE_URL` only).
- Prompt-injection boundary wraps input in `<client_request>...</client_request>` with `AutomaticFunctionCallingConfig(disable=True)` and strict Pydantic validation (`extra="ignore"` for untrusted extraction, `extra="forbid"` for API contracts).
- Client request text is excluded from logs and error responses.
- `CORS_ORIGINS` rejects wildcard `*`; `allow_credentials=False`; `TrustedHostMiddleware` enforces `ALLOWED_HOSTS`; `MAX_BODY_BYTES=65536` and `MAX_REQUEST_CHARS=15000` bound payload sizes.

### Round 3 Security Considerations
- **Untrusted JSON Import (M3)**: Must validate file/byte size limits, strict schema & `schema_version`, field types/lengths, duplicate project IDs (never silently overwrite), and avoid unsafe HTML/Markdown injection when rendering imported content.
- **Browser Storage Boundary (M3)**: IndexedDB/`localStorage` is unencrypted, browser/device-local, and not a cloud backup or security boundary; UI/docs must state this clearly.
- **API Rate Limiting / Abuse**: FastAPI currently has no per-IP request rate limiter on `/api/analyze` (or future `/api/clarify`); consider whether lightweight protection or payload limits need tightening in M5.

---

## 13. Recommended Implementation Sequence

Follow `ANTIGRAVITY.md` Milestones M1–M5 on `round3-development` without breaking Round 2 `/api/analyze` compatibility:

1. **Milestone 1 (M1) — Evidence Intelligence & Round 2 Reconciliation (L1, L3, Improvement 1)**:
   - Introduce source-aware multi-passage `EvidenceItem` (`source_id`, `quote`, `start_offset`, `end_offset`, `verification_status`) while preserving backward-compatible `evidence_quote` summary field where needed.
   - Refactor verification to verify each evidence item deterministically against its named source (`original_request`, and later `latest_clarification_response`).
   - Build semantic evidence-to-question reconciliation to eliminate false `MISSING` findings and duplicate/already-answered clarification questions (L1).
   - Implement conditional conflict & overlap analysis (`CONTRADICTION`, `CONDITIONAL_OVERLAP`, `POSSIBLE_CONFLICT`, `resolution_status`, explanations, linked clarification questions) covering direct, distant, conditional, exception, and ambiguous rules (L3, Improvement 1).
   - Expose conflict & multi-passage evidence in frontend UI (`OriginalRequestPanel`, `RequirementCard`, new `ConflictsPanel`).
   - **Exit Gate**: L1, L3, and Improvement 1 tests pass; all 158 existing Round 2 baseline behaviors remain regression-free.

2. **Milestone 2 (M2) — Impact Prioritisation & Completeness Accuracy (L2, Improvement 2)**:
   - Modularize `completeness.py` into domain profiling, context-aware applicability (internal `NOT_APPLICABLE` tracking), evidence-aware coverage, and contextual explanations of why each gap matters.
   - Implement transparent deterministic impact scoring (`HIGH`, `MEDIUM`, `LOW`, `reason`, `risk_if_unresolved`, deterministic tie-breaking) over scope, budget, timeline, architecture, and operational risk for unresolved items (`UNCLEAR`, `MISSING`, unresolved conflicts), strictly excluding `CONFIRMED` items.
   - Display priority badges, sorting, reasons, and risks in `ClarificationQuestionsPanel` and `RequirementsBoard` (plus plain-text/Markdown exports).
   - **Exit Gate**: L2 and Improvement 2 tests pass across e-commerce, booking/healthcare, SaaS, portfolio, and internal tool domains.

3. **Milestone 3 (M3) — Latest-Stage Refinement & Persistent Project Workspace (L4, Improvement 3)**:
   - Define the minimal project snapshot model (`project_id`, `name`, `schema_version`, `updated_at`, `original_request`, `latest_clarification_response`, `previous_project_snapshot`, `current_project_snapshot`, `change_summary`) — explicitly **without** full conversation history archiving.
   - Add backend refinement endpoint (`POST /api/clarify`) + Gemini clarification prompt + deterministic reconciliation comparing `latest_clarification_response` against `original_request` and `previous_project_snapshot` (handling `answered`, `partially_answered`, `unanswered`, `superseded`, `changed`, `new`, conditional overrides like the COD `< ₹2,000` case, and conflict updates), plus optional human reclassification endpoint using existing `verify_reclassification()`.
   - Implement IndexedDB browser persistence service (`frontend/src/lib/storage.ts`) with atomic updates, project create/rename/switch/delete (with delete confirmation), custom checklist tasks, safe JSON export/import validation, Markdown/plain-text export, and last-good-snapshot preservation on AI/import failure.
   - **Exit Gate**: M3 workspace, COD contradiction/conditional examples, persistence, JSON round-trip, and L4 failure-preservation tests pass.

4. **Milestone 4 (M4) — Cross-Domain Integration & Full Regression**:
   - End-to-end tests across e-commerce, booking, SaaS, healthcare, internal tools, long requests, conditional rules, and Gemini failure scenarios (`429`, `503`, `504`, malformed JSON, timeout).
   - Add frontend component/workspace tests alongside expanded `export.test.mjs`, lint, `tsc --noEmit`, and `npm run build`.

5. **Milestone 5 (M5) — Production Hardening, Deployment & Submission**:
   - Confirm actual backend production host/URL and Vercel env vars with the developer.
   - Audit CORS, `ALLOWED_HOSTS`, `GEMINI_MODELS`, request limits, and error sanitization.
   - Deploy only after explicit developer approval, run live smoke tests, and update `README.md` and submission artifacts from verified outputs.

---

## 14. Exact Files Expected to Change in Each Milestone

### Milestone 1 (M1)
- **Backend Modify**:
  - `backend/app/schemas/brief.py` (add `EvidenceItem`, `ConflictItem`, conflict/evidence enums; extend `RequirementItem` & `AnalysisResponse` compatibly)
  - `backend/app/schemas/__init__.py`
  - `backend/app/services/evidence_verifier.py` (multi-passage verification with offsets & source IDs)
  - `backend/app/services/gemini_client.py` (update `_SYSTEM_INSTRUCTION` & extraction schema for multi-passage evidence and conflict/conditional candidates)
  - `backend/app/services/completeness.py` (reconcile against verified multi-passage evidence before emitting gaps)
  - `backend/app/services/brief_builder.py` (semantic question-to-requirement reconciliation & conflict-linked questions)
  - `backend/app/services/analyzer.py` & `backend/app/services/__init__.py`
  - `backend/tests/test_schemas.py`, `backend/tests/test_evidence_verifier.py`, `backend/tests/test_brief_builder.py`, `backend/tests/test_analyze_api.py`
- **Backend New**:
  - `backend/app/services/conflict_analyzer.py` (conditional/exception/contradiction analysis & deterministic verification)
  - `backend/tests/test_conflict_analyzer.py`
- **Frontend Modify**:
  - `frontend/src/types/brief.ts`, `frontend/src/lib/api.ts` (conflict & multi-evidence types/guards)
  - `frontend/src/components/RequirementCard.tsx`, `frontend/src/components/OriginalRequestPanel.tsx`, `frontend/src/components/BriefReadyWorkspace.tsx`
- **Frontend New**:
  - `frontend/src/components/ConflictsPanel.tsx`

### Milestone 2 (M2)
- **Backend Modify**:
  - `backend/app/schemas/brief.py` (add `ImpactLevel`, `DecisionPriority` / priority metadata on unresolved items & questions, contextual gap reason)
  - `backend/app/services/completeness.py` (domain/context profiling, `NOT_APPLICABLE` handling, contextual explanations)
  - `backend/app/services/brief_builder.py`, `backend/app/services/analyzer.py`, `backend/app/services/__init__.py`
  - `backend/tests/test_completeness.py`, `backend/tests/test_brief_builder.py`, `backend/tests/test_analyze_api.py`
- **Backend New**:
  - `backend/app/services/prioritizer.py` (deterministic impact scoring & tie-breaking)
  - `backend/tests/test_prioritizer.py`
- **Frontend Modify**:
  - `frontend/src/types/brief.ts`, `frontend/src/lib/api.ts`, `frontend/src/lib/export.ts`, `frontend/src/lib/export.test.mjs`
  - `frontend/src/components/ClarificationQuestionsPanel.tsx`, `frontend/src/components/RequirementsBoard.tsx`, `frontend/src/components/RequirementCard.tsx`, `frontend/src/components/BriefReadyWorkspace.tsx`

### Milestone 3 (M3)
- **Backend Modify**:
  - `backend/app/schemas/brief.py` (clarification request/response schemas, question resolution status, change summary, reclassification endpoint schema)
  - `backend/app/api/__init__.py`
  - `backend/app/services/gemini_client.py` (latest-stage clarification extraction method)
  - `backend/app/services/evidence_verifier.py` (source-keyed verification across `original_request` + `latest_clarification_response`)
  - `backend/app/services/analyzer.py`, `backend/app/services/brief_builder.py`, `backend/app/services/conflict_analyzer.py`, `backend/app/services/prioritizer.py`
  - `backend/tests/test_analyze_api.py`, `backend/tests/test_gemini_client.py`
- **Backend New**:
  - `backend/app/api/clarify.py` (e.g., `POST /api/clarify`, optional `POST /api/reclassify`)
  - `backend/app/services/clarification_reconciler.py`
  - `backend/tests/test_clarify_api.py`, `backend/tests/test_clarification_reconciler.py`
- **Frontend Modify**:
  - `frontend/src/types/brief.ts`, `frontend/src/lib/api.ts`, `frontend/src/lib/export.ts`, `frontend/src/lib/export.test.mjs`
  - `frontend/src/components/Header.tsx`, `frontend/src/components/BriefReadyWorkspace.tsx`, `frontend/src/components/OriginalRequestPanel.tsx`, `frontend/src/components/RequirementCard.tsx`, `frontend/src/components/ClarificationQuestionsPanel.tsx`, `frontend/src/components/DeliverablesChecklistPanel.tsx`, `frontend/src/components/EditableBriefPanel.tsx`
- **Frontend New**:
  - `frontend/src/lib/storage.ts` (IndexedDB project repository & atomic snapshot persistence)
  - `frontend/src/lib/project_io.ts` (untrusted JSON export/import validation, duplicate ID handling, Markdown/plain-text workspace export)
  - `frontend/src/lib/storage.test.mjs` / `frontend/src/lib/project_io.test.mjs`
  - `frontend/src/components/ProjectSwitcherBar.tsx`
  - `frontend/src/components/ClarificationResponsePanel.tsx`

### Milestone 4 (M4)
- **Backend Modify/New**:
  - Cross-domain & failure-mode regression tests across `backend/tests/test_analyze_api.py`, `backend/tests/test_clarify_api.py`, `backend/tests/test_completeness.py`, `backend/tests/test_conflict_analyzer.py`, `backend/tests/test_prioritizer.py`, `backend/tests/test_gemini_client.py`
- **Frontend Modify/New**:
  - Expanded unit/workspace tests in `frontend/src/lib/*.test.mjs` (and component/smoke test setup if approved without unwanted bloat)

### Milestone 5 (M5)
- **Modify**:
  - `README.md`, `backend/.env.example`, `frontend/.env.example` (if new env/config settings added), and Round 3 submission documentation
  - Production environment configuration on Vercel & backend host (only after explicit developer approval)
