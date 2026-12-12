# BriefReady — Round 3 Roadmap

Aligned with `ANTIGRAVITY.md` Section 7 (`M0`–`M5`) and `ROUND3_BASELINE.md` Sections 13–14.

---

## Phase Overview

| Phase / Milestone | Title | Focus & Requirements | Status |
| :--- | :--- | :--- | :--- |
| **M0** | Repository Audit & Baseline | Full codebase/test/security audit → `ROUND3_BASELINE.md` | **Completed** |
| **M1** | Evidence Intelligence & Reconciliation | L1, L3, Improvement 1 (multi-passage evidence, source offsets, semantic reconciliation, conditional conflict analysis) | **Pending Approval** |
| **M2** | Impact Prioritisation & Completeness Accuracy | L2, Improvement 2 (domain/context-aware completeness, deterministic `HIGH`/`MEDIUM`/`LOW` impact scoring, reasons & risks) | **Pending** |
| **M3** | Latest-Stage Refinement & Persistent Workspace | L4, Improvement 3 (IndexedDB project CRUD/switching, `POST /api/clarify` reconciliation, COD/conditional updates, custom checklist, JSON/MD/TXT export/import) | **Pending** |
| **M4** | Cross-Domain Integration & Regression | Mandatory test matrix across e-commerce, booking, SaaS, healthcare, internal tools, long inputs, provider failures, frontend tests & build | **Pending** |
| **M5** | Production Hardening, Deployment & Submission | Secret/CORS/host audit, confirm live backend URL, approved production deploy, live smoke tests, README & submission PDF | **Pending** |

---

## Milestone Details & Exit Gates

### Milestone 0 — Repository Audit & Baseline (`M0`) — DONE
- Inspected all backend/frontend files, tests, security controls, and deployment references.
- Verified backend tests (`158 passed`), frontend lint, `tsc --noEmit`, `export.test.mjs` (`5 passed`), `npm run build`, `/health`, and `/docs`.
- Deliverable: `ROUND3_BASELINE.md` + GSD `.planning/` onboarding context.

### Milestone 1 — Evidence Intelligence & Round 2 Reconciliation (`M1`)
- **Planned Scope**: Source-aware `EvidenceItem` (`source_id`, `quote`, `start_offset`, `end_offset`, `verification_status`), multi-passage verification, semantic evidence-to-question reconciliation (L1), and `conflict_analyzer.py` distinguishing `CONTRADICTION`, `CONDITIONAL_OVERLAP`, `POSSIBLE_CONFLICT`, and compatible conditional/exception rules (L3 / Improvement 1), plus `ConflictsPanel.tsx` and multi-source highlighting.
- **Exit Gate**: L1, L3, and Improvement 1 tests pass (direct, distant, conditional, exception, ambiguous, no-conflict, unverifiable quote, semantic no-false-missing); Round 2 regressions pass.

### Milestone 2 — Impact Prioritisation & Completeness Accuracy (`M2`)
- **Planned Scope**: Context-aware domain profiling & internal `NOT_APPLICABLE` completeness rules with gap explanations (L2); deterministic `prioritizer.py` scoring (`HIGH`/`MEDIUM`/`LOW`, `reason`, `risk_if_unresolved`, deterministic tie-breaking, excluding `CONFIRMED` items) + UI priority badges/sorting/exports.
- **Exit Gate**: L2 and Improvement 2 tests pass across multiple domains (`HIGH`/`MEDIUM`/`LOW`, contextual exceptions, ties, missing metadata).

### Milestone 3 — Latest-Stage Refinement & Persistent Workspace (`M3`)
- **Planned Scope**: `POST /api/clarify` (+ optional human reclassification endpoint), `clarification_reconciler.py`, IndexedDB project store (`storage.ts`), `project_io.ts` (untrusted JSON import/export + MD/TXT export), minimal snapshot model (no full chat history), `ProjectSwitcherBar.tsx`, `ClarificationResponsePanel.tsx`, custom checklist tasks, and L4 snapshot preservation on failure.
- **Exit Gate**: Multi-project switching, refresh survival, COD removal & `< ₹2,000` conditional rule scenarios, JSON round-trip/validation, and failure-preservation tests pass.

### Milestone 4 — Integration & Regression (`M4`)
- **Planned Scope**: Full `ANTIGRAVITY.md` Section 8 mandatory test matrix, cross-domain E2E flows, provider failure simulations (`429`, `503`, `504`, timeout, malformed output), frontend tests, lint, `tsc`, and production build.
- **Exit Gate**: All critical automated and smoke tests pass with zero data-loss, evidence-integrity, or cross-project contamination defects.

### Milestone 5 — Production Hardening, Deployment & Submission (`M5`)
- **Planned Scope**: Confirm actual production backend host/URL, audit secrets/CORS/`ALLOWED_HOSTS`/`GEMINI_MODELS`/limits, deploy only with explicit developer approval, execute live production smoke tests, and finalize `README.md` and submission artifacts from genuine outputs.
- **Exit Gate**: Live production smoke test passes and documentation matches shipped behaviour.
