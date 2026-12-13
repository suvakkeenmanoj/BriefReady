# BriefReady — Round 3 Roadmap

Aligned with `ANTIGRAVITY.md` Section 7 (`M0`–`M5`) and `ROUND3_BASELINE.md` Sections 13–14.

---

## Phase Overview

| Phase / Milestone | Title | Focus & Requirements | Status |
| :--- | :--- | :--- | :--- |
| **M0** | Repository Audit & Baseline | Full codebase/test/security audit → `ROUND3_BASELINE.md` | **Completed** |
| **M1** | Evidence Intelligence & Reconciliation | L1, L3, Improvement 1 (multi-passage evidence, source offsets, semantic reconciliation, conditional conflict analysis) | **Completed** (`d7a0fb0`) |
| **M2** | Impact Prioritisation & Completeness Accuracy | L2, Improvement 2 (domain/context-aware completeness, deterministic `HIGH`/`MEDIUM`/`LOW` impact scoring, reasons & risks) | **Completed** (`807df56`) |
| **M3** | Latest-Stage Refinement & Persistent Workspace | L4, Improvement 3 (IndexedDB project CRUD/switching, `POST /api/clarify` reconciliation, COD/conditional updates, custom checklist, JSON/MD/TXT export/import) | **Implemented & Verified (`03-01`–`03-04`)** |
| **M4** | Cross-Domain Integration & Regression | Mandatory test matrix across e-commerce, booking, SaaS, healthcare, internal tools, long inputs, provider failures, frontend tests & build | **Pending** |
| **M5** | Production Hardening, Deployment & Submission | Secret/CORS/host audit, confirm live backend URL, approved production deploy, live smoke tests, README & submission PDF | **Pending** |

---

## Milestone Details & Exit Gates

### Milestone 0 — Repository Audit & Baseline (`M0`) — DONE
- Inspected all backend/frontend files, tests, security controls, and deployment references.
- Verified backend tests (`158 passed`), frontend lint, `tsc --noEmit`, `export.test.mjs` (`5 passed`), `npm run build`, `/health`, and `/docs`.
- Deliverable: `ROUND3_BASELINE.md` + GSD `.planning/` onboarding context.

### Milestone 1 — Evidence Intelligence & Round 2 Reconciliation (`M1`) — DONE (`d7a0fb0`)
- **Implemented Scope**: Source-aware `EvidenceItem` (`source_id`, `quote`, `start_offset`, `end_offset`, `verification_status`), multi-passage verification, semantic evidence-to-question reconciliation (L1), `conflict_analyzer.py` distinguishing `CONTRADICTION`, `CONDITIONAL_OVERLAP`, `POSSIBLE_CONFLICT`, and compatible conditional/exception rules (L3 / Improvement 1), PR #1 hardening Waves A–D & 1–3, plus `ConflictsPanel.tsx` and multi-source highlighting (`246 passed` backend, `9 passed` frontend).
- **Exit Gate**: L1, L3, and Improvement 1 tests pass alongside Round 2 regressions; merged into `main` at `d7a0fb0`.

### Milestone 2 — Impact Prioritisation & Completeness Accuracy (`M2`) — DONE (`807df56`)
- **Implemented Scope**: Context-aware domain profiling (`ProjectContextProfile`), internal 4-state `DimensionAssessment` (`NOT_APPLICABLE`, `CONFIRMED`, `UNCLEAR`, `MISSING`) with contextual `"why it matters"` explanations (`completeness.py`, L2); deterministic 5-factor `prioritizer.py` scoring (`HIGH`/`MEDIUM`/`LOW`, `ImpactFactorScores`, `PrioritizedDecision`, `reason`, `risk_if_unresolved`, `dependency_notes`, deterministic 5-key tie-breaking, strict `CONFIRMED`/`RESOLVED` exclusion) wired cleanly in `analyzer.py`/`brief_builder.py` with single Gemini call preserved (`call_count == 1`); plus `DecisionPrioritiesPanel.tsx`, runtime `CONFIRMED`-exclusion validation (`api.ts`), aligned badges, and priority-aware exports (`02-01`–`02-04`, `257` backend passed, `11` frontend passed).
- **Exit Gate**: L2 and Improvement 2 tests pass across 6+ domains (`HIGH`/`MEDIUM`/`LOW`, contextual compliance/accessibility escalation, ties, missing metadata, zero `CONFIRMED` ranking) alongside Round 2 and M1 regressions.

### Milestone 3 — Latest-Stage Refinement & Persistent Workspace (`M3`) — IMPLEMENTED (`03-01`–`03-04`)
- **Planned Scope**: M3 contracts & route-scoped body limits (`max_clarify_body_bytes`), dual-source verification (`original_request` + `latest_clarification_response`), single-call `extract_clarification()` (`L4` fallback/cooldown), `POST /api/clarify` + `POST /api/reclassify`, `clarification_reconciler.py` (`ANSWERED`/`PARTIALLY_ANSWERED`/`UNANSWERED`/`SUPERSEDED`, COD override & conditional `< ₹2,000` handling, order-threshold budget guard), atomic IndexedDB storage (`storage.ts`), untrusted versioned JSON export/import (`project_io.ts`), `ProjectSwitcherBar.tsx`, `ClarificationResponsePanel.tsx`, custom checklist tasks, human reclassification controls, and synchronized Markdown/plain-text exports (`03-01-PLAN.md`–`03-04-PLAN.md`).
- **Exit Gate**: Multi-project switching, refresh survival, COD removal & `< ₹2,000` conditional rule scenarios, JSON round-trip/validation, and failure-preservation tests pass.

### Milestone 4 — Integration & Regression (`M4`)
- **Planned Scope**: Full `ANTIGRAVITY.md` Section 8 mandatory test matrix, cross-domain E2E flows, provider failure simulations (`429`, `503`, `504`, timeout, malformed output), frontend tests, lint, `tsc`, and production build.
- **Exit Gate**: All critical automated and smoke tests pass with zero data-loss, evidence-integrity, or cross-project contamination defects.

### Milestone 5 — Production Hardening, Deployment & Submission (`M5`)
- **Planned Scope**: Confirm actual production backend host/URL, audit secrets/CORS/`ALLOWED_HOSTS`/`GEMINI_MODELS`/limits, deploy only with explicit developer approval, execute live production smoke tests, and finalize `README.md` and submission artifacts from genuine outputs.
- **Exit Gate**: Live production smoke test passes and documentation matches shipped behaviour.
