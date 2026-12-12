# Testing Patterns

**Analysis Date:** 2026-12-10

## Test Framework

**Backend Runner:**
- `pytest` (`>=8.3.0,<9.0.0` in `backend/requirements.txt`)
- Config: `backend/pyproject.toml`
  ```toml
  [tool.pytest.ini_options]
  testpaths = ["tests"]
  pythonpath = ["."]
  addopts = "-v"
  ```
- HTTP client dependency: `httpx>=0.27.0,<1.0.0` (used by FastAPI/Starlette `TestClient`)
- Note: `pytest-asyncio` is **not** installed; async service methods are tested synchronously via `asyncio.run(...)`.

**Frontend Runner:**
- Node.js built-in test runner (`node:test`) with `--experimental-strip-types` (no Jest or Vitest installed in `frontend/package.json`)
- Assertion library: `node:assert/strict`
- Linter & Typechecker: ESLint (`npm run lint` via `frontend/eslint.config.mjs`) and TypeScript (`npx tsc --noEmit` via `frontend/tsconfig.json`)

**Run Commands:**
```powershell
# Backend full suite (from backend/; note: requires BypassSandbox on Windows for TestClient/anyio socketpair)
.\.venv\Scripts\python.exe -m pytest -v

# Backend schema unit tests only (no TestClient/socketpair)
.\.venv\Scripts\python.exe -m pytest tests/test_schemas.py -v

# Frontend unit tests (from frontend/)
node --experimental-strip-types --test src/lib/export.test.mjs

# Frontend lint, typecheck, and build (from frontend/)
npm run lint
npx tsc --noEmit
npm run build
```

## Verified Baseline Test Results

All baseline results below are recorded verbatim from `ROUND3_BASELINE.md` (audited 2026-12-10 on branch `round3-development`, commit `f305ec5`):

| Check | Exact Command | Environment | Exact Result |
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

## Test File Organization

**Location:**
- **Backend:** Separate `backend/tests/` directory mirroring `backend/app/` modules.
- **Frontend:** Co-located in `frontend/src/lib/` alongside the module under test (`frontend/src/lib/export.test.mjs` testing `frontend/src/lib/export.ts`).

**Naming:**
- **Backend:** `test_<module_or_feature>.py` with `test_<behavior>()` functions.
- **Frontend:** `<module>.test.mjs` with descriptive `test("...", ...)` blocks.

**Structure:**
```text
backend/tests/
├── __init__.py
├── conftest.py                  # Shared fixtures: test_settings, app, client, autouse cooldown reset
├── test_analyze_api.py          # 8 test functions: POST /api/analyze integration & error mapping
├── test_brief_builder.py        # 15 test functions: confirmed-only brief, deliverables, question links
├── test_completeness.py         # 48 test functions: 12-dimension cross-domain rules & exclusions (~94.5 KB)
├── test_config.py               # 5 test functions: .env resolution, env precedence, GEMINI_MODELS
├── test_evidence_verifier.py    # 13 test functions: quote normalization, splitting, reclassification
├── test_gemini_client.py        # 24 test functions: retries, fallback, 429 cooldowns, secret redaction
├── test_health.py               # 6 test functions: /health, CORS, 413 body limit, SecretStr masking, 500
└── test_schemas.py              # 9 test functions: Pydantic bounds & evidence invariants (14 parametrized items)

frontend/src/lib/
└── export.test.mjs              # 5 unit tests for brief draft validation, clipboard, checklist, and export helpers
```
*(Total across all 8 backend files: 128 test functions expanding via `@pytest.mark.parametrize` to 158 executed tests.)*

## Test Structure

**Backend Suite Organization (`backend/tests/conftest.py`, `backend/tests/test_schemas.py`):**
- Always isolate `Settings` in tests with `_env_file=None` and dummy credentials (`gemini_api_key="dummy-test-key"`) so tests never depend on or leak local `backend/.env` secrets.
- `backend/tests/conftest.py` defines an `autouse=True` fixture `_reset_gemini_model_cooldowns()` that calls `reset_default_model_cooldowns()` before and after every test to prevent cross-test state pollution.
- Use `@pytest.mark.parametrize` for boundary inputs, invalid payloads, and error code mappings (`test_schemas.py`, `test_evidence_verifier.py`, `test_gemini_client.py`, `test_analyze_api.py`).

```python
# Pattern from backend/tests/conftest.py
@pytest.fixture
def test_settings() -> Settings:
    """Provide isolated test settings without reading local secret files."""
    return Settings(
        _env_file=None,
        app_name="BriefReady Test API",
        app_env="test",
        debug=False,
        cors_origins=["http://localhost:3000"],
        allowed_hosts=["testserver", "localhost"],
        max_body_bytes=2048,
        gemini_api_key="dummy-test-key",
        gemini_model="configured-test-model",
    )
```

**Frontend Suite Organization (`frontend/src/lib/export.test.mjs`):**
- Import directly from `./export.ts` (stripped at runtime via `node --experimental-strip-types`).
- Group related assertions per workflow step inside `test("...", ...)` blocks using `assert.equal`, `assert.deepEqual`, `assert.match`, and `assert.throws`.

## Mocking

**Backend Mocking Pattern (`backend/tests/test_analyze_api.py`, `backend/tests/test_gemini_client.py`):**
- Never hit the live Gemini API in unit or integration tests.
- Inject fake GenAI clients via `GeminiRequirementExtractor(settings, client_factory=...)` using `types.SimpleNamespace` mimicking `client.aio.models.generate_content`, and override FastAPI dependencies via `app.dependency_overrides[get_gemini_extractor]` and `app.dependency_overrides[get_settings]` (always calling `app.dependency_overrides.clear()` on teardown).
- Use `pytest.MonkeyPatch` (`monkeypatch.setenv`, `monkeypatch.delenv`, `monkeypatch.chdir`) and `tmp_path` in `backend/tests/test_config.py` for environment variable and `.env` precedence tests.

