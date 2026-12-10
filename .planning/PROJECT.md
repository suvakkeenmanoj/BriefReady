# BriefReady — Round 3 Project Context

**Team:** SM51
**Competition:** CodeCrafters India 2026 — Round 3
**Repository:** `https://github.com/suvakkeenmanoj/BriefReady`
**Development Branch:** `round3-development`
**Live Frontend (Round 2):** `https://brief-ready-opal.vercel.app/`
**Backend Production Host:** Verify live platform configuration (`README.md` cites Microsoft Azure App Service; `AGENTS.md` cites Render; no deployment manifest is committed in the repo).

---

## Product Vision & Core Guarantee

BriefReady is an evidence-first AI workspace that converts informal client requests into structured, quote-verified project briefs, clarification questions, and actionable deliverables—without allowing unsupported AI assumptions to silently become committed project scope.

### Non-Negotiable Principles
1. **Verbatim Baseline Preservation**: Keep `original_request` intact character-for-character.
2. **Untrusted AI Boundary**: Validate all Gemini JSON responses with Pydantic (`ExtractedAnalysisPayload`) and verify every supporting quote deterministically in Python against its named source.
3. **Confirmed-Only Scope & Deliverables**: Unsupported or ambiguous items are never labelled `CONFIRMED` and never enter `confirmed_scope` or `deliverables`. Unresolved decisions remain explicitly marked `[To be confirmed]`.
4. **Preserve Working Round 2 Behaviour**: All Round 2 flows (`POST /api/analyze`, `GET /health`, 3-state classification, 12-dimension completeness, confirmed-only brief/checklist, exports, and Gemini multi-model fallback/cooldown) remain functional and regression-tested.
5. **Deliberate M3 Storage Boundary**: Do **not** build a full chat-history archive. Retain only `original_request`, `latest_clarification_response`, `previous_project_snapshot` (comparison/rollback), and `current_project_snapshot` (reconciled state).

---

## Authoritative Context Documents
- `ANTIGRAVITY.md` — Authoritative Round 3 engineering specification, L1–L4 fixes, Improvements 1–3, mandatory test matrix, and M0–M5 gates.
- `ROUND3_BASELINE.md` — Verified M0 repository audit, architecture inventory, test results (`158 passed` backend, lint/tsc/build/`5 passed` frontend), known debt, and file-by-file plan.
- `AGENTS.md` — Project engineering rules, security posture, and Round 2 vs. Round 3 scope boundaries.
- `.planning/codebase/` — 7 mapped codebase reference files (`STACK.md`, `INTEGRATIONS.md`, `ARCHITECTURE.md`, `STRUCTURE.md`, `CONVENTIONS.md`, `TESTING.md`, `CONCERNS.md`).
