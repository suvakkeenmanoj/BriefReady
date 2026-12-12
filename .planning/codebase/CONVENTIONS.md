# Coding Conventions

**Analysis Date:** 2026-12-10

## Naming Patterns

**Files:**
- **Backend Python (`backend/app/`):** Use `snake_case.py` for all modules and test files (`evidence_verifier.py`, `brief_builder.py`, `gemini_client.py`, `test_analyze_api.py`). Package directories use `snake_case` with `__init__.py` barrel exports (`backend/app/api/__init__.py`, `backend/app/schemas/__init__.py`, `backend/app/services/__init__.py`).
- **Frontend React components (`frontend/src/components/`):** Use `PascalCase.tsx` matching the exported component name (`BriefReadyWorkspace.tsx`, `RequirementCard.tsx`, `OriginalRequestPanel.tsx`, `ActionFeedbackBanner.tsx`).
- **Frontend utilities & types (`frontend/src/lib/`, `frontend/src/types/`):** Use `camelCase` for React hooks (`useTimedFeedback.ts`), lowercase/kebab-style single nouns for utility/type modules (`api.ts`, `export.ts`, `brief.ts`), and `*.test.mjs` for Node test runner suites (`export.test.mjs`). Next.js App Router entry files follow framework conventions (`page.tsx`, `layout.tsx`, `globals.css`).

**Functions:**
- **Python:** Use `snake_case` for public functions and route handlers (`analyze_client_request`, `verify_quote`, `build_project_brief`, `create_app`). Prefix internal helpers and private module constants/functions with a leading underscore (`_require_non_blank`, `_parse_csv_list`, `_validate_configured_length`, `_compute_timeout_ms`).
- **TypeScript/React:** Use `PascalCase` for React components (`RequirementCard`, `Header`, `BriefReadyWorkspace`) and `camelCase` for functions, hooks, and event handlers (`analyzeClientRequest`, `validateClientRequest`, `toggleDeliverableById`, `useTimedFeedback`, `handleAnalyze`). Prefix boolean checks with `is` (`isAnalysisResponse`, `isBriefEdited`, `isRecord`) and runtime type guards with `is<TypeName>`.

**Variables & Constants:**
- **Python:** Use `snake_case` for variables and parameters (`verbatim_request`, `resolved_settings`, `extracted_payload`), and `UPPER_SNAKE_CASE` for module-level constants (`MIN_CLIENT_REQUEST_CHARS`, `MAX_CLIENT_REQUEST_CHARS`, `BACKEND_ENV_FILE`, `COMPLETENESS_DIMENSIONS`, `VERIFIED_STRUCTURED_MODEL_ORDER`).
- **TypeScript:** Use `camelCase` for variables and props (`requestText`, `briefDraft`, `isHighlighted`, `onHighlightQuote`), and `UPPER_SNAKE_CASE` for module-level constants and style lookup maps (`MIN_CLIENT_REQUEST_CHARS`, `MAX_CLIENT_REQUEST_CHARS`, `BRIEF_EXPORT_FILENAME`, `STATUS_BADGE_STYLES`, `EVIDENCE_BADGE_STYLES`, `VALID_REQUIREMENT_STATUSES`).

**Types & Classes:**
- **Python:** Use `PascalCase` for Pydantic models, `StrEnum` enums, dataclasses, and custom exceptions (`AnalysisRequest`, `RequirementItem`, `RequirementStatus`, `EvidenceStatus`, `GeminiRequirementExtractor`, `GeminiIntegrationError`, `RequestLimitValidationError`). Suffix internal test doubles with descriptive names (`_AsyncModels`).
- **TypeScript:** Use `PascalCase` for `interface` and `type` definitions (`RequirementItem`, `AnalysisResponse`, `ActionFeedback`, `CopyResult`, `RequirementCardProps`). Suffix component prop interfaces with `Props` (`RequirementCardProps`, `HeaderProps`, `ActionFeedbackBannerProps`).

## Code Style

**Formatting:**
- **Frontend:** No Prettier config file (`.prettierrc*`) exists in the repository; TypeScript files follow 2-space indentation, double quotes, trailing commas in multiline objects/arrays, and semicolons (observed in `frontend/src/lib/api.ts`, `frontend/src/lib/export.ts`, and `frontend/src/components/RequirementCard.tsx`).
- **Backend:** No `pyproject.toml` Ruff/Black section exists (only `[tool.pytest.ini_options]` in `backend/pyproject.toml`); Python code follows PEP 8 with 4-space indentation, double quotes, and trailing commas in multiline argument/collection blocks.

