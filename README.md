# BriefReady

**Evidence-verified AI project brief, completeness, conflict, and refinement workspace.**

BriefReady converts vague, informal client messages into structured, quote-verified project briefs, conflict analyses, prioritized unresolved decisions, clarification questions, and confirmed-only deliverables checklists—without silently turning AI guesses into committed project scope.

> **Submission Context:** Developed by **Team SM51** for **CodeCrafters India 2026 — Round 3**.

---

## Live Application & API Links

- **Live Frontend (Vercel):** https://brief-ready-opal.vercel.app/
- **Backend API (Microsoft Azure):** https://briefready-api-suvakkeen-a9gwbaa2efh4c6dm.centralindia-01.azurewebsites.net
- **Interactive API Documentation (Swagger UI):** https://briefready-api-suvakkeen-a9gwbaa2efh4c6dm.centralindia-01.azurewebsites.net/docs
- **GitHub Repository:** https://github.com/suvakkeenmanoj/BriefReady

---

## Problem Statement

Early software discovery often begins with scattered, informal client messages—WhatsApp notes, emails, or call summaries—that mix concrete requirements with vague wishes, internal contradictions, and critical omissions. Traditional prompt-to-brief workflows introduce four recurring engineering risks:

1. **Silent AI Hallucination:** LLMs invent unstated timelines, budgets, payment methods, or integrations and present them alongside verified client commitments.
2. **Evidence-to-Question Mismatch:** Clarification generators ask questions already answered in the prompt or miss subtle conditional ambiguities and multi-passage exclusions.
3. **Undetected Rule Conflicts:** Contradictory requirements or overlapping conditional pricing/shipping exceptions across distant paragraphs go unnoticed or are falsely reconciled by guessing precedence.
4. **Unprioritized & Fragile Iteration:** Every unanswered question looks equally urgent, developer implementation details clutter client questionnaires, and multi-turn client clarifications either lose prior context or require storing unbounded chat histories.

---

## Proposed Solution

BriefReady solves these problems with an **untrusted-AI, deterministic-verification** architecture:

- **Google Gemini** is used strictly as a structured extraction component inside delimited untrusted-data blocks (`<client_request>`, `<original_request>`, `<latest_clarification_response>`).
- **Deterministic Python services** verify every supporting quotation against its exact source document and character offsets, evaluate contradictions vs. compatible conditional overlaps, audit completeness across 12 software dimensions, rank unresolved decisions by impact, separate client decisions from developer implementation notes, and assemble a confirmed-only `ProjectBrief`.
- **Browser-local workspace persistence** stores lightweight multi-project snapshots in native IndexedDB (`briefready_workspace`) with latest-stage clarification reconciliation (`POST /api/clarify`), deterministic requirement reclassification (`POST /api/reclassify`), strict JSON project import/export, and Markdown/plain-text workspace exports.

---

## Product Overview

BriefReady sits between raw client discovery messages and engineering sprint planning. A user pastes an informal request, inspects extracted requirements classified strictly as `CONFIRMED`, `UNCLEAR`, or `MISSING`, clicks verified evidence quotes to highlight exact passages in the preserved original request or latest clarification text, resolves contradictions or conditional overlaps, answers open questions over iterative client clarification rounds, manually reclassifies ambiguous items where needed, edits and preserves custom brief drafts, tracks deliverables, and exports client-ready briefs or JSON project snapshots.

---

## Complete Feature List

