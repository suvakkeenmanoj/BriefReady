# External Integrations

**Analysis Date:** 2026-12-10

## APIs & External Services

**Generative AI (Server-Side Only):**
- Google Gemini API (Google AI Studio) - Structured requirement extraction and gap discovery from untrusted client text (`backend/app/services/gemini_client.py`)
  - SDK/Client: `google-genai` (`>=3.7.0,<4.0.0`) using `genai.Client(...).aio.models.generate_content` with `response_mime_type="application/json"`, `response_schema=ExtractedAnalysisPayload`, `temperature=0.0`, `AutomaticFunctionCallingConfig(disable=True)`, and `ThinkingConfig(thinking_level=ThinkingLevel.LOW)` for `gemini-3*` models
  - Auth: `GEMINI_API_KEY` (`SecretStr` in `backend/app/core/config.py`, never exposed to frontend or serialized in responses/logs; scrubbed via `_sanitize_provider_text()`)
  - Models & Fallback: Configured via `GEMINI_MODELS` (comma-separated ordered fallback list) or `GEMINI_MODEL` (single primary model) in `backend/app/core/config.py`; verified model order constant `VERIFIED_STRUCTURED_MODEL_ORDER = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")` in `backend/app/services/gemini_client.py`
  - Resilience Controls: Total request timeout deadline (`GEMINI_TIMEOUT_SECONDS=45.0`), per-model HTTP `429` cooldown registry (`ModelCooldownRegistry`, `GEMINI_MODEL_COOLDOWN_SECONDS=60.0` active when >1 model is configured), bounded transient retries (`max_transient_retries=1`) on `503`/`504`/connection errors, 1 fallback on invalid structured JSON, and fail-fast on `400`/`401`/`403`

**Browser-to-Backend REST API:**
- BriefReady FastAPI Backend - Stateless JSON REST API consumed by `frontend/src/lib/api.ts`
  - Client: Native browser `fetch` with `AbortController` (`REQUEST_TIMEOUT_MS = 60000`), `POST ${NEXT_PUBLIC_API_BASE_URL}/api/analyze`, and runtime shape validation (`isAnalysisResponse`)
  - Backend Endpoints (`backend/app/api/`): `GET /health`, `POST /api/analyze`, plus FastAPI auto-generated `GET /docs` and `GET /openapi.json`
  - Auth: None (stateless Round 2 MVP; protected by `CORS_ORIGINS`, `TrustedHostMiddleware` via `ALLOWED_HOSTS`, `MAX_BODY_BYTES=65536`, and `MAX_REQUEST_CHARS=15000` in `backend/app/main.py`)

**Build-Time Font CDN:**
- Google Fonts (`fonts.googleapis.com`) - Loaded at build time via `next/font/google` in `frontend/src/app/layout.tsx` for `Plus Jakarta Sans` and `Geist Mono`

## Data Storage

**Databases:**
- None (intentionally stateless architecture in Round 2 MVP; no PostgreSQL, SQLite, or ORM configured)
- Planned Round 3 Enhancement (not yet implemented per `ROUND3_BASELINE.md`): Browser-local IndexedDB project persistence (`frontend/src/lib/storage.ts`) with minimal snapshot model (explicitly excluding full chat history)

**File Storage:**
- Local filesystem only for repository assets; browser client-side `Blob` + `URL.createObjectURL` downloads (`.md` brief, `.txt` questions, `.txt` deliverables) in `frontend/src/lib/export.ts`

**Caching:**
- Process-local in-memory structures only:
  - `@lru_cache` on `get_settings()` in `backend/app/core/config.py`
  - `_DEFAULT_MODEL_COOLDOWN_REGISTRY` (`ModelCooldownRegistry`) in `backend/app/services/gemini_client.py` for in-memory per-worker `429` cooldown tracking
  - Next.js `cacheComponents: true` and `partialPrefetching: true` build/render flags in `frontend/next.config.ts`
  - No Redis or external cache service

## Authentication & Identity

**Auth Provider:**
- None (no user authentication or multi-tenant accounts per Round 2 MVP constraints in `AGENTS.md` and `ROUND3_BASELINE.md`)
  - Implementation: Requests are anonymous; backend enforces `TrustedHostMiddleware` (`ALLOWED_HOSTS`), explicit `CORS_ORIGINS` (`allow_credentials=False`, wildcard `*` rejected), and body/character limits

## Monitoring & Observability

**Error Tracking:**
- None (no Sentry, Datadog, or external APM SDK configured; `opentelemetry-api>=1.44.0,<1.46.0` is declared in `backend/requirements.txt` without a configured exporter in `backend/app/`)

**Logs:**
- Python standard library `logging` (`backend/app/main.py`, `backend/app/services/gemini_client.py`)
  - Approach: Structured key-value warning/info log lines (`stage=... request_id=... model=... elapsed_ms=... error_category=...`) with secret redaction (`_sanitize_provider_text`) and client request payloads excluded from logs and HTTP error responses

## CI/CD & Deployment

**Hosting:**
- Frontend: Vercel (reported live at `https://brief-ready-opal.vercel.app/` in `README.md` and `ANTIGRAVITY.md`)
- Backend: Unverified live host discrepancy across repository documentation (`README.md` documents Microsoft Azure App Service; `AGENTS.md` lists Render; `ANTIGRAVITY.md` directs verifying live configuration rather than assuming either; no deployment manifests are committed in the repository)

**CI Pipeline:**
- None detected in repository (no `.github/workflows/`, `vercel.json`, `render.yaml`, `Dockerfile`, or `Procfile` present per `ROUND3_BASELINE.md`)

## Environment Configuration

**Required env vars:**
- Backend (`backend/.env` / platform environment, documented in `backend/.env.example` and `backend/app/core/config.py`):
  - `GEMINI_API_KEY` (required for `/api/analyze`; missing key yields HTTP `503 ai_not_configured`)
  - `GEMINI_MODEL` and/or `GEMINI_MODELS` (at least one required; missing model yields HTTP `503 ai_not_configured`; `ROUND3_BASELINE.md` notes local `backend/.env` sets `GEMINI_MODEL` without `GEMINI_MODELS`, leaving multi-model fallback/cooldown inactive locally unless configured)
  - `GEMINI_MODEL_COOLDOWN_SECONDS` (default `60.0`)
  - `GEMINI_TIMEOUT_SECONDS` (default `45.0`)
  - `CORS_ORIGINS` (default `http://localhost:3000,http://127.0.0.1:3000`)
  - `ALLOWED_HOSTS` (default `localhost,127.0.0.1,testserver`)
  - `MAX_REQUEST_CHARS` (default `15000`), `MAX_BODY_BYTES` (default `65536`), `MIN_REQUEST_CHARS` (default `10`)
  - `APP_NAME`, `APP_ENV`, `DEBUG`
- Frontend (`frontend/.env.local` / Vercel env, documented in `frontend/.env.example` and `frontend/src/lib/api.ts`):
  - `NEXT_PUBLIC_API_BASE_URL` (defaults to `http://127.0.0.1:8000` if unset)

**Secrets location:**
- Local runtime env files `backend/.env` and `frontend/.env.local` exist on disk (gitignored; contents not read)
- Production secrets are managed in the hosting platform dashboards (Vercel for frontend env vars; backend hosting platform for `GEMINI_API_KEY` and backend runtime config)

## Webhooks & Callbacks

**Incoming:**
- None (no WhatsApp, Gmail, Slack, or external webhook endpoints; explicitly out of scope per `AGENTS.md` and `README.md`)

**Outgoing:**
- None (no autonomous client communication or outbound webhooks)

---

*Integration audit: 2026-12-10*
