# Technology Stack

**Analysis Date:** 2026-12-10

## Languages

**Primary:**
- Python 3.12 (`Python 3.12.10` observed in `backend/.venv`) - Backend API, schemas, AI integration, deterministic verification, completeness engine, and test suite in `backend/app/` and `backend/tests/`
- TypeScript `^5` (`strict: true`) - Frontend UI components, API client, export utilities, and type definitions in `frontend/src/`

**Secondary:**
- CSS (Tailwind CSS v4 `@import "tailwindcss"` and `@theme inline`) - Styling and reduced-motion rules in `frontend/src/app/globals.css`
- JavaScript / ESM (`.mjs`) - ESLint config in `frontend/eslint.config.mjs` and frontend unit test runner target `frontend/src/lib/export.test.mjs`

## Runtime

**Environment:**
- Python `3.12.10` (`backend/.venv`) - FastAPI ASGI backend runtime served via `uvicorn`
- Node.js (`v24.16.0` installed locally; Node 20+ required by `README.md`, `@types/node` `^20` in `frontend/package.json`) - Next.js dev/build runtime and built-in `node --experimental-strip-types --test` runner

**Package Manager:**
- `pip` (via `backend/requirements.txt`) - Backend dependency installation into `backend/.venv`
  - Lockfile: Missing (`requirements.lock`, `poetry.lock`, and `uv.lock` are absent; `backend/requirements.txt` uses bounded version ranges)
- `npm` (`11.13.0` installed locally) - Frontend dependency management in `frontend/package.json`
  - Lockfile: Present (`frontend/package-lock.json`)

## Frameworks

**Core:**
- FastAPI `>=0.165.0,<0.166.0` (`backend/requirements.txt`) - Backend REST API framework (`backend/app/main.py`, `backend/app/api/analyze.py`, `backend/app/api/health.py`)
- Next.js `16.5.0` (`frontend/package.json`) - App Router frontend framework with `cacheComponents: true`, `partialPrefetching: true`, and Turbopack CSS rules (`frontend/next.config.ts`)
- React `19.3.1` & React DOM `19.3.1` (`frontend/package.json`) - Client-rendered interactive workspace (`frontend/src/components/BriefReadyWorkspace.tsx`)
- Tailwind CSS `4.3.3` with `@tailwindcss/turbopack` `4.3.3` (`frontend/package.json`, `frontend/next.config.ts`) - Utility-first styling

**Testing:**
- Pytest `>=8.3.0,<9.0.0` (`backend/requirements.txt`, `backend/pyproject.toml`) - Backend unit and API integration tests (`backend/tests/`, 158 tests across 8 files reported in `ROUND3_BASELINE.md`)
- Starlette / FastAPI `TestClient` backed by `httpx` `>=0.27.0,<1.0.0` (`backend/requirements.txt`, `backend/tests/conftest.py`) - In-process HTTP test client
- Node.js built-in test runner (`node --experimental-strip-types --test src/lib/export.test.mjs`) - Frontend utility unit tests (5 tests; `frontend/package.json` lacks `"type": "module"`, emitting `MODULE_TYPELESS_PACKAGE_JSON` warning)

**Build/Dev:**
- Uvicorn (`uvicorn[standard]>=0.32.0,<1.0.0` in `backend/requirements.txt`) - ASGI server for FastAPI (`uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`)
- Turbopack (built into Next.js `16.5.0`, configured in `frontend/next.config.ts` with `turbopackPluginRuntimeStrategy: "forceWorkerThreads"`) - Frontend bundler/dev server
- ESLint `^10` with `eslint-config-next` `16.5.0` (`core-web-vitals` + `typescript` presets in `frontend/eslint.config.mjs`) - Frontend linting
- TypeScript compiler (`npx tsc --noEmit`, configured via `frontend/tsconfig.json`) - Static type checking

## Key Dependencies

