# Plan 01-04 (M1D) Summary — Multi-Passage Evidence Highlighting, ConflictsPanel & Verification

**Executed:** 2026-12-11
**Plan:** `.planning/phases/01-evidence-intelligence-reconciliation/01-04-PLAN.md` (Wave 4 / M1D only)
**Requirements Completed:** `R2-01`, `I1-01`, `I1-05` (completes Phase 1 / M1 alongside `01-01`, `01-02`, `01-03`)
**Commits/Pushes/Deploys:** None (per developer instruction)

---

## Implemented Behaviour

1. **Frontend M1 Types, Runtime Guards & Codepoint Highlight Slicer (`frontend/src/types/brief.ts`, `frontend/src/lib/api.ts`)**
   - Added `EvidenceSourceId`, `EvidenceItem`, `HighlightTarget`, `ConflictRelationship`, `ConflictResolutionStatus`, and `ConflictItem` in `brief.ts`.
   - Extended `RequirementItem` (`evidence_items?: EvidenceItem[]`), `ClarificationQuestion` (`linked_conflict_id?: string | null`), and `AnalysisResponse` (`conflicts?: ConflictItem[]`) optionally so Round 2 payloads and `export.test.mjs` remain 100% compatible.
   - Implemented `isEvidenceItem()`, `isConflictItem()`, updated `isRequirementItem()`, `isClarificationQuestion()`, and `isAnalysisResponse()` runtime validation in `api.ts` enforcing enum validity, offset invariants (`0 <= start_offset < end_offset` when `VERIFIED`; `null` offsets otherwise), and `>= 2` verified `evidence_items` per conflict.
   - Exported `formatEvidenceSourceLabel()` and `extractHighlightSegments()`, slicing via `Array.from(text)` when valid integer codepoint offsets match `target.quote` (preventing astral emoji UTF-16 drift and disambiguating repeated identical phrases) and falling back cleanly to `indexOf` only when offsets are null or mismatched.

2. **Multi-Passage Evidence UI & Highlight Wiring (`OriginalRequestPanel.tsx`, `RequirementCard.tsx`, `RequirementsBoard.tsx`, `ClarificationQuestionsPanel.tsx`)**
   - Updated `OriginalRequestPanel.tsx` to accept `highlightedEvidence: HighlightTarget | null`, highlight via `extractHighlightSegments()` when `source_id === "original_request"`, display a source badge beside `"Clear highlight"`, and show a calm inline notice if a non-`original_request` source passage is selected.
   - Updated `RequirementCard.tsx` and `RequirementsBoard.tsx` from `onHighlightQuote` to `onHighlightEvidence: (target: HighlightTarget) => void`, rendering all `evidence_items` with source badges and passage labels (or single-passage fallback from `evidence_quote` for Round 2 payloads).
   - Updated `ClarificationQuestionsPanel.tsx` with `#question-${question.id}` scroll/focus targets (`tabIndex={-1}`, `scroll-mt-6`), `"Conflict review"` badges when `question.linked_conflict_id` is set, and `highlightedQuestionId` highlight parity.

3. **`ConflictsPanel` & Workspace Navigation (`ConflictsPanel.tsx`, `BriefReadyWorkspace.tsx`)**
   - Created `frontend/src/components/ConflictsPanel.tsx` rendering an empty-state message when `conflicts.length === 0`, and conflict cards showing distinct relationship badges (`Contradiction`, `Conditional overlap`, `Possible conflict`), resolution badges (`Unresolved`, `Needs review`, `Resolved`), plain-prose explanations, verified evidence blockquotes with source provenance and `"Highlight in source"` buttons, jump links for `involved_requirement_ids`, and `"View clarification question"` links for `linked_question_id`.
   - Wired `ConflictsPanel`, `highlightedEvidence`, `highlightedQuestionId`, and the `"Conflicts ({conflicts.length})"` jump link cleanly in `BriefReadyWorkspace.tsx`.

4. **Frontend Tests Added (`frontend/src/lib/api.test.mjs`)**
   - Added 4 Node built-in test suites verifying M1 `isAnalysisResponse()` acceptance, Round 2 compatibility without optional fields, rejection of malformed `evidence_items`/`conflicts`, and `extractHighlightSegments()` accuracy across astral emojis (`🚀🔥`), repeated phrases, and fallback paths.

---

## Verification Results

- `cd frontend; npm run lint` (Standard Sandbox): exited `0` (0 ESLint warnings/errors).
- `cd frontend; npx tsc --noEmit` (Standard Sandbox): exited `0`.
- `cd frontend; node --experimental-strip-types --test src/lib/*.test.mjs` (Standard Sandbox): **9 passed** (`4` in `api.test.mjs` + `5` in `export.test.mjs`, `0` failed, `0` skipped).
- `cd frontend; npm run build` (Standard Sandbox): exited `0` (`Next.js 16.5.0` Turbopack compiled in `1363ms`, TypeScript finished in `1850ms`, `4/4` static pages generated).
- `cd backend; .\.venv\Scripts\python.exe -m pytest -v` (`BypassSandbox: true`, after Standard Sandbox blocked on Windows `socketpair()` in `test_analyze_api.py`): **184 passed in 2.53s** across all 9 backend test suites (`0` failures, `0` skipped).
- `git status -s` & `git diff --stat`: only the 9 files planned in `01-04-PLAN.md` plus `.planning/` tracking updates are modified/untracked.

---

## Next Step
Phase 1 (`M1A`–`M1D`) is complete and verified. Awaiting developer review before any commit or starting **Phase 2 (`M2`)**.
