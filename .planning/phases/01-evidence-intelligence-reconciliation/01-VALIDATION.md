---
phase: 01-evidence-intelligence-reconciliation
slug: evidence-intelligence-reconciliation
status: ready
nyquist_compliant: true
wave_0_complete: false
created: 2026-12-10
---

# Phase 1 — Validation Strategy

Per-phase validation contract derived from `01-RESEARCH.md` (`## Validation Architecture`) and `ROUND3_BASELINE.md`.

---

## Test Infrastructure

| Property | Value |
| :--- | :--- |
| **Backend Framework** | `pytest` (`>=8.3.0,<9.0.0`, `backend/pyproject.toml`) |
| **Frontend Framework** | `node --experimental-strip-types --test` (`node:test`, `node:assert/strict`) + ESLint + `tsc --noEmit` |
| **Quick Backend Unit Command** | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_evidence_verifier.py tests/test_conflict_analyzer.py tests/test_brief_builder.py tests/test_completeness.py -v` |
| **Full Backend Gate (`BypassSandbox: true`)** | `cd backend; .\.venv\Scripts\python.exe -m pytest -v` |
| **Quick Frontend Command** | `cd frontend; npm run lint; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; npx tsc --noEmit; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; node --experimental-strip-types --test src/lib/api.test.mjs src/lib/export.test.mjs` |
| **Full Frontend Build (`BypassSandbox: true`)** | `cd frontend; npm run build` |

> **Windows Sandbox Note:** Pure synchronous Python unit tests (`test_schemas.py`, `test_evidence_verifier.py`, `test_brief_builder.py`, `test_conflict_analyzer.py`) run inside the standard sandbox, whereas suites using Starlette `TestClient` or `asyncio.run()` (`test_analyze_api.py`, `test_health.py`, `test_gemini_client.py`, `test_completeness.py`) and Next.js `next/font/google` (`npm run build`) require `BypassSandbox: true`.

---

## Wave-by-Wave Verification Map

| Wave / Plan | Requirements | Automated Command | Target Files Covered |
| :--- | :--- | :--- | :--- |
| **Wave 1 (`01-01` / M1A)** | `R2-01`, `R2-02`, `I1-01`, `I1-02` | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_evidence_verifier.py -v` | `brief.py`, `evidence_verifier.py` |
| **Wave 2 (`01-02` / M1B)** | `R2-01`, `R2-02`, `L1` | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_completeness.py tests/test_brief_builder.py -v` (`BypassSandbox: true` for `test_completeness.py`) | `completeness.py`, `brief_builder.py`, L1 tests |
| **Wave 3 (`01-03` / M1C)** | `R2-01`, `R2-02`, `R2-03`, `L1`, `L3`, `I1-03`, `I1-04`, `I1-05` | `cd backend; .\.venv\Scripts\python.exe -m pytest -v` (`BypassSandbox: true`) | `brief.py`, `conflict_analyzer.py`, `gemini_client.py`, `brief_builder.py`, `analyzer.py`, all 9 backend test files |
| **Wave 4 (`01-04` / M1D)** | `R2-01`, `I1-01`, `I1-05` | Quick Frontend Command + `npm run build` (`BypassSandbox: true`) + Full Backend Gate (`BypassSandbox: true`) | `brief.ts`, `api.ts`, `api.test.mjs`, `ConflictsPanel.tsx`, workspace components |

---

## Wave 0 Gaps (Created During Execution)
- `backend/tests/test_conflict_analyzer.py` (created in `01-03` Task 1)
- `frontend/src/lib/api.test.mjs` (created in `01-04` Task 1)
