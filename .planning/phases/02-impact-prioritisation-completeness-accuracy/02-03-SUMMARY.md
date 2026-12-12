# Plan 02-03 Summary — Frontend Impact Priority Types, Guards, Exports & UI Integration

**Executed:** 2026-12-12
**Plan:** `.planning/phases/02-impact-prioritisation-completeness-accuracy/02-03-PLAN.md` (Wave 3 only)
**Requirements Covered:** `R2-01`, `I2-02`, `I2-03`
**Commits/Pushes/Deploys:** None (per developer instructions)

---

## Implemented Behaviour

1. **Frontend M2 Types, Runtime Validation Guards & Exports (`frontend/src/types/brief.ts`, `frontend/src/lib/api.ts`, `frontend/src/lib/export.ts`)**
   - Added `ImpactLevel`, `ImpactFactorScores`, and `PrioritizedDecision` TypeScript types, plus optional defaulted M2 priority properties on `RequirementItem`, `ClarificationQuestion`, `ConflictItem`, and `AnalysisResponse` preserving Round 2 and M1 compatibility.
   - Implemented `isImpactLevel()`, `isImpactFactorScores()` (validating `0..3` integer bounds and `total_score` equality), and `isPrioritizedDecision()`, and updated `isRequirementItem()`, `isClarificationQuestion()`, `isConflictItem()`, and `isAnalysisResponse()` to reject `CONFIRMED` requirements carrying unresolved priority metadata or referenced in `prioritized_decisions`, and reject `RESOLVED` conflicts inside `prioritized_decisions`.
   - Updated `formatClarificationQuestionsText()` to include `[HIGH|MEDIUM|LOW]` tags and `Risk if unresolved:` lines when M2 fields are present while preserving identical output when M2 fields are absent.

2. **`DecisionPrioritiesPanel` & Workspace Integration (`DecisionPrioritiesPanel.tsx`, `ClarificationQuestionsPanel.tsx`, `RequirementCard.tsx`, `ConflictsPanel.tsx`, `BriefReadyWorkspace.tsx`)**
   - Created `frontend/src/components/DecisionPrioritiesPanel.tsx` rendering filterable (`All`/`High`/`Medium`/`Low` with `aria-pressed` and `tabular-nums` counts), ranked `#rank` decision cards with priority badges, `Score {score}` pill, 5-factor breakdown tags (`Scope`, `Budget`, `Timeline`, `Architecture`, `Delivery risk`), context-grounded `reason`, `Risk if unresolved`, `dependency_notes`, empty states, and jump buttons to conflicts, requirements, and clarification questions.
   - Updated `ClarificationQuestionsPanel.tsx` with priority pills (`High impact` / `Medium impact` / `Low impact`) and `Risk if unresolved` callout beneath rationale.
   - Updated `RequirementCard.tsx` to display unresolved priority badge and `Risk if unresolved` only when `item.status !== "CONFIRMED"` (never on `CONFIRMED` cards).
   - Updated `ConflictsPanel.tsx` and `BriefReadyWorkspace.tsx` to display conflict impact badges, wire `highlightedConflictId` focus navigation (`#conflict-{id}`) and `#decision-priorities` jump navigation, reset conflict highlights on analyze/reset, and keep reduced-motion and M1 evidence highlighting intact.

3. **Frontend Library Tests (`frontend/src/lib/api.test.mjs`, `frontend/src/lib/export.test.mjs`)**
   - Added runtime guard test validating `ImpactLevel`, `ImpactFactorScores`, `PrioritizedDecision`, and rejection of `CONFIRMED` leakage in `api.test.mjs`.
   - Added priority-aware question text formatting test in `export.test.mjs` while keeping all existing Round 2 & M1 tests green.

---

## Verification Results

- `cd frontend; npm run lint` (Standard Sandbox): exited `0` (0 warnings/errors).
- `cd frontend; npx tsc --noEmit` (Standard Sandbox): exited `0` (0 TypeScript errors).
- `cd frontend; node --test src/lib/api.test.mjs src/lib/export.test.mjs` (Standard Sandbox): **11 passed, 0 failed, 0 skipped** (`5` in `api.test.mjs` + `6` in `export.test.mjs`).
- `cd frontend; npm run build` (Standard Sandbox): exited `0` (`Compiled successfully in 1442ms`, `Finished TypeScript in 3.7s`, `4/4` static pages generated).

---

## Known Limitations

- Wave 4 (`02-04-PLAN.md` cross-domain exit-gate integration tests in `backend/tests/test_analyze_api.py` and final combined backend + frontend gate) has not been executed yet.
- Frontend tests cover utility/validation/export logic (`src/lib/*.test.mjs`) plus ESLint, strict `tsc`, and `next build`; interactive React component rendering checks (DOM/browser E2E) are not separately automated in Jest/Playwright in this repository.
