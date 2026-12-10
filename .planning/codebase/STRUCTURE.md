# Codebase Structure

**Analysis Date:** 2026-12-11

## Directory Layout

```text
c:\BriefReady\
├── .agents/                          # Project-local AI agent skills (FastAPI, React, pytest, security, design)
├── .planning/                        # GSD planning & codebase analysis documents
├── AGENTS.md                         # Authoritative engineering rules & Round 2/3 scope boundaries
├── ANTIGRAVITY.md                    # Round 3 engineering specification & M0–M5 milestone gates
├── README.md                         # Project documentation and setup overview
├── ROUND3_BASELINE.md                # Milestone 0 baseline audit & planned Round 3 file map
├── skills-lock.json                  # Installed agent skills lockfile
├── backend/                          # Python 3.12 / FastAPI backend service
│   ├── .env                          # Local runtime secrets/config (present; contents excluded)
│   ├── .env.example                  # Documented backend environment template
│   ├── pyproject.toml                # Pytest config (testpaths, pythonpath, addopts)
│   ├── requirements.txt              # Python runtime & pytest dependencies
│   ├── app/                          # FastAPI application package
│   │   ├── __init__.py
│   │   ├── main.py                   # FastAPI factory, security middleware, exception handlers
│   │   ├── api/                      # HTTP route handlers & DI
│   │   │   ├── __init__.py           # Aggregates health_router and analyze_router
│   │   │   ├── analyze.py            # POST /api/analyze & get_gemini_extractor DI
│   │   │   └── health.py             # GET /health
│   │   ├── core/                     # Runtime configuration
│   │   │   ├── __init__.py
│   │   │   └── config.py             # Pydantic BaseSettings, SecretStr, model fallback order
│   │   ├── schemas/                  # Pydantic v2 request/response/domain contracts
│   │   │   ├── __init__.py           # Public schema exports
│   │   │   └── brief.py              # Schemas + evidence & cross-reference validators
│   │   └── services/                 # Business logic & external Gemini integration
│   │       ├── __init__.py           # Public service exports
│   │       ├── analyzer.py           # analyze_client_request pipeline orchestration
│   │       ├── brief_builder.py      # Questions, deliverable eligibility, ProjectBrief Markdown
│   │       ├── completeness.py       # 12-dimension completeness & exclusion heuristics
│   │       ├── evidence_verifier.py  # Deterministic quote verification, splitting, reclassification
│   │       └── gemini_client.py      # GeminiRequirementExtractor, cooldowns, retries, error map
│   └── tests/                        # Pytest unit & FastAPI TestClient integration suite
│       ├── __init__.py
│       ├── conftest.py               # test_settings, app, client fixtures; cooldown reset
│       ├── test_analyze_api.py
│       ├── test_brief_builder.py
│       ├── test_completeness.py
│       ├── test_config.py
│       ├── test_evidence_verifier.py
│       ├── test_gemini_client.py
│       ├── test_health.py
│       └── test_schemas.py
└── frontend/                         # Next.js 16.5 / React 19 / TypeScript client workspace
    ├── .env.example                  # Frontend env template (NEXT_PUBLIC_API_BASE_URL)
    ├── .env.local                    # Local frontend env (present; contents excluded)
    ├── .gitignore
    ├── AGENTS.md                     # Next.js 16.5 agent guidance notice
    ├── README.md                     # Frontend starter/run notes
    ├── eslint.config.mjs             # ESLint (core-web-vitals + TypeScript)
    ├── next-env.d.ts
    ├── next.config.ts                # Next.js & Turbopack configuration
    ├── package-lock.json
    ├── package.json                  # Scripts & dependencies (Next 16.5.0, React 19.3.1, Tailwind 4.3.3)
    ├── tsconfig.json                 # Strict TypeScript config with @/* -> ./src/* alias
    ├── public/                       # Static SVG icons
    └── src/                          # Application source tree
        ├── app/                      # Next.js App Router pages, layout, global styles
        │   ├── favicon.ico
        │   ├── globals.css           # Tailwind v4 theme variables & reduced-motion scroll
        │   ├── layout.tsx            # Root layout & Google Fonts (Plus Jakarta Sans, Geist Mono)
        │   └── page.tsx              # Home route rendering <BriefReadyWorkspace />
        ├── components/               # Client & presentational UI components
        │   ├── ActionFeedbackBanner.tsx
        │   ├── BriefReadyWorkspace.tsx
        │   ├── ClarificationQuestionsPanel.tsx
        │   ├── DeliverablesChecklistPanel.tsx
        │   ├── EditableBriefPanel.tsx
        │   ├── Header.tsx
        │   ├── OriginalRequestPanel.tsx
        │   ├── RequestInputForm.tsx
        │   ├── RequirementCard.tsx
        │   └── RequirementsBoard.tsx
        ├── lib/                      # Typed API client, export formatters, hooks, unit tests
        │   ├── api.ts
        │   ├── export.test.mjs
        │   ├── export.ts
        │   └── useTimedFeedback.ts
        └── types/                    # Shared TypeScript interfaces mirroring backend schemas
            └── brief.ts
```