**Critical:**
- `google-genai>=3.7.0,<4.0.0` (`backend/requirements.txt`, `backend/app/services/gemini_client.py`) - Official Google GenAI Python SDK for async structured JSON generation (`client.aio.models.generate_content`, `ThinkingLevel.LOW`, `AutomaticFunctionCallingConfig(disable=True)`)
- `pydantic>=2.9.0,<3.0.0` (`backend/requirements.txt`, `backend/app/schemas/brief.py`) - Strict API/domain validation (`extra="forbid"` for API contracts, `extra="ignore"` for untrusted AI extraction containers, `model_validator` cross-reference invariants)
- `pydantic-settings>=2.6.0,<3.0.0` (`backend/requirements.txt`, `backend/app/core/config.py`) - Typed `.env` and environment variable loading with `SecretStr` and CSV list validators
- `httpx>=0.27.0,<1.0.0` (`backend/requirements.txt`, `backend/app/services/gemini_client.py`) - Async HTTP transport error handling (`ConnectError`, `RemoteProtocolError`, `TimeoutException`) and FastAPI `TestClient` dependency

**Infrastructure:**
- `opentelemetry-api>=1.44.0,<1.46.0` (`backend/requirements.txt`) - Telemetry API dependency listed in backend requirements
- `anyio` (transitive via FastAPI/Starlette, imported directly in `backend/app/services/gemini_client.py`) - Async deadline enforcement (`anyio.fail_after`), cancellation shielding (`anyio.CancelScope(shield=True)`), and retry backoff (`anyio.sleep`)
- `next/font/google` (`frontend/src/app/layout.tsx`) - Build-time Google Fonts loading for `Plus Jakarta Sans` (`--font-plus-jakarta`) and `Geist Mono` (`--font-geist-mono`)

## Configuration

**Environment:**
- Backend runtime settings loaded in `backend/app/core/config.py` from `backend/.env` (template at `backend/.env.example`) and process environment variables:
  - `APP_NAME`, `APP_ENV`, `DEBUG`
  - `CORS_ORIGINS` (default `http://localhost:3000,http://127.0.0.1:3000`; rejects wildcard `*`)
  - `ALLOWED_HOSTS` (default `localhost,127.0.0.1,testserver`)
  - `MIN_REQUEST_CHARS` (`10`), `MAX_REQUEST_CHARS` (`15000`), `MAX_BODY_BYTES` (`65536`)
  - `GEMINI_API_KEY` (`SecretStr | None`), `GEMINI_MODEL`, `GEMINI_MODELS`, `GEMINI_MODEL_COOLDOWN_SECONDS` (`60.0`), `GEMINI_TIMEOUT_SECONDS` (`45.0`)
- Frontend runtime settings read via `process.env.NEXT_PUBLIC_API_BASE_URL` in `frontend/src/lib/api.ts` (template at `frontend/.env.example`; local file `frontend/.env.local` present, default fallback `http://127.0.0.1:8000`)

**Build:**
- `backend/pyproject.toml` - Configures pytest (`testpaths = ["tests"]`, `pythonpath = ["."]`, `addopts = "-v"`)
- `frontend/next.config.ts` - Configures Next.js `cacheComponents`, `partialPrefetching`, Turbopack worker strategy, and `@tailwindcss/turbopack` loader for `*.css`
- `frontend/tsconfig.json` - Targets `ES2017`, `moduleResolution: "bundler"`, `strict: true`, path alias `@/*` -> `./src/*`
- `frontend/eslint.config.mjs` - Flat ESLint config extending `eslint-config-next/core-web-vitals` and `eslint-config-next/typescript`

## Platform Requirements

**Development:**
- Python `3.12+` with virtual environment (`backend/.venv`)
- Node.js `20+` and `npm`
- Outbound network access during `npm run build` for `next/font/google` (`fonts.googleapis.com`) and during live analysis for Google Gemini API calls

**Production:**
- Frontend: Vercel (reported live at `https://brief-ready-opal.vercel.app/` in `README.md` and `ANTIGRAVITY.md`)
- Backend: Python ASGI host running FastAPI/Uvicorn (`README.md` documents Microsoft Azure App Service; `AGENTS.md` lists Render; no deployment manifests are committed in the repository)
- Stateless architecture with no backend database or authentication layer in Round 2 MVP (`ROUND3_BASELINE.md`, `README.md`)

---

*Stack analysis: 2026-12-10*