- **Verbatim Input Validation & Preservation:** Preserves exact character-for-character formatting (`original_request`), enforces length limits, rejects null bytes and unreadable text, and blocks baseline mutation after initial project creation.
- **Three-State Classification (`CONFIRMED` / `UNCLEAR` / `MISSING`):** Guarantees every `CONFIRMED` item has deterministically verified quotation evidence and prevents `MISSING` items from carrying fabricated quotes or entering committed deliverables.
- **Multi-Passage & Multi-Source Evidence Traceability:** Tracks exact character `start_offset` / `end_offset` spans tagged by `original_request`, `latest_clarification_response`, or `previous_accepted_stage`.
- **Compound Requirement Subfacet Decomposition:** Splits mixed clauses (such as mobile/desktop responsiveness vs. subjective "simple, attractive design" aesthetics) while deliberately preserving combined requirements like `"System performance and usability"` intact.
- **Deterministic Conflict Intelligence:** Detects `CONTRADICTION`, `CONDITIONAL_OVERLAP`, and `POSSIBLE_CONFLICT` relationships across sentences, distant paragraphs, and clarification turns with `UNRESOLVED`, `NEEDS_REVIEW`, and `RESOLVED` statuses.
- **12-Dimension Context-Aware Completeness Engine:** Discovers missing decisions across 12 domains only when applicable to the request's domain, operating environment, and explicit exclusions.
- **Impact-Based Decision Prioritisation & Ownership Separation:** Ranks eligible `UNCLEAR`, `MISSING`, and conflict targets as `HIGH`, `MEDIUM`, or `LOW` severity using a 5-factor model (`scope`, `budget_cost`, `timeline`, `architecture`, `operational_risk`) and separates `CLIENT` business decisions from `DEVELOPER` technical notes.
- **Interactive Multi-Turn Refinement & Human Reclassification:** Reconciles new client answers against the prior snapshot (`ANSWERED`, `PARTIALLY_ANSWERED`, `UNANSWERED`, `SUPERSEDED`) and requirement changes (`UNCHANGED`, `NEW`, `CHANGED`, `SUPERSEDED`, `CONFLICTED`), plus one-click deterministic status reclassification.
- **Multi-Project IndexedDB Workspace & Portable Exports:** Create, rename, switch, delete, export/import validated JSON project files (up to 1 MB), track custom checklist tasks, preserve user edits to Markdown brief drafts across refinement turns, and copy/download Markdown or plain-text summaries.

---

## Round 2 Improvements Delivered in Round 3

BriefReady Round 3 addresses the core Round 2 limitations (`L1`–`L4` in `ANTIGRAVITY.md`) and delivers all three committed Round 3 milestones plus post-milestone quality refinements:

### 1. Evidence Intelligence and Conflict Detection
- **Source-Isolated Verification (`evidence_verifier.py`):** Verifies single and multi-passage quotations deterministically across `original_request` and `latest_clarification_response`, normalizes curly quotes/dashes/non-breaking spaces while mapping exact character offsets back to the unmutated source string, and validates Unicode combining-character boundaries.
- **Contradiction vs. Conditional Overlap Analysis (`conflict_analyzer.py`):** Distinguishes genuine contradictions (e.g., universal `"free for all orders"` vs. `"₹50 below ₹2,000"`, mutually exclusive payment modes, or disjoint timeline/budget intervals) from compatible conditional exceptions or orthogonal surcharges (`CONDITIONAL_OVERLAP` / `POSSIBLE_CONFLICT`) without inventing precedence rules.
- **Cross-Stage Conflict Resolution & Downgrade Guard:** Automatically downgrades contradicted `CONFIRMED` items to `UNCLEAR` with clear notes and preserves verified non-conflicted items.

### 2. Impact-Based Decision Prioritisation
- **Deterministic 5-Factor Scoring (`prioritizer.py`):** Evaluates eligible unresolved requirements and active conflicts across `scope`, `budget_cost`, `timeline`, `architecture`, and `operational_risk` (`0–3` each, max base `15` plus bounded dependency bonus up to `2`), mapping scores to monotonic ranked `HIGH`, `MEDIUM`, and `LOW` decisions (`HIGH >= 9`, `MEDIUM >= 5`, `LOW < 5`) alongside plain-English `reason` and `risk_if_unresolved`.
- **Context-Aware Completeness (`completeness.py`):** Checks whether decisions are already answered semantically at sub-decision granularity (distinguishing confirmed deposit from pending milestone schedules, denied vs. confirmed payment providers, and free shipping vs. courier selection) and tailors applicability by inferred domain profile and domain confidence.
- **Client vs. Developer Ownership (`DecisionOwner`):** Separates client business decisions from internal technical choices (`DEVELOPER` items such as database selection, CSP/CORS, or internal caching), keeping engineering items visible in `Developer Implementation Notes` while excluding them from client questionnaires—unless the client explicitly specified conflicting technical constraints.