## Directory Purposes

**`backend/app/api/`:**
- Purpose: Thin HTTP transport layer mapping endpoints to services and dependency providers.
- Contains: FastAPI `APIRouter` definitions and dependency injection helpers.
- Key files: `backend/app/api/__init__.py`, `backend/app/api/analyze.py`, `backend/app/api/health.py`

**`backend/app/core/`:**
- Purpose: Environment loading, typed configuration, and cached settings resolution.
- Contains: `Settings` (`BaseSettings`) and CSV/model validators.
- Key files: `backend/app/core/config.py`

**`backend/app/schemas/`:**
- Purpose: Strict API request/response schemas, untrusted AI extraction containers, and structural invariants.
- Contains: Pydantic v2 models, `StrEnum` classifications, and `model_validator` cross-reference checks.
- Key files: `backend/app/schemas/brief.py`, `backend/app/schemas/__init__.py`

**`backend/app/services/`:**
- Purpose: Core domain pipeline and external AI client isolated from FastAPI HTTP routing.
- Contains: Orchestration, Gemini SDK wrapper, deterministic quote verification, completeness checks, and brief assembly.
- Key files: `backend/app/services/analyzer.py`, `backend/app/services/gemini_client.py`, `backend/app/services/evidence_verifier.py`, `backend/app/services/completeness.py`, `backend/app/services/brief_builder.py`

**`backend/tests/`:**
- Purpose: Automated unit and API integration tests (with mocked Gemini clients).
- Contains: Shared pytest fixtures (`conftest.py`) and 8 module-aligned test files (158 tests total per `ROUND3_BASELINE.md`).
- Key files: `backend/tests/conftest.py`, `backend/tests/test_analyze_api.py`, `backend/tests/test_evidence_verifier.py`, `backend/tests/test_completeness.py`

**`frontend/src/app/`:**
- Purpose: Next.js App Router entrypoints, metadata, font loading, and Tailwind v4 CSS theme setup.
- Contains: Root layout, home page, global CSS, and favicon.
- Key files: `frontend/src/app/layout.tsx`, `frontend/src/app/page.tsx`, `frontend/src/app/globals.css`

**`frontend/src/components/`:**
- Purpose: Interactive workspace container and modular display/editor panels.
- Contains: Client components (`"use client"`) and pure presentational components.
- Key files: `frontend/src/components/BriefReadyWorkspace.tsx`, `frontend/src/components/RequestInputForm.tsx`, `frontend/src/components/OriginalRequestPanel.tsx`, `frontend/src/components/RequirementsBoard.tsx`, `frontend/src/components/RequirementCard.tsx`, `frontend/src/components/ClarificationQuestionsPanel.tsx`, `frontend/src/components/EditableBriefPanel.tsx`, `frontend/src/components/DeliverablesChecklistPanel.tsx`

**`frontend/src/lib/`:**
- Purpose: Client-side validation, typed HTTP communication, export/checklist utilities, custom React hooks, and Node test runner unit tests.
- Contains: Pure TypeScript helpers and `.mjs` unit tests.
- Key files: `frontend/src/lib/api.ts`, `frontend/src/lib/export.ts`, `frontend/src/lib/useTimedFeedback.ts`, `frontend/src/lib/export.test.mjs`

**`frontend/src/types/`:**
- Purpose: Compile-time TypeScript interfaces mirroring backend `AnalysisRequest`, `AnalysisResponse`, and `ErrorResponse`.
- Contains: Domain union types and interfaces.
- Key files: `frontend/src/types/brief.ts`

## Key File Locations

**Entry Points:**
- `backend/app/main.py`: FastAPI `create_app()` factory and ASGI `app` object
- `frontend/src/app/layout.tsx`: Next.js root HTML shell and font setup
- `frontend/src/app/page.tsx`: Home route (`/`) rendering `<BriefReadyWorkspace />`

**Configuration:**
- `backend/app/core/config.py`: Backend `Settings` class (`env_file=backend/.env`)
- `backend/.env.example`: Documented backend environment variables
- `backend/pyproject.toml`: Pytest discovery and `pythonpath` configuration
- `backend/requirements.txt`: Backend Python dependencies
- `frontend/next.config.ts`: Next.js & Turbopack build configuration
- `frontend/tsconfig.json`: Strict TypeScript compiler options and `@/*` path alias
- `frontend/eslint.config.mjs`: ESLint ruleset (`eslint-config-next`)
- `frontend/.env.example`: Documented `NEXT_PUBLIC_API_BASE_URL` variable

