# Plan 03-03 Summary — M3 Frontend Contracts, Atomic IndexedDB Storage, JSON I/O & Workspace Exporters

**Executed:** 2026-12-12
**Plan:** `.planning/phases/03-latest-stage-refinement-workspace/03-03-PLAN.md` (Wave 3 only)
**Requirements Covered:** `R2-01`, `L4`, `I3-01`, `I3-02`, `I3-05`, `I3-06`
**Commits/Pushes/Deploys:** None (per developer instructions)

---

## Implemented Behaviour

1. **TypeScript Strip-Types Compatibility & M3 Contracts ([tsconfig.json](file:///c:/BriefReady/frontend/tsconfig.json), [brief.ts](file:///c:/BriefReady/frontend/src/types/brief.ts))**
   - Enabled `"allowImportingTsExtensions": true` in `tsconfig.json` alongside `"noEmit": true` and `"moduleResolution": "bundler"`, keeping explicit `.ts` runtime imports compatible across Node `node:test`, `npx tsc --noEmit`, and Next.js.
   - Extended `EvidenceSourceId` with `"previous_accepted_stage"`, added `ClarificationResolutionStatus`, `RequirementChangeStatus`, `QuestionResolutionRecord`, `RequirementChangeRecord`, `ClarificationSummary`, `ClarifyRequest`, `ReclassifyApiRequest`, `CustomChecklistItem`, `ProjectSnapshotState`, `StoredProjectRecord` (minimal latest-stage snapshot schema with NO chat transcript or `change_history`), and `ExportedProjectEnvelope`.
   - Added optional M3 fields `RequirementItem.change_status`, `AnalysisResponse.latest_clarification_response`, and `AnalysisResponse.clarification_summary` preserving Round 2/M1/M2 fixture compatibility.

2. **Runtime Guards, Source Labels & Clarification API Clients ([api.ts](file:///c:/BriefReady/frontend/src/lib/api.ts))**
   - Extended `VALID_EVIDENCE_SOURCE_IDS` and `formatEvidenceSourceLabel()` (`"previous_accepted_stage"` -> `"Previous accepted stage"`).
   - Added `validateClarificationResponse()` accepting concise client replies (`>= 2` printable non-whitespace characters up to `15,000`, e.g., `"No COD"`, `"AWS"`, `"Use UPI"`) while rejecting blank, single-char, null-byte, or oversized strings without using control-character regex literals.
   - Added `isClarificationResolutionStatus()`, `isRequirementChangeStatus()`, `isQuestionResolutionRecord()`, `isRequirementChangeRecord()`, `isClarificationSummary()`, `isCustomChecklistItem()`, and updated `isRequirementItem()` + `isAnalysisResponse()`.
   - Extracted shared `postAnalysisEndpoint()` helper reused by `analyzeClientRequest()`, `clarifyClientProject()`, and `reclassifyRequirement()` with timeout/`AbortController`/sanitized HTTP error mapping (`404`, `413`, `422`, `429`, `502`, `503`, `504`).

3. **Native Atomic IndexedDB Workspace Repository ([storage.ts](file:///c:/BriefReady/frontend/src/lib/storage.ts))**
   - Implemented `IndexedDbProjectDriver` over browser `IndexedDB` (`briefready_workspace`, schema version `1`) using explicit `["projects", "meta"]` object stores and multi-store `readwrite` atomic transactions, plus `MemoryProjectStorageDriver` for fast isolated Node testing and `ProjectStorageError` (`quota_exceeded`, `storage_unavailable`, `transaction_failed`, `not_found`, `validation_error`).
   - Built `createProjectRepository()` providing `hydrateWorkspace()`, `listProjects()`, `getProject()`, `createProject()`, `renameProject()`, `deleteProject()`, `switchActiveProject()`, `getActiveProject()`, `commitAnalysisSnapshot()` (enforcing immutable baseline `original_request`, shifting `current_project_snapshot` -> `previous_project_snapshot`, preserving deliverable checks via `source_requirement_id`, and keeping custom tasks intact), `saveDraftEdits()`, `saveCustomTasks()`, and `importProjectRecord()`.

4. **Strict Untrusted JSON Portability & Synchronized Exporters ([project_io.ts](file:///c:/BriefReady/frontend/src/lib/project_io.ts), [export.ts](file:///c:/BriefReady/frontend/src/lib/export.ts))**
   - Created `project_io.ts` enforcing `MAX_PROJECT_IMPORT_BYTES = 1_048_576` (`1 MB`) BEFORE parsing, prototype-pollution key rejection (`__proto__`, `constructor`, `prototype`) in both `JSON.parse` reviver and recursive property inspection, strict `ExportedProjectEnvelope` key allowlist checks, `schema_version === 1` checks, baseline `original_request` matching, `CONFIRMED`/non-`SUPERSEDED` deliverable invariant checks, and `inspectProjectIdCollision()`.
   - Extended `calculateChecklistProgress()` and `formatDeliverablesText()` in `export.ts` to support `customTasks` cleanly (preserving exact Round 2 output when `customTasks` is omitted and formatting cleanly when `deliverables.length === 0 && customTasks.length > 0`).
   - Added `formatWorkspaceExportMarkdown(project)` and `formatWorkspaceExportText(project)` outputting active workspace scope, storage notice, `original_request`, `latest_clarification_response`, `change_summary`, open questions, deliverables, and custom tasks.

5. **Wave 3 Frontend Unit Tests Added & Expanded**
   - Expanded [api.test.mjs](file:///c:/BriefReady/frontend/src/lib/api.test.mjs): M3 clarification guards, `"previous_accepted_stage"` label, concise validation, and mocked `POST /api/clarify` + `POST /api/reclassify` success/error handling.
   - Expanded [export.test.mjs](file:///c:/BriefReady/frontend/src/lib/export.test.mjs): custom task progress & empty-deliverables formatting plus `formatWorkspaceExportMarkdown()` and `formatWorkspaceExportText()`.
   - Created [storage.test.mjs](file:///c:/BriefReady/frontend/src/lib/storage.test.mjs): multi-project isolation, refresh persistence simulation, minimal snapshot key verification after 3+ clarifications, immutable baseline failure preservation, custom task persistence, and mock `IDBFactory` multi-store `["projects", "meta"]` atomicity + `QuotaExceededError` safety.
   - Created [project_io.test.mjs](file:///c:/BriefReady/frontend/src/lib/project_io.test.mjs): clean JSON export/import round-trip, rejection of `> 1 MB`, malformed JSON, `__proto__`/`constructor`/`prototype`, unknown keys, unsupported `schema_version`, mismatched `original_request`, and invalid deliverable references without mutating saved data, plus duplicate-ID collision copy vs replace modes.

---

## Verification Results

- `cd frontend; npm run lint`: exited `0` (`0` warnings, `0` errors).
- `cd frontend; npx tsc --noEmit`: exited `0` (`0` errors).
- `cd frontend; node --test src/lib/api.test.mjs src/lib/export.test.mjs src/lib/storage.test.mjs src/lib/project_io.test.mjs`: **18 passed, 0 failed, 0 skipped** in `188.319ms`.
- `git diff --check`: verified clean after updating state and summary.

---

## Known Limitations & Sequencing Note

- Only Waves 1–3 (`03-01-PLAN.md`, `03-02-PLAN.md`, `03-03-PLAN.md`) are complete. Wave 4 (`03-04-PLAN.md` — `ProjectSwitcherBar.tsx`, `ClarificationResponsePanel.tsx`, `RequirementCard.tsx`, `DeliverablesChecklistPanel.tsx`, `BriefReadyWorkspace.tsx` UI wiring, Next.js production build, and complete M3 exit gate) has not been executed yet.