### 3. Interactive Refinement and Reclassification
- **Stateless Latest-Stage Clarification (`clarification_reconciler.py`):** Reconciles a new client clarification response (`POST /api/clarify`) using only `original_request`, `latest_clarification_response`, and `previous_analysis`—eliminating unbounded conversation transcripts while preserving Stage `N-1` provenance as `previous_accepted_stage`.
- **Deterministic Reclassification (`POST /api/reclassify`):** Lets humans promote verified `UNCLEAR` items to `CONFIRMED`, downgrade `CONFIRMED` to `UNCLEAR`/`MISSING` (clearing evidence cleanly on `MISSING`), and immediately recompute conflicts, questions, priorities, deliverables, and the project brief without an extra LLM call.
- **Persistent Browser Workspace & JSON Portability (`storage.ts`, `project_io.ts`):** Stores multiple independent projects in IndexedDB (`projects` and `meta` stores) with atomic multi-store commits, last-known-good snapshot preservation on failed API calls, custom checklist tasks, and schema-validated JSON import/export with duplicate-ID collision handling.

### Additional Post-Milestone Refinements
- **Universal Domain-Agnostic Requirement Intelligence:** Prevents cross-domain mislabeling (e.g., stops `"shipment schedule"` in internal manufacturing apps from triggering e-commerce checkout/shipping boilerplate, routes explicit future-phase deferrals into `Future-Phase Scope Notes`, and keeps `"care delivery"` / `"course delivery"` distinct from parcel logistics).
- **Context-Aware Security & Operating Environment Checks:** Replaces generic regulatory assumptions (`GDPR` / `DPDP` / verification-code boilerplate) with questions tailored to internal ops, healthcare, education, finance, or storefront contexts; detects missing physical operating environments (`office desktop computers`, `shared factory-floor terminals`, `consultation rooms`, `warehouse terminals`) even alongside combined UI/performance items.
- **Severity-First Presentation & Canonical `ProjectBrief` Sync:** Replaces raw score badges in the UI with clear `High severity` / `Medium severity` / `Low severity` consequence cards and keeps all canonical sections (`Summary`, `Confirmed Scope`, `Unresolved Decisions`, `Future-Phase Scope Notes`, `Superseded / Removed from Scope`, `Developer Implementation Notes`, `Client Clarification Questions`, `Deliverables Checklist`) synchronized across the UI preview, generated Markdown, custom preserved draft edits, and workspace TXT/Markdown exports.

---

## Detailed Feature Descriptions

1. **Deterministic Evidence Verification & Compound Splitting:** Rejects paraphrased or fabricated Gemini quotes, collects multi-passage `evidence_items`, strips denied/excluded clauses when assessing affirmative scope, and decomposes mixed UI/brand passages into independent subfacets while protecting combined items like `"System performance and usability"`.
2. **Conditional & Interval Conflict Reasoning:** Parses currency thresholds (including decimals like `$10.10` vs. `$10.90`), budget caps/floors, timeline ranges (`2 to 4 weeks` vs. `2 weeks`), and payment exclusions (`online payments only` removing earlier COD). Links conflicts bidirectionally (`ConflictItem.linked_question_id` ↔ `ClarificationQuestion.linked_conflict_id`).
3. **12-Dimension Completeness Audit:** Evaluates `budget`, `timeline_constraints`, `users_roles`, `functional_scope`, `design_ux`, `infrastructure_hosting`, `security_privacy`, `maintenance_support`, `acceptance_criteria`, `integrations`, `payments`, and `delivery_fulfillment`.
4. **Clarification Question Deduplication & Quality Guards:** Deduplicates overlapping candidate and completeness questions using subfacet/decision-topic tokens, prioritizes conflict-linked questions, suppresses questions already satisfied by verified evidence or marked `DEVELOPER`/`is_future_phase`, and guards against unsolicited technical jargon.
5. **Project Brief & Custom Draft Preservation:** `EditableBriefPanel` renders all non-empty canonical brief sections alongside a live Markdown editor. Submitting `/api/clarify` or `/api/reclassify` auto-updates the draft when unedited and preserves the user's custom edits if already modified (with a one-click `Restore generated brief` reset).
6. **Multi-Format Exports:** Copies or downloads standalone Markdown brief (`.md`), plain-text clarification questions (`.txt`), deliverables checklist (`.txt`), complete workspace summary (`.md` or `.txt`), and validated portable project snapshots (`.json`).