**Linting & Type Checking:**
- **Frontend ESLint (`frontend/eslint.config.mjs`):** Uses ESLint v10 flat config (`defineConfig`) extending `eslint-config-next/core-web-vitals` and `eslint-config-next/typescript`, ignoring `.next/**`, `out/**`, `build/**`, and `next-env.d.ts`. Run via `npm run lint` inside `frontend/`.
- **Frontend TypeScript (`frontend/tsconfig.json`):** Enforces `"strict": true`, `"noEmit": true`, `"isolatedModules": true`, `"module": "esnext"`, `"moduleResolution": "bundler"`, `"jsx": "react-jsx"`, and `"target": "ES2017"`. Run via `npx tsc --noEmit` inside `frontend/`.
- **Backend Typing:** Use Python 3.12+ union syntax (`str | None`, `Settings | None`) and `collections.abc` imports (`Generator`, `AsyncIterator`, `Callable`) rather than legacy `typing.Optional` or `typing.Generator` (observed in `backend/app/main.py`, `backend/app/services/analyzer.py`, `backend/tests/conftest.py`).

**Frontend Styling & Accessibility (`AGENTS.md`, `frontend/src/components/`):**
- Use Tailwind CSS v4 utility classes directly in JSX without generic dashboard template clutter.
- Include explicit `focus-visible` outlines/rings, semantic elements (`<header>`, `<article>`, `<blockquote>`), ARIA live regions (`role={isError ? "alert" : "status"}`, `aria-live="polite"` in `frontend/src/components/ActionFeedbackBanner.tsx`), and `prefers-reduced-motion` checks (`window.matchMedia("(prefers-reduced-motion: reduce)").matches` in `frontend/src/components/BriefReadyWorkspace.tsx`).
- Add `"use client";` directive at the top of client components and client-only hooks (`frontend/src/components/BriefReadyWorkspace.tsx`, `frontend/src/lib/useTimedFeedback.ts`), while keeping `frontend/src/app/page.tsx` and `frontend/src/app/layout.tsx` as Server Components.

## Import Organization

**Python Order (observed in `backend/app/main.py`, `backend/app/services/analyzer.py`, `backend/tests/test_analyze_api.py`):**
1. Module docstring (`"""..."""`)
2. Standard library imports (`from collections.abc import ...`, `import logging`, `import time`)
3. Third-party imports (`from fastapi import ...`, `from pydantic import ...`, `import pytest`)
4. Local application imports using absolute `app.*` paths (`from app.core.config import ...`, `from app.schemas.brief import ...`, `from app.services.gemini_client import ...`)

**TypeScript Order (observed in `frontend/src/lib/api.ts`, `frontend/src/components/BriefReadyWorkspace.tsx`):**
1. `"use client";` directive (when applicable)
2. External/React imports (`import { useMemo, useRef, useState } from "react"`)
3. Internal components and utilities using `@/` alias (`import { Header } from "@/components/Header"`, `import { ApiClientError } from "@/lib/api"`)
4. Type-only imports using `import type` (`import type { AnalysisResponse, RequirementItem } from "@/types/brief"`)

**Path Aliases:**
- **Frontend:** `@/*` maps to `./src/*` in `frontend/tsconfig.json`. Always use `@/` imports across `src/app/`, `src/components/`, and `src/lib/` rather than deep relative paths (`../`). Use relative `./` only for sibling test imports (`import { ... } from "./export.ts"` in `frontend/src/lib/export.test.mjs`).
- **Backend:** `pythonpath = ["."]` in `backend/pyproject.toml` enables absolute imports from `app.*` across both `backend/app/` and `backend/tests/`.

## Error Handling

**Backend FastAPI Pattern (`backend/app/main.py`, `backend/app/services/analyzer.py`, `backend/app/services/gemini_client.py`):**
- Raise typed domain/integration exceptions in services (`RequestLimitValidationError`, `GeminiIntegrationError` with `error_code`, `status_code`, and sanitized `message`) instead of returning HTTP responses from business logic.
- Translate all exceptions centrally in `create_app()` (`backend/app/main.py`) into the uniform `ErrorResponse` schema (`error_code`, `message`, `details`) so stack traces, `SecretStr` API keys, raw provider payloads, and client request text are never exposed.
- Wrap untrusted AI extraction payloads in `ConfigDict(extra="ignore")` (`ExtractedAnalysisPayload` in `backend/app/schemas/brief.py`) and API/domain contracts in `ConfigDict(extra="forbid")` (`AnalysisRequest`, `AnalysisResponse`, `RequirementItem`, `ErrorResponse`).
- Enforce evidence invariants deterministically in both Python services (`backend/app/services/evidence_verifier.py`) and Pydantic `@model_validator` / `@field_validator` methods (`backend/app/schemas/brief.py`).

```python
# Pattern in backend/app/main.py
@app.exception_handler(GeminiIntegrationError)
async def handle_gemini_error(_: Request, exc: GeminiIntegrationError) -> JSONResponse:
    payload = ErrorResponse(
        error_code=exc.error_code,
        message=exc.message,
    )
    return JSONResponse(status_code=exc.status_code, content=payload.model_dump())
```

