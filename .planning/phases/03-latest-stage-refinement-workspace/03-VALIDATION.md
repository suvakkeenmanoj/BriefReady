---
phase: 03-latest-stage-refinement-workspace
slug: latest-stage-refinement-workspace
status: ready
nyquist_compliant: true
wave_0_complete: false
created: 2026-12-12
---

# Phase 3 — Validation Strategy

Per-phase validation contract derived from `03-RESEARCH.md`, `ANTIGRAVITY.md` Section 8 (`M3 workspace` & `Evidence/reconciliation/conflict` cross-stage), and verified Windows execution requirements.

---

## Test Infrastructure

| Property | Value |
| :--- | :--- |
| **Backend Framework** | `pytest` (`>=8.3.0,<9.0.0`, `backend/pyproject.toml`) |
| **Frontend Framework** | `node --experimental-strip-types --test` (`node:test`, `node:assert/strict`) + ESLint + `tsc --noEmit` |
| **Quick Backend Unit Command** | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_evidence_verifier.py tests/test_clarification_reconciler.py -v --tb=short -ra` |
| **Full Backend Gate (`BypassSandbox: true`)** | `cd backend; .\.venv\Scripts\python.exe -m pytest -v --tb=short -ra` |
| **Python Bytecode Check** | `cd backend; .\.venv\Scripts\python.exe -m compileall -q app tests` |
| **Quick Frontend Command** | `cd frontend; npm run lint; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; npx tsc --noEmit; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; node --test src/lib/api.test.mjs src/lib/export.test.mjs src/lib/storage.test.mjs src/lib/project_io.test.mjs` |
| **Full Frontend Build** | `cd frontend; npm run build` |

> **Windows Sandbox Note:** Pure synchronous backend suites (`test_schemas.py`, `test_evidence_verifier.py`, `test_brief_builder.py`, `test_conflict_analyzer.py`, `test_prioritizer.py`, and synchronous parts of `test_clarification_reconciler.py`) run cleanly in the standard sandbox, whereas `TestClient` / `asyncio.run()` suites (`test_analyze_api.py`, `test_clarify_api.py`, `test_health.py`, `test_gemini_client.py`, `test_completeness.py`) require `BypassSandbox: true` on Windows due to `socketpair()` sandbox restrictions.

---

## Wave-by-Wave Verification Map

| Wave / Plan | Requirements | Automated Command | Target Files Covered |
| :--- | :--- | :--- | :--- |
| **Wave 1 (`03-01`)** | `R2-01..03`, `L4`, `I3-02`, `I3-03` | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_evidence_verifier.py tests/test_gemini_client.py tests/test_health.py tests/test_config.py tests/test_analyze_api.py tests/test_brief_builder.py -v --tb=short -ra` (`BypassSandbox: true` for async/`TestClient` suites) | `config.py`, `main.py`, `brief.py`, `evidence_verifier.py`, `conflict_analyzer.py`, `gemini_client.py` |
| **Wave 2 (`03-02`)** | `R2-01..03`, `L4`, `I3-03`, `I3-04`, `I3-06` | `cd backend; .\.venv\Scripts\python.exe -m pytest -v --tb=short -ra` (`BypassSandbox: true`) | `clarification_reconciler.py`, `api/clarify.py`, `api/__init__.py`, `completeness.py`, `brief_builder.py`, `conflict_analyzer.py`, `test_clarification_reconciler.py`, `test_clarify_api.py` |
| **Wave 3 (`03-03`)** | `R2-01`, `L4`, `I3-01`, `I3-02`, `I3-05`, `I3-06` | Quick Frontend Command (`api`, `export`, `storage`, `project_io` + `lint` + `tsc --noEmit`) | `tsconfig.json`, `types/brief.ts`, `lib/api.ts`, `lib/storage.ts`, `lib/project_io.ts`, `lib/export.ts`, and `.test.mjs` suites |
| **Wave 4 (`03-04`)** | All M3 (`I3-01..I3-06`, `L4`, `R2-01..03`) | `compileall` + Full Backend Gate (`BypassSandbox: true`) + Quick Frontend Command + `npm run build` + `git diff --check` | `ProjectSwitcherBar.tsx`, `ClarificationResponsePanel.tsx`, `RequirementCard.tsx`, `OriginalRequestPanel.tsx`, `DeliverablesChecklistPanel.tsx`, `Header.tsx`, `BriefReadyWorkspace.tsx`, M3 exit gate |

---

## Wave 0 Gaps (To Be Created During Waves 2 & 3)
- `backend/tests/test_clarification_reconciler.py` (`03-02`)
- `backend/tests/test_clarify_api.py` (`03-02`)
- `frontend/src/lib/storage.test.mjs` (`03-03`)
- `frontend/src/lib/project_io.test.mjs` (`03-03`)