---

## System Architecture

BriefReady follows a decoupled client–server architecture with strict separation between untrusted LLM extraction and deterministic verification logic:

```mermaid
flowchart LR
    UI["Next.js 16 Workspace UI\n(React 19 + TypeScript + Tailwind 4)"]
    IDB[("Browser IndexedDB\nbriefready_workspace\n(projects + meta stores)")]
    API["FastAPI Security & Routes\nTrustedHost, CORS, Size Caps\n/health, /api/analyze, /api/clarify, /api/reclassify"]
    LLM["GeminiRequirementExtractor\ngoogle-genai + Fallback + Cooldowns"]
    VER["Evidence Verifier\nQuotes, Offsets, Subfacets"]
    CONF["Conflict Analyzer\nContradictions & Conditional Rules"]
    COMP["12-Dim Completeness Engine\nContext, Exclusions, Ownership"]
    REC["Clarification Reconciler\nStage N vs Stage N-1 + /reclassify"]
    PRIO["Deterministic Prioritiser\n5-Factor Impact & Severity"]
    BRIEF["Brief & Deliverables Builder\nConfirmed Scope + Synced Sections"]

    UI <-->|"Active snapshots, custom edits, JSON IO"| IDB
    UI -->|"HTTPS JSON (POST /api/analyze, /clarify, /reclassify)"| API
    API --> LLM
    LLM -->|"Untrusted Extracted Payload"| VER
    VER --> CONF
    CONF --> COMP
    API -->|"/api/clarify or /api/reclassify"| REC
    REC --> VER
    COMP --> PRIO
    PRIO --> BRIEF
    BRIEF -->|"Validated AnalysisResponse JSON"| API
    API --> UI
```

### Request Flows

1. **Initial Analysis (`POST /api/analyze`):** Validates input bounds → extracts structured JSON via `GeminiRequirementExtractor` → runs `verify_requirements` → `analyze_conflicts` → `evaluate_completeness` → `build_clarification_questions` & `reconcile_conflict_questions` → `prioritize_decisions` → `build_project_brief` → returns validated `AnalysisResponse`.
2. **Clarification Reconciliation (`POST /api/clarify`):** Validates `original_request` matches `previous_analysis.original_request` → extracts updates via Gemini across `<original_request>`, compact `<previous_analysis_summary>`, and `<latest_clarification_response>` → rolls prior-stage quotes to `previous_accepted_stage` → reconciles question resolutions & requirement changes (`NEW`, `CHANGED`, `SUPERSEDED`, `CONFLICTED`) → reruns conflict, completeness, prioritisation, and brief generation.
3. **Human Reclassification (`POST /api/reclassify`):** Pure deterministic server endpoint (no Gemini call) verifying reclassification invariants and rebuilding conflicts/questions/priorities/brief synchronously.

---

## Technology Stack

| Layer | Technologies & Versions Verified in Repo |
| :--- | :--- |
| **Frontend** | Next.js `16.5.0` (App Router, Turbopack), React `19.3.1`, TypeScript `^5` (strict mode), Tailwind CSS `4.3.3` |
| **Backend** | Python `3.12+` (`3.12.10` locally verified), FastAPI `>=0.165.0,<0.166.0`, Pydantic `>=2.9.0,<3.0.0`, `pydantic-settings >=2.6.0`, Uvicorn `>=0.32.0` |
| **AI Integration** | Google Gemini via `google-genai >=3.7.0,<4.0.0`, `httpx >=0.27.0` |
| **Browser Persistence** | Native IndexedDB (`briefready_workspace` with `projects` & `meta` stores) + validated JSON import/export |
| **Testing & Quality** | `pytest >=8.3.0`, FastAPI `TestClient`, ESLint `^10` (`eslint-config-next`), TypeScript `tsc --noEmit`, Node.js built-in `node:test` runner |
| **Hosting** | Vercel (Frontend), Microsoft Azure App Service (Backend), GitHub (Source control) |

