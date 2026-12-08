# BriefReady

**Evidence-verified AI project brief workspace.**  
BriefReady converts vague, informal client messages into structured, human-reviewable project briefs, clarification questions, and confirmed-only deliverables—without turning AI assumptions into committed scope.

## Live Demo

- **Frontend:** https://brief-ready-opal.vercel.app/

---

## Why BriefReady?

Typical AI prompt-to-brief tools hallucinate unstated timelines, budgets, payment methods, or integrations and blend guesses into deliverables. BriefReady enforces a strict **untrusted-AI** boundary:

- **Every confirmed requirement must carry verbatim evidence** from the preserved original client request.
- **Fabricated or paraphrased AI quotations are deterministically rejected or downgraded** to `UNCLEAR`.
- **Omitted project decisions are surfaced as `MISSING`** across 12 software completeness dimensions—and never enter confirmed scope or deliverables.
- BriefReady provides a human-reviewable workspace where developers can inspect evidence, edit the generated project brief and review deliverables before using or exporting the results.

---

## Core Workflow & Architecture

```mermaid
flowchart LR
    A["Client Request (Verbatim)"] --> B["FastAPI Input & Size Validation"]
    B --> C["Gemini Structured Extractor (Ordered Multi-Model Fallback + Cooldown)"]
    C --> D["Deterministic Evidence Verifier (Python)"]
    D --> E["12-Dimension Completeness Engine"]
    E --> F["Confirmed-Only Brief & Clarification Builder"]
    F --> G["Next.js Review, Highlighting & Export Workspace"]
```

### End-to-End Guarantees (Implemented Round 2 MVP)

1. **Verbatim Input Preservation & Validation**
   - Preserves whitespace and formatting character-for-character (`original_request`).
   - Enforces minimum readable characters (`MIN_REQUEST_CHARS=10`), maximum characters (`MAX_REQUEST_CHARS=15000`), null-byte rejection, and request body size limits (`MAX_BODY_BYTES=65536`).
2. **Three-State Requirement Classification**
   - **`CONFIRMED`**: Explicitly stated requirements backed by a deterministically verified quotation (`EvidenceStatus.VERIFIED`).
   - **`UNCLEAR`**: Ambiguous, subjective, or tentative statements—plus any `CONFIRMED` claim whose quotation could not be verified (`EvidenceStatus.UNSUPPORTED`).
   - **`MISSING`**: Applicable project decisions absent from the client request (`evidence_quote=null`, `EvidenceStatus.NOT_APPLICABLE`).
3. **Deterministic Evidence Verification** (`backend/app/services/evidence_verifier.py`)
   - Normalizes whitespace and Unicode punctuation, respects word boundaries, and splits mixed compound clauses (e.g., separating an owned domain from an unselected hosting provider).
   - Strips fabricated quotes and records transparent verification warnings.
4. **12-Dimension Completeness Framework** (`backend/app/services/completeness.py`)
   - Audits every request across 12 dimensions:
     `budget`, `timeline_constraints`, `users_roles`, `functional_scope`, `design_ux`, `infrastructure_hosting`, `security_privacy`, `maintenance_support`, `acceptance_criteria`, `integrations`, `payments`, and `delivery_fulfillment`.
   - Applies domain-aware applicability and exclusion parsing (so explicitly excluded capabilities such as *"no online payments"* or *"no physical shipping"* do not produce irrelevant gaps or deliverables).
   - Synthetic gaps stay strictly `MISSING` and are blocked from `confirmed_scope` and `deliverables`.
5. **Confirmed-Only Editable Brief, Checklist & Exports** (`backend/app/services/brief_builder.py`, `frontend/`)
   - Generates a Markdown project brief where unresolved items are clearly marked `[To be confirmed]`.
   - Links clarification questions to `UNCLEAR` and `MISSING` items without artificial question caps or Round 3 priority scoring.
   - Interactive workspace with click-to-highlight evidence quotes in the original request, inline brief editing with restore, deliverable progress checklist, and Copy / Download exports (`.md` brief, `.txt` clarification questions, `.txt` deliverables).
6. **Resilient Multi-Model Gemini Client** (`backend/app/services/gemini_client.py`)
   - Uses `google-genai` structured JSON output (`ExtractedAnalysisPayload`) and bounded reasoning (`ThinkingLevel.LOW` for Gemini 3.x models).
   - Supports an ordered model list via `GEMINI_MODELS` (backward compatible with single-model `GEMINI_MODEL`) with thread-safe in-memory per-model `429` cooldown tracking, bounded `503`/`504` retries + fallback, at most one controlled fallback on invalid structured JSON, and fail-fast handling without blind fallback on `400`/`401`/`403`.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | Next.js 16.5 (App Router), React 19, TypeScript 5, Tailwind CSS 4 |