**Core Logic:**
- `backend/app/services/analyzer.py`: Main analysis orchestration (`analyze_client_request`)
- `backend/app/services/gemini_client.py`: Gemini structured extraction & resilience
- `backend/app/services/evidence_verifier.py`: Deterministic quote matching & clause splitting
- `backend/app/services/completeness.py`: 12-dimension completeness & exclusion framework
- `backend/app/services/brief_builder.py`: Question deduplication, deliverable filtering, brief rendering
- `frontend/src/lib/api.ts`: Frontend request validation, fetch client, and runtime type guards
- `frontend/src/lib/export.ts`: Brief/question/deliverable formatters and clipboard/download helpers

**Testing:**
- `backend/tests/conftest.py`: Pytest settings, app/client fixtures, and autouse cooldown reset
- `backend/tests/test_*.py`: 8 backend test suites covering schemas, config, services, health, and `/api/analyze`
- `frontend/src/lib/export.test.mjs`: Frontend helper tests run via `node --experimental-strip-types --test src/lib/export.test.mjs`

## Naming Conventions

**Files:**
- Backend Python modules & tests: `snake_case.py` (`evidence_verifier.py`, `test_evidence_verifier.py`)
- Frontend React components: `PascalCase.tsx` (`BriefReadyWorkspace.tsx`, `RequirementCard.tsx`)
- Frontend utilities, hooks, and types: `camelCase.ts` (`useTimedFeedback.ts`, `api.ts`, `brief.ts`)
- Frontend Node unit tests: `*.test.mjs` (`export.test.mjs`)

**Directories:**
- All source directories use lowercase `snake_case` or single words (`api`, `core`, `schemas`, `services`, `tests`, `app`, `components`, `lib`, `types`, `public`).

## Where to Add New Code

**New Backend API Endpoint:**
- Route handler: `backend/app/api/<feature>.py` (register router in `backend/app/api/__init__.py`; e.g., planned Round 3 `backend/app/api/clarify.py`)
- Request/response schemas: `backend/app/schemas/brief.py` (re-export in `backend/app/schemas/__init__.py`)
- Integration tests: `backend/tests/test_<feature>_api.py`

**New Backend Domain Service / Pipeline Stage:**
- Implementation: `backend/app/services/<service_name>.py` (re-export in `backend/app/services/__init__.py`; e.g., planned Round 3 `conflict_analyzer.py`, `prioritizer.py`, `clarification_reconciler.py`)
- Wiring: Call from `backend/app/services/analyzer.py` (never embed business logic directly in `backend/app/api/`)
- Unit tests: `backend/tests/test_<service_name>.py`

**New Frontend Feature / Panel:**
- UI component: `frontend/src/components/<ComponentName>.tsx` (wire into `frontend/src/components/BriefReadyWorkspace.tsx`; e.g., planned Round 3 `ConflictsPanel.tsx`, `ProjectSwitcherBar.tsx`, `ClarificationResponsePanel.tsx`)
- TypeScript contracts: `frontend/src/types/brief.ts` (update runtime guards in `frontend/src/lib/api.ts`)

**New Frontend Persistence, Export, or Utility Module:**
- Shared helper: `frontend/src/lib/<utility_name>.ts` (e.g., planned Round 3 `storage.ts`, `project_io.ts`)
- React hook: `frontend/src/lib/use<HookName>.ts`
- Unit tests: `frontend/src/lib/<utility_name>.test.mjs`

## Special Directories

**`.agents/`:**
- Purpose: Project-scoped AI agent skills (`fastapi-python`, `frontend-design`, `python-testing-patterns`, `security-best-practices`, `vercel-react-best-practices`).
- Generated: No
- Committed: Yes

**`.planning/`:**
- Purpose: GSD planning artifacts and codebase maps (`ARCHITECTURE.md`, `STRUCTURE.md`).
- Generated: Yes (by GSD workflows)
- Committed: Optional / tracked by planning workflow

**`backend/.pytest_cache/`, `backend/.venv/`, `backend/app/**/__pycache__/`:**
- Purpose: Local Python virtual environment, bytecode caches, and pytest cache.
- Generated: Yes
- Committed: No (excluded)

**`frontend/.next/`, `frontend/node_modules/`, `frontend/tsconfig.tsbuildinfo`:**
- Purpose: Next.js build output, npm dependencies, and incremental TypeScript build info.
- Generated: Yes
- Committed: No (excluded)

---

*Structure analysis: 2026-12-11*
