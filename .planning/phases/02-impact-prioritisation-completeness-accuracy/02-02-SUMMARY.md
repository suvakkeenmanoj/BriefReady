# Plan 02-02 Summary — Deterministic Impact-Based Decision Prioritisation & Pipeline Wiring

**Executed:** 2026-12-12
**Plan:** `.planning/phases/02-impact-prioritisation-completeness-accuracy/02-02-PLAN.md` (Wave 2 only)
**Requirements Covered:** `R2-01`, `R2-02`, `R2-03`, `L2`, `I2-01`, `I2-02`, `I2-03`
**Commits/Pushes/Deploys:** None (per developer instructions)

---

## Implemented Behaviour

1. **Deterministic 5-Factor Impact Prioritisation Engine (`backend/app/services/prioritizer.py`, `backend/app/services/__init__.py`)**
   - Implemented `prioritize_decisions()` and `PrioritizationOutcome` using documented `0..3` integer factor weights across `scope`, `budget_cost`, `timeline`, `architecture`, and `operational_risk` (`ImpactFactorScores.total_score` `0..15`), plus capped conflict/dependency adjustments and transparent thresholds (`HIGH >= 9`, `MEDIUM >= 5`, `LOW < 5`).
   - Enforced strict `CONFIRMED` requirement and `RESOLVED` conflict exclusion: `CONFIRMED` items keep `impact_level=None`, `impact_reason=None`, and `risk_if_unresolved=None` and never appear in `prioritized_decisions`.
   - Implemented contextual overrides (e.g., WCAG/screen-reader accessibility UI gaps and HIPAA/GDPR/PCI healthcare/regulated compliance findings escalate to `HIGH`; visual/colour preferences default cleanly to `LOW`; general admin permissions default to `MEDIUM`), out-of-current-scope deferral capping (`LOW`), bounded cross-decision dependency propagation (`MAX_DEPENDENCY_BONUS = 2` without inflating cosmetic preferences), `CONDITIONAL_OVERLAP` / synthesized `req-conflict-*` sibling deduplication, and deterministic 5-key total tie-breaking & clarification question ordering.

2. **Backend Pipeline Integration (`backend/app/services/analyzer.py`, `backend/app/services/brief_builder.py`)**
   - Wired `prioritize_decisions()` into both `analyze_client_request()` (passing `completeness.context_profile` and `completeness.dimension_reasons`) and `build_analysis_response()` while keeping single-call Gemini extraction (`call_count == 1`), confirmed-only `ProjectBrief` / `DeliverableItem` construction, and `build_clarification_questions()` public signatures intact.

3. **Prioritizer & Integration Tests (`backend/tests/test_prioritizer.py`, `backend/tests/test_brief_builder.py`, `backend/tests/test_analyze_api.py`)**
   - Created `test_prioritizer.py` (4 focused test suites covering `HIGH`/`MEDIUM`/`LOW` separation, `CONFIRMED` exclusion, contextual WCAG/HIPAA escalation, dependency coupling + permutation-invariant tie-breaking, missing `category_by_id` fallback, `CONDITIONAL_OVERLAP` sibling deduplication, and out-of-scope capping).
   - Transitioned the two pre-M2 deferral assertions in `test_brief_builder.py` (`test_round3_features_respect_milestone_boundaries_and_m2_priority_contract`, keeping `change_history` absent for M3) and `test_analyze_api.py`, and added full pipeline integration tests in both files.

---

## Verification Results

- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_prioritizer.py -v --tb=short -ra` (Standard Sandbox): **4 passed in 0.08s**.
- `cd backend; .\.venv\Scripts\python.exe -m compileall -q app tests` (Standard Sandbox): exited `0`.
- `cd backend; .\.venv\Scripts\python.exe -m pytest -v --tb=short -ra` (`BypassSandbox: true`, all 10 backend test modules): **255 passed in 5.65s** (`0` failed, `0` skipped).
- `git diff --check`: exited `0`.

---

## Known Limitations

- Waves 3 and 4 (`02-03-PLAN.md` frontend priority types, guards, `DecisionPrioritiesPanel.tsx`, and exports; `02-04-PLAN.md` cross-domain M2 exit-gate verification) have not been executed yet; frontend components do not yet display `prioritized_decisions` or `impact_level`.
- Observation noted during testing: in `completeness.py`, a non-security item whose title contains `"Compliance"` (such as `"WCAG Accessibility Compliance"` categorized under `design_ux`) can currently match `_SECURITY_REQ_RE` (`\bcompliance\b`) inside `_security_covered()`. Can be hardened in Wave 4 if desired without changing M1 semantics.