---

## Project Directory Structure

```text
BriefReady/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── __init__.py               # Registers health, analyze, and clarify/reclassify routers
│   │   │   ├── health.py                 # GET /health
│   │   │   ├── analyze.py                # POST /api/analyze
│   │   │   └── clarify.py                # POST /api/clarify & POST /api/reclassify
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   └── config.py                 # Typed Settings (.env + platform environment variables)
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   └── brief.py                  # Domain & API Pydantic v2 models + cross-reference invariants
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── analyzer.py               # Initial analysis orchestration
│   │   │   ├── gemini_client.py          # Gemini GenAI client, fallback order, 429 cooldowns, secret redaction
│   │   │   ├── evidence_verifier.py      # Verbatim quote/offset checks & compound subfacet splitting
│   │   │   ├── conflict_analyzer.py      # Deterministic contradiction & conditional-overlap engine
│   │   │   ├── completeness.py           # 12-dimension completeness, domain context, ownership classifier
│   │   │   ├── prioritizer.py            # Deterministic 5-factor impact scoring & ranking
│   │   │   ├── clarification_reconciler.py # Latest-stage clarification reconciliation & reclassification
│   │   │   └── brief_builder.py          # Confirmed-only brief, clarification links & deliverables
│   │   ├── __init__.py
│   │   └── main.py                       # FastAPI factory, TrustedHost, CORS, body-size & error handlers
│   ├── tests/                            # 13 pytest suites (305 unit & mocked API integration tests)
│   ├── .env.example
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/                          # Next.js App Router layout, global styles & entry page
│   │   ├── components/                   # Workspace, project switcher, conflict/priority/brief panels & UI tests
│   │   ├── lib/
│   │   │   ├── api.ts                    # Typed fetch client & strict runtime response validation guards
│   │   │   ├── storage.ts                # IndexedDB repository + in-memory test driver
│   │   │   ├── project_io.ts             # Schema-validated 1 MB JSON export/import & collision detection
│   │   │   ├── export.ts                 # Markdown & plain-text brief, question, deliverable & workspace exports
│   │   │   ├── useTimedFeedback.ts
│   │   │   └── *.test.mjs                # Frontend unit test suites
│   │   └── types/brief.ts                # TypeScript API & workspace contracts
│   ├── .env.example
│   ├── eslint.config.mjs
│   ├── next.config.ts
│   ├── package.json
│   └── tsconfig.json
├── .planning/                            # GSD Round 3 research, plans, and milestone summaries
├── AGENTS.md                             # Engineering standards and constraints
├── ANTIGRAVITY.md                        # Round 3 specification and acceptance criteria
├── ROUND3_BASELINE.md                    # Milestone 0 audit baseline
└── README.md
```

---

## Application Workflow

1. **Create or Select Project:** Open a workspace in `ProjectSwitcherBar` (automatically persisted in IndexedDB, or start from an imported `.json` snapshot).
2. **Paste Client Request:** Enter the informal client message (`10–15,000` characters) in `RequestInputForm` and run **Analyze Request**.
3. **Inspect Evidence & Conflicts:** Review `CONFIRMED`, `UNCLEAR`, `MISSING`, future-phase, and developer items on `RequirementsBoard`; click any verified quote badge to highlight exact spans in `OriginalRequestPanel` or `ClarificationResponsePanel`; inspect `ConflictsPanel` for contradictions or conditional overlaps.
4. **Prioritize & Answer Clarifications:** Review `DecisionPrioritiesPanel` (ranked `HIGH`/`MEDIUM`/`LOW` severity with consequence & risk details) and copy `ClarificationQuestionsPanel` items to send to the client.
5. **Submit Latest Clarification & Reconcile:** Paste the client's response in `ClarificationResponsePanel` to run `POST /api/clarify`. Review answered/superseded questions and requirement status diffs (`NEW`, `CHANGED`, `SUPERSEDED`, `CONFLICTED`), or use **Reclassify** on individual requirements (`POST /api/reclassify`).
6. **Refine Brief, Track Deliverables & Export:** Edit `EditableBriefPanel` (custom edits are preserved automatically), check off items or add custom workspace tasks in `DeliverablesChecklistPanel`, and download `.md`, `.txt`, or portable `.json` files.