| **Backend** | Python 3.12+, FastAPI, Pydantic v2, `pydantic-settings`, Uvicorn |
| **AI SDK** | `google-genai` (`>=3.7.0,<4.0.0`), `httpx` |
| **Testing** | Pytest + FastAPI `TestClient` (backend), Node built-in test runner + ESLint + `tsc` (frontend) |
| **Architecture** | Intentionally stateless (no database, no user accounts, no autonomous client messaging) |

---

## Repository Structure

```text
BriefReady/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── analyze.py            # POST /api/analyze route
│   │   │   └── health.py             # GET /health route
│   │   ├── core/
│   │   │   └── config.py             # Pydantic Settings (.env + env vars)
│   │   ├── schemas/
│   │   │   └── brief.py              # Request/response models & cross-reference invariants
│   │   ├── services/
│   │   │   ├── analyzer.py           # Analysis orchestration
│   │   │   ├── gemini_client.py      # Gemini SDK client, fallback, cooldowns, sanitized logs
│   │   │   ├── evidence_verifier.py  # Deterministic quote verification & splitting
│   │   │   ├── completeness.py       # 12-dimension completeness & exclusion framework
│   │   │   └── brief_builder.py      # Confirmed-only brief, questions, deliverables
│   │   └── main.py                   # FastAPI app, CORS, TrustedHost, body-size & error handlers
│   ├── tests/                        # Unit & API integration test suite (158 tests)
│   ├── .env.example
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/                      # Next.js App Router pages & styles
│   │   ├── components/               # Workspace, request form, boards, brief editor, checklist
│   │   ├── lib/
│   │   │   ├── api.ts                # Typed backend API client & timeout/error handling
│   │   │   ├── export.ts             # Brief/questions/deliverables formatting, clipboard, download
│   │   │   └── export.test.mjs       # Frontend unit tests
│   │   └── types/brief.ts            # TypeScript API types
│   ├── .env.example
│   └── package.json
└── AGENTS.md                         # Engineering, verification, and roadmap specification
```

---

## Local Setup & Running

### Prerequisites

- **Python 3.12+**
- **Node.js 20+** and **npm**
- A **Google Gemini API key** (Google AI Studio)

### 1. Backend (FastAPI)

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:

- **Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`
- **macOS / Linux:** `source .venv/bin/activate`

Install dependencies and configure environment variables:

```bash
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` and set your server-side Gemini credentials:

```env
GEMINI_API_KEY=your_google_ai_studio_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_MODELS=gemini-3.5-flash-lite,gemini-3.1-flash-lite
GEMINI_MODEL_COOLDOWN_SECONDS=60
GEMINI_TIMEOUT_SECONDS=45
```

Start the API server:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Frontend (Next.js)

In a second terminal:

```bash
cd frontend
npm install
cp .env.example .env.local
```

Ensure `frontend/.env.local` points to your running backend:

```env
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
```

Start the development server:

```bash
npm run dev
```

Open **`http://localhost:3000`** in your browser.

---

## Environment Configuration

### Backend (`backend/.env` or platform environment variables)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | *(required)* | Server-side Google Gemini API key (`SecretStr`, never exposed to clients). |
| `GEMINI_MODEL` | `""` | Single primary model ID (used when `GEMINI_MODELS` is empty). |
| `GEMINI_MODELS` | `""` | Optional comma-separated ordered fallback list (takes precedence over `GEMINI_MODEL` when set, e.g., `gemini-3.5-flash-lite,gemini-3.1-flash-lite`). |
| `GEMINI_MODEL_COOLDOWN_SECONDS` | `60` | Per-model cooldown duration (seconds) after an HTTP `429` in multi-model configs. |
| `GEMINI_TIMEOUT_SECONDS` | `45` | Total request deadline across model attempts and bounded retries (`0 < t <= 120`). |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed CORS origins (`*` is rejected). |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | Allowed HTTP `Host` headers enforced by `TrustedHostMiddleware`. |
| `MAX_REQUEST_CHARS` | `15000` | Maximum allowed client request length in characters. |
| `MAX_BODY_BYTES` | `65536` | Maximum HTTP request body size in bytes. |

