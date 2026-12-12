---
phase: 02-impact-prioritisation-completeness-accuracy
slug: impact-prioritisation-completeness-accuracy
status: ready
nyquist_compliant: true
wave_0_complete: false
created: 2026-12-12
---

# Phase 2 — Validation Strategy

Per-phase validation contract derived from `02-RESEARCH.md`, `ANTIGRAVITY.md` Section 8, and verified Windows execution requirements.

---

## Test Infrastructure

| Property | Value |
| :--- | :--- |
| **Backend Framework** | `pytest` (`>=8.3.0,<9.0.0`, `backend/pyproject.toml`) |
| **Frontend Framework** | `node --experimental-strip-types --test` (`node:test`, `node:assert/strict`) + ESLint + `tsc --noEmit` |
| **Quick Backend Unit Command** | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_prioritizer.py tests/test_brief_builder.py -v --tb=short -ra` |
| **Full Backend Gate (`BypassSandbox: true`)** | `cd backend; .\.venv\Scripts\python.exe -m pytest -v --tb=short -ra` |
| **Python Bytecode Check** | `cd backend; .\.venv\Scripts\python.exe -m compileall -q app tests` |
| **Quick Frontend Command** | `cd frontend; npm run lint; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; npx tsc --noEmit; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; node --test src/lib/api.test.mjs src/lib/export.test.mjs` |
| **Full Frontend Build (`BypassSandbox: true` if online fonts needed)** | `cd frontend; npm run build` |

> **Windows Sandbox Note:** Pure synchronous backend unit tests (`test_schemas.py`, `test_evidence_verifier.py`, `test_brief_builder.py`, `test_conflict_analyzer.py`, and new `test_prioritizer.py`) run cleanly inside the standard sandbox, whereas suites using `asyncio.run()` or `TestClient` (`test_completeness.py`, `test_analyze_api.py`, `test_health.py`, `test_gemini_client.py`) require `BypassSandbox: true` on Windows due to sandbox `socketpair()` restrictions.

---

## Wave-by-Wave Verification Map

| Wave / Plan | Requirements | Automated Command | Target Files Covered |
| :--- | :--- | :--- | :--- |
| **Wave 1 (`02-01`)** | `R2-01`, `R2-02`, `L2`, `I2-01`, `I2-02`, `I2-03` | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_completeness.py -v --tb=short -ra` (`BypassSandbox: true` for `test_completeness.py`; note `test_brief_builder.py:223` pre-M2 deferral assertion transitions in Wave 2) | `schemas/brief.py`, `schemas/__init__.py`, `services/completeness.py`, `tests/test_schemas.py`, `tests/test_completeness.py` |
| **Wave 2 (`02-02`)** | `R2-01`, `R2-02`, `R2-03`, `L2`, `I2-01`, `I2-02`, `I2-03` | `cd backend; .\.venv\Scripts\python.exe -m pytest -v --tb=short -ra` (`BypassSandbox: true`) | `services/prioritizer.py`, `services/brief_builder.py`, `services/analyzer.py`, `services/__init__.py`, `tests/test_prioritizer.py`, `tests/test_brief_builder.py`, `tests/test_analyze_api.py` |
| **Wave 3 (`02-03`)** | `R2-01`, `I2-02`, `I2-03` | Quick Frontend Command + `cd frontend; npm run build` | `types/brief.ts`, `lib/api.ts`, `lib/api.test.mjs`, `lib/export.ts`, `lib/export.test.mjs`, `DecisionPrioritiesPanel.tsx`, workspace panels |
| **Wave 4 (`02-04`)** | All M2 (`L2`, `I2-01..I2-03`, `R2-01..R2-03`) | `compileall` + Full Backend Gate (`BypassSandbox: true`) + Quick Frontend Command + `npm run build` + `git diff --check` | Full cross-domain backend + frontend integrated M2 exit gate |

---

## Wave 0 Gaps (To Be Created During Wave 2)
- `backend/tests/test_prioritizer.py` (created in `02-02` Task 1)