---

## API Endpoints & Descriptions

All endpoints are served from the FastAPI application (`backend/app/main.py`) with interactive OpenAPI docs at `/docs`.

| Method & Path | Request Model | Response Model | Purpose |
| :--- | :--- | :--- | :--- |
| `GET /health` | — | `HealthResponse` | Returns `{"status": "ok", "app_name": ..., "environment": ...}` without exposing credentials. |
| `POST /api/analyze` | `AnalysisRequest` (`client_request`) | `AnalysisResponse` | Runs initial Gemini extraction + deterministic verification, conflicts, completeness, prioritisation, and brief generation (`64 KB` max body). |
| `POST /api/clarify` | `ClarifyRequest` (`original_request`, `latest_clarification_response`, `previous_analysis`) | `AnalysisResponse` | Reconciles latest client clarification against the baseline request and prior analysis snapshot (`512 KB` default max body). |
| `POST /api/reclassify` | `ReclassifyApiRequest` (`original_request`, optional `latest_clarification_response`, `current_analysis`, `requirement_id`, `target_status`) | `AnalysisResponse` | Deterministically reclassifies an existing requirement (`CONFIRMED` requires verified evidence) and resynchronizes conflicts, questions, priorities, deliverables, and brief (`512 KB` default max body). |

Structured error responses use `ErrorResponse` (`error_code`, `message`, `details`) without leaking stack traces or user prompts across status codes `400` (`invalid_content_length`), `404` (`requirement_not_found`), `413` (`payload_too_large`), `422` (`validation_error`), `429` (`rate_limited`), `502` (`ai_service_unavailable` / `ai_response_invalid`), `503` (`ai_not_configured`), and `504` (`ai_timeout`).

---

## Installation and Local Setup

### Prerequisites
- **Python 3.12+** (tested locally with Python `3.12.10`)
- **Node.js 20+** and **npm** (tested locally with Node `v24.16.0` / npm `11.13.0`)
- A **Google Gemini API key** (Google AI Studio)

### Backend Setup (Windows PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

*(macOS / Linux activation: `source .venv/bin/activate` and `cp .env.example .env`)*