```python
# Pattern from backend/tests/test_analyze_api.py
def _make_mock_client(handler):
    class _AsyncModels:
        def __init__(self) -> None:
            self.call_count = 0

        async def generate_content(self, *, model: str, contents: str, config) -> object:
            self.call_count += 1
            return await handler(model=model, contents=contents, config=config)

    async_models = _AsyncModels()
    return SimpleNamespace(aio=SimpleNamespace(models=async_models), models_mock=async_models)
```

**Frontend Mocking Pattern (`frontend/src/lib/export.test.mjs`):**
- Pass lightweight dependency overrides (`copyTextToClipboard("# Brief", { async writeText(value) { ... } })`) and test non-browser fallback behavior (`downloadTextFile(...)` when `document`/`Blob`/`URL` are undefined) without needing `jsdom` or a browser runner.

**What to Mock:**
- External Google Gemini SDK network calls (`genai.Client` via `client_factory`)
- Browser `navigator.clipboard` in Node unit tests

**What NOT to Mock:**
- Pydantic schema validators (`AnalysisRequest`, `RequirementItem`, `AnalysisResponse`)
- Deterministic Python verification, completeness, and brief-building pipelines (`verify_requirements`, `evaluate_completeness`, `build_clarification_questions`, `build_project_brief`)
- FastAPI middleware (`TrustedHostMiddleware`, `CORSMiddleware`, `enforce_max_body_size`) and centralized exception handlers in API integration tests

## Fixtures and Factories

**Backend:**
- Shared fixtures live in `backend/tests/conftest.py`: `test_settings`, `app`, `client`, and autouse `_reset_gemini_model_cooldowns`.
- Local factory helpers live in the test file that uses them (`_build_test_client` and `_make_mock_client` in `test_analyze_api.py`; `_settings` and `_make_fake_client` in `test_gemini_client.py`; `_make_extractor` in `test_completeness.py`).

**Frontend:**
- Inline constant test fixtures (`SAMPLE_REQUIREMENTS` `Map` in `frontend/src/lib/export.test.mjs`).

## Coverage

**Requirements:** No percentage threshold or `pytest-cov` / `c8` config is enforced in `backend/pyproject.toml` or `frontend/package.json`. Behavioral coverage requirements are defined in `AGENTS.md` (Section 9) and `ANTIGRAVITY.md` (Section 8 Mandatory Test Matrix).

**Current Coverage Gaps (from `ROUND3_BASELINE.md`):**
- Frontend UI components (`BriefReadyWorkspace.tsx`, `RequestInputForm.tsx`, `OriginalRequestPanel.tsx`, `RequirementCard.tsx`, `EditableBriefPanel.tsx`, `DeliverablesChecklistPanel.tsx`) and `frontend/src/lib/api.ts` have zero automated component or integration tests.
- Round 3 planned domains (`conflict_analyzer.py`, `prioritizer.py`, `clarification_reconciler.py`, `POST /api/clarify`, IndexedDB persistence, JSON import/export) have no implementation or tests yet.

## Test Types

**Unit Tests:**
- Backend schemas & invariants (`test_schemas.py`, `test_config.py`)
- Deterministic verification & splitting (`test_evidence_verifier.py`)
- Completeness dimensions & domain exclusions (`test_completeness.py`)
- Brief, deliverable eligibility, and question deduplication (`test_brief_builder.py`)
- Gemini retry, fallback, cooldown, timeout, and secret-redaction logic (`test_gemini_client.py`)
- Frontend pure export/checklist helpers (`frontend/src/lib/export.test.mjs`)

**Integration Tests:**
- FastAPI `TestClient` tests covering `GET /health`, CORS, `413` body limits, sanitized `500` responses (`test_health.py`), and end-to-end `POST /api/analyze` pipeline with mocked Gemini responses (`test_analyze_api.py`).

**E2E Tests:**
- Not used (no Playwright or Cypress setup in the repository; live verification uses manual/smoke checks against `GET /health`, `GET /docs`, and the UI workflow).

## Common Patterns

**Async Testing (Backend):**
- Wrap `async def` service calls with `asyncio.run(...)` inside standard synchronous `def test_*` functions (observed in `backend/tests/test_gemini_client.py` and `backend/tests/test_completeness.py`):
  ```python
  result = asyncio.run(extractor.extract("Need an online booking form for our clinic."))
  ```

**Error, Security & Log Leak Testing (Backend):**
- Assert both HTTP status codes and exact `error_code` values (`ai_response_invalid`, `ai_not_configured`, `ai_timeout`, `rate_limited`, `ai_service_unavailable`, `validation_error`, `payload_too_large`).
- Use `caplog: pytest.LogCaptureFixture` at `logging.DEBUG` / `logging.INFO` to assert that neither API keys nor sensitive client request strings appear in `resp.text` or `caplog.text` (`backend/tests/test_analyze_api.py`, `backend/tests/test_gemini_client.py`).

**Error Testing (Frontend):**
- Verify failure paths return `{ ok: false, error: ... }` or throw expected validation errors (`assert.throws(() => formatBriefMarkdownForExport("   "), /cannot be empty/)` in `frontend/src/lib/export.test.mjs`).

---

*Testing analysis: 2026-12-10*