**AI Models:** Google Gemini 3.5 Flash Lite (primary configured model) and Gemini 3.1 Flash Lite (fallback model). The application uses structured JSON responses and configurable model fallback handling. Actual availability depends on the Google Gemini API service, account quotas and rate limits.

### Frontend (`frontend/.env.local`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `NEXT_PUBLIC_API_BASE_URL` | `http://127.0.0.1:8000` | Base URL of the FastAPI backend (without trailing slash). |

---

## API Reference

### `GET /health`

Returns service metadata without exposing secrets:

```json
{
  "status": "ok",
  "app_name": "BriefReady API",
  "environment": "development"
}
```

### `POST /api/analyze`

Request body:

```json
{
  "client_request": "Build an online chocolate shop with shopping cart and UPI payments. Need it ASAP and affordable."
}
```

Response (`200 OK`):

- `original_request`: Exact input preserved verbatim.
- `requirements`: Array of `RequirementItem` objects (`CONFIRMED`, `UNCLEAR`, or `MISSING` with `evidence_quote`, `evidence_status`, `evidence_note`).
- `clarification_questions`: Questions targeting `UNCLEAR` and `MISSING` items.
- `project_brief`: `summary`, `confirmed_scope`, `unresolved_decisions` (`[To be confirmed]`), `deliverables`, and `rendered_markdown`.
- `warnings`: Deterministic verification notices (e.g., downgraded unsupported quotes).

Error responses return structured `ErrorResponse` (`error_code`, `message`, `details`) with sanitized messages:
`413 payload_too_large`, `422 validation_error`, `429 rate_limited`, `502 ai_service_unavailable` / `ai_response_invalid`, `503 ai_not_configured`, `504 ai_timeout`.

---

## Security & Trust Boundaries

- **No client-side credentials:** `GEMINI_API_KEY` is stored as Pydantic `SecretStr` on the backend only and scrubbed from provider diagnostic logs (`[REDACTED]`).
- **Prompt injection boundary:** Client text is wrapped inside `<client_request>...</client_request>` data delimiters, and model output is validated strictly against `ExtractedAnalysisPayload` before deterministic verification runs.
- **No sensitive prompt logging:** Client request payloads are excluded from server logs and error responses.
- **Strict HTTP surface:** Explicit `CORS_ORIGINS` (wildcard `*` rejected), `TrustedHostMiddleware`, and `enforce_max_body_size` middleware.

---

## Verification & Tests

### Backend Test Suite (158 tests)

Covers schemas, configuration/env loading, health & security middleware, deterministic evidence verification, 12-dimension cross-domain completeness, brief/deliverable building, multi-model Gemini fallback/cooldowns (with mocked GenAI clients), and `/api/analyze` integration flows:

```bash
cd backend
python -m pytest -v
```

### Frontend Checks & Unit Tests

```bash
cd frontend
npm run lint
npx tsc --noEmit
npm run build
node --experimental-strip-types --test src/lib/export.test.mjs
```

---

## Deployment & Infrastructure

BriefReady uses a separately hosted frontend and backend architecture.

- **Frontend – Vercel:** Hosts the Next.js application and serves the user interface.
- **Backend – Microsoft Azure App Service:** Hosts the Python FastAPI application and handles client requests, AI orchestration, evidence verification and response generation.
- **AI Service – Google Gemini API:** Provides natural-language understanding and structured requirement extraction.
- **Source Control – GitHub:** Maintains the project's source code.

The frontend communicates with the backend through REST API endpoints. The deployed frontend uses `NEXT_PUBLIC_API_BASE_URL` to connect to the Azure-hosted API. Backend environment variables configure the Gemini API credentials, model selection, allowed frontend origins and permitted hostnames.

## Project Scope & Roadmap

- **Implemented (Round 2 MVP):** Verbatim request validation, Gemini structured extraction with multi-model fallback, deterministic evidence verification, 12-dimension completeness discovery, clarification questions, editable confirmed-only brief, deliverables checklist, and copy/download exports.
- **Planned Enhancements (Round 3 — Not Implemented in MVP):**
  - Contradiction / conflict detection across requirements.
  - High / Medium / Low impact-based clarification question prioritization.
  - Reclassification synchronization and custom checklist task persistence.
- **Explicit Non-Goals:** User authentication, database persistence, automated client messaging (WhatsApp/Gmail/Slack), automated pricing quotes, legal contracts, or Gantt charts.