### Frontend Setup (Windows PowerShell)

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local
```

---

## Environment Variable Configuration

Never commit `.env` or `.env.local` files or real credentials. Use the provided templates (`backend/.env.example` and `frontend/.env.example`).

### Backend (`backend/.env` or hosting environment variables)

| Variable | Default in `config.py` | Validated Bounds / Behavior | Purpose |
| :--- | :--- | :--- | :--- |
| `APP_NAME` | `BriefReady API` | string | Service display title in OpenAPI & `/health`. |
| `APP_ENV` | `development` | string | Environment label returned by `/health`. |
| `DEBUG` | `false` | boolean | FastAPI debug flag (keep `false` in production). |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | CSV origins (`*` is rejected) | Explicit frontend origins permitted by CORS middleware. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | CSV hostnames | Host headers allowed by `TrustedHostMiddleware`. |
| `MIN_REQUEST_CHARS` | `10` | `>= 1` | Minimum non-whitespace characters for `client_request`. |
| `MAX_REQUEST_CHARS` | `15000` | `100 .. 100000` | Maximum characters for requests and clarifications. |
| `MAX_BODY_BYTES` | `65536` | `1024 .. 1048576` | HTTP body size cap (`64 KB`) for `/api/analyze`. |
| `MAX_CLARIFY_BODY_BYTES` | `524288` | `1024 .. 2097152` | HTTP body size cap (`512 KB`) for `/api/clarify` & `/api/reclassify`. |
| `GEMINI_API_KEY` | `None` *(required for AI routes)* | `SecretStr` | Server-side Google Gemini API key (never exposed to clients). |
| `GEMINI_MODEL` | `""` | string | Single primary Gemini model ID (used if `GEMINI_MODELS` is empty; `.env.example` documents compatible models `gemini-3.5-flash-lite,gemini-3.1-flash-lite`). |
| `GEMINI_MODELS` | `[]` | CSV list (deduplicated) | Ordered multi-model fallback list (takes precedence over `GEMINI_MODEL`). |
| `GEMINI_MODEL_COOLDOWN_SECONDS` | `60.0` | `1.0 .. 86400.0` | Per-model cooldown window after HTTP `429` in multi-model configs. |
| `GEMINI_TIMEOUT_SECONDS` | `45.0` | `0 < t <= 120.0` | Request budget across model attempts and bounded retries. |

### Frontend (`frontend/.env.local`)

| Variable | Default in `.env.example` | Purpose |
| :--- | :--- | :--- |
| `NEXT_PUBLIC_API_BASE_URL` | `http://127.0.0.1:8000` | Base URL of the FastAPI backend (without trailing slash). |

---

## Running the Backend

From `c:\BriefReady\backend` in Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Verify the local server health endpoint in a second terminal:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Swagger UI is available locally at `http://127.0.0.1:8000/docs`.

---

## Running the Frontend

From `c:\BriefReady\frontend` in Windows PowerShell (with `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000` in `.env.local`):

```powershell
npm run dev
```

Open **`http://localhost:3000`** in your browser. To verify a production frontend build locally:

```powershell
npm run build
npm run start
```

---

## Running Backend and Frontend Tests

### Backend Verification (Windows PowerShell)

From `c:\BriefReady\backend`:

```powershell
.\.venv\Scripts\python.exe -m compileall -q app tests
.\.venv\Scripts\python.exe -m pytest -v --tb=short -ra
```

Latest locally observed run: **`305 passed in 10.34s`** (`0` failed, `0` skipped) across all 13 test modules (`test_analyze_api.py`, `test_brief_builder.py`, `test_clarification_reconciler.py`, `test_clarify_api.py`, `test_completeness.py`, `test_config.py`, `test_conflict_analyzer.py`, `test_evidence_verifier.py`, `test_gemini_client.py`, `test_health.py`, `test_prioritizer.py`, `test_schemas.py`, `test_universal_intelligence.py`). Backend API and Gemini client tests use mocked `genai` clients so they run deterministically without live quota consumption.

### Frontend Verification (Windows PowerShell)

From `c:\BriefReady\frontend`:

```powershell
npm run lint
npx tsc --noEmit
node --test src/lib/api.test.mjs src/lib/export.test.mjs src/lib/storage.test.mjs src/lib/project_io.test.mjs src/components/ui_wave3_contract.test.mjs
npm run build
```

Latest locally observed runs: ESLint exited `0`, `tsc --noEmit` exited `0`, Node tests reported **`30 passed, 0 failed, 0 skipped`**, and `npm run build` compiled and pre-rendered static routes successfully. *(Note: Automated live-browser E2E tests against the deployed URLs and live Gemini API were not executed as part of the offline test suite.)*

---

## Production Deployment Information

BriefReady uses two independently hosted tiers connected over HTTPS REST:

- **Frontend — Vercel:** Hosts the Next.js App Router application at https://brief-ready-opal.vercel.app/. Configure `NEXT_PUBLIC_API_BASE_URL` in Vercel environment variables to point to the Azure backend origin without a trailing slash (`https://briefready-api-suvakkeen-a9gwbaa2efh4c6dm.centralindia-01.azurewebsites.net`).
- **Backend — Microsoft Azure App Service (`centralindia-01`):** Hosts the FastAPI service at https://briefready-api-suvakkeen-a9gwbaa2efh4c6dm.centralindia-01.azurewebsites.net with interactive OpenAPI documentation at `/docs`. Platform application settings configure `GEMINI_API_KEY`, `GEMINI_MODEL` / `GEMINI_MODELS`, `CORS_ORIGINS` (set explicitly to the Vercel frontend origin), `ALLOWED_HOSTS` (including the Azure hostname), and runtime limits.

*(No `.env` secrets or deployment tokens are committed to this repository; platform environment variables are managed directly in Vercel and Azure App Service.)*

---

## Security Considerations

- **Server-Side AI Credentials:** `GEMINI_API_KEY` is loaded via Pydantic `SecretStr` on the backend only, never included in client bundles or `/health` output, and masked (`[REDACTED]`) in diagnostic error formatting.
- **Prompt Injection Boundary:** Client messages and clarification responses are wrapped in XML data delimiters inside system prompts, and all LLM JSON outputs are parsed as untrusted input against Pydantic schemas before deterministic verification runs.
- **No Sensitive Prompt Logging:** Server logs record sanitized request IDs, stage markers, and model metadata without logging user request bodies or error stack traces.
- **HTTP Hardening:** Enforces `TrustedHostMiddleware`, explicit non-wildcard `CORS_ORIGINS`, `allow_credentials=False`, `GET`/`POST`/`OPTIONS` method allowlist, and route-specific body limits (`MAX_BODY_BYTES`, `MAX_CLARIFY_BODY_BYTES`).
- **Safe Client Storage & JSON Import Validation:** JSON imports reject payloads over 1 MB, check nesting depth and unknown keys via strict allowlists, and recursively block prototype-pollution keys (`__proto__`, `constructor`, `prototype`). Browser persistence displays an explicit disclosure that IndexedDB data is local to the device/browser, unencrypted, and not a cloud backup or security boundary.

---

## Current Limitations

- **No Server Database or User Accounts:** Workspaces are persisted locally in the user's browser (`IndexedDB`) rather than a multi-user backend database; clearing browser site data removes local projects unless exported as `.json`.
- **External Gemini Dependency:** Live extraction and clarification reconciliation rely on upstream Google Gemini API availability, configured model access, and account quotas/rate limits (though failed calls preserve the last known-good snapshot).
- **Deterministic NLP Heuristic Bounds:** Evidence verification, conflict detection, completeness checks, and ownership classification rely on deterministic pattern/interval logic and may not capture unusual phrasing without manual **Reclassify** review.
- **Export Formats Only:** BriefReady exports Markdown (`.md`), plain text (`.txt`), and project JSON (`.json`); binary `.pdf`/`.docx` rendering and direct third-party issue-tracker or messaging integrations are not implemented.
- **Mocked AI in Automated Tests:** The 305 backend and 30 frontend automated checks verify deterministic logic and mocked API boundaries offline; live production smoke testing is a manual deployment verification step.

---

## Future Roadmap

Potential post-Round 3 enhancements beyond the current codebase:

- **Authenticated Cloud Sync:** Optional user authentication and server-side workspace storage for cross-device and team collaboration.
- **Rich Document Ingestion:** Direct parsing of multi-file RFPs, PDFs, or meeting transcripts with page/section source locators.
- **Automated Live E2E Suite:** Scheduled Playwright/browser smoke verification against staging deployments.
- **Additional Export & Workflow Integrations:** PDF/DOCX brief formatting and optional issue-tracker export adapters (keeping human review mandatory before sending).

---

## Team & Project Information

- **Team:** SM51
- **Event:** CodeCrafters India 2026 — Round 3
- **GitHub Repository:** https://github.com/suvakkeenmanoj/BriefReady

---

## Acknowledgements

Built using Google Gemini (`google-genai`), FastAPI, Pydantic, Uvicorn, Next.js, React, TypeScript, Tailwind CSS, Vercel, and Microsoft Azure App Service for CodeCrafters India 2026.