**Frontend Client & Helper Pattern (`frontend/src/lib/api.ts`, `frontend/src/lib/export.ts`):**
- Return discriminated result unions (`CopyResult`, `DownloadResult`: `{ ok: true } | { ok: false; error: string }`) from browser-side utility helpers (`copyTextToClipboard`, `downloadTextFile`) rather than throwing unhandled DOM/permission exceptions.
- Throw typed `ApiClientError` (`status`, `errorCode`, `details`) from `analyzeClientRequest()` after running client-side `validateClientRequest()` and runtime response shape guards (`isAnalysisResponse`, `isErrorResponse`).
- Manage `AbortController` timeouts (60,000 ms) and prevent concurrent duplicate submissions via `useRef<AbortController | null>` in `BriefReadyWorkspace.tsx`.

## Logging

**Framework:** Python standard library `logging` (`logger = logging.getLogger(__name__)` in `backend/app/main.py`, `backend/app/services/analyzer.py`, `backend/app/services/gemini_client.py`).

**Patterns:**
- Use structured `key=value` log messages with a `stage=` tag and short `request_id` (`uuid4().hex[:12]`):
  ```python
  logger.info(
      "stage=analysis_complete request_id=%s elapsed_ms=%d model=%s fallback_used=%s "
      "requirements=%d questions=%d deliverables=%d",
      request_id, elapsed_ms, selected_model, fallback_used,
      len(completeness.requirements), len(questions), len(brief.deliverables),
  )
  ```
- **Privacy & secret redaction (`AGENTS.md`, `backend/app/services/gemini_client.py`, `backend/tests/test_analyze_api.py`):** Never log raw `client_request` contents, raw provider error messages containing keys, or API secrets. Scrub provider text (`_sanitize_provider_text`) and verify non-leakage in tests using `caplog`.
- **Frontend:** Do not leave `console.log` debugging statements or expose backend secrets (`NEXT_PUBLIC_*` is restricted to `NEXT_PUBLIC_API_BASE_URL` in `frontend/src/lib/api.ts`).

## Comments & Docstrings

**When to Comment:**
- Use concise inline comments only for non-obvious invariants, security boundaries, or subtle test assertions (e.g., `# fabricated!`, `# Synthetic items must never enter confirmed_scope or deliverables` in `backend/tests/test_completeness.py`).
- Preserve existing comments and `AGENTS.md` generated markers (`frontend/AGENTS.md` Next.js notices).

**Docstrings (Python):**
- Include a one-line module docstring at the top of every backend Python module and test file (`"""Orchestration service for Round 2 client request analysis."""`).
- Include concise imperative one-line (or short multiline) docstrings on all public classes, functions, route handlers, fixtures, and test functions (`"""Extract, verify, and assemble a project brief from an informal client request."""`).
- Frontend TypeScript functions rely on explicit TypeScript types and descriptive names rather than verbose JSDoc blocks.

## Function Design

**Backend:**
- Keep route handlers thin (`backend/app/api/analyze.py` delegates immediately to `analyze_client_request` via FastAPI `Depends` injection); keep all business logic in `backend/app/services/`.
- Use keyword-only parameters (`*`) where clarity and call-site safety matter (e.g., `GeminiIntegrationError.__init__(self, *, error_code: str, status_code: int, message: str)`).
- Return typed Pydantic models (`AnalysisResponse`, `ProjectBrief`) or frozen/structured outcome objects (`QuoteVerificationResult`, `VerificationOutcome`, `CompletenessOutcome`) rather than untyped dicts.
- Note existing technical debt in `backend/app/services/completeness.py` (1,570 lines): `ROUND3_BASELINE.md` and `ANTIGRAVITY.md` specify modularizing new Round 3 services (`conflict_analyzer.py`, `prioritizer.py`, `clarification_reconciler.py`) instead of growing monolithic modules.

**Frontend:**
- Prefer small, focused components (`Header`, `ActionFeedbackBanner`, `RequirementCard`) with explicit prop interfaces and pure helper functions in `frontend/src/lib/` (`export.ts`, `api.ts`).
- Accept optional dependency overrides in browser utilities to enable Node unit testing without DOM/Clipboard globals (e.g., `clipboardOverride?: Pick<Clipboard, "writeText">` in `copyTextToClipboard` in `frontend/src/lib/export.ts`).

## Module Design

**Exports:**
- **Frontend:** Use **named exports** for all components, hooks, types, and library utilities (`export function RequirementCard`, `export function BriefReadyWorkspace`, `export async function analyzeClientRequest`). Reserve `export default` strictly for Next.js framework files (`frontend/src/app/page.tsx`, `frontend/src/app/layout.tsx`, `frontend/eslint.config.mjs`, `frontend/next.config.ts`).
- **Backend:** Export public service functions, classes, schemas, and routers explicitly.

**Barrel Files:**
- **Backend:** Use `__init__.py` with explicit `__all__` lists in `backend/app/api/__init__.py`, `backend/app/schemas/__init__.py`, and `backend/app/services/__init__.py` to expose clean package-level imports (`from app.schemas import RequirementItem`, `from app.services import verify_quote`).
- **Frontend:** Do not use `index.ts` barrel files in `frontend/src/components/` or `frontend/src/lib/`; import directly from the specific module path (`@/components/RequirementCard`, `@/lib/export`).

---

*Convention analysis: 2026-12-10*
