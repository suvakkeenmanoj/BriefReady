# Phase 1 (Milestone 1): Evidence Intelligence & Round 2 Evidence Reconciliation - Research

**Researched:** 2026-12-10
**Domain:** Evidence traceability, deterministic quote verification, semantic requirement-to-question reconciliation (L1), and conditional conflict analysis (L3 / Improvement 1) across FastAPI/Pydantic v2 + Google Gemini + Next.js/TypeScript
**Confidence:** HIGH

---

## Project Constraints (from `AGENTS.md`, `ANTIGRAVITY.md`, and `.planning/config.json`)

- **Preserve Round 2 API & Behavior (`ANTIGRAVITY.md:20-21`, `.planning/config.json:8`):** Keep `GET /health`, `GET /docs`, `GET /openapi.json`, and `POST /api/analyze` backward-compatible (`preserve_round2_compatibility: true`); never break the existing three-state public contract (`CONFIRMED`, `UNCLEAR`, `MISSING`) or confirmed-only brief/deliverable guarantees.
- **Deterministic Verification Authority (`AGENTS.md` §4–5, `ANTIGRAVITY.md:402-406`):** Every evidence item must reference its own `source_id`, be verified deterministically in Python against that exact source, and preserve exact quotes with reliable offsets. Unsupported claims must never be labeled `CONFIRMED`.
- **Single-Call AI Discipline & Untrusted Output (`AGENTS.md` §5, §8):** Keep Gemini API keys backend-only, wrap `<client_request>` as untrusted data, validate AI outputs with `extra="ignore"`, and avoid unnecessary extra LLM calls (`test_analyze_api.py:101` asserts `call_count == 1`).
- **Scope Boundaries (`AGENTS.md` §10, §12.3, `.planning/config.json:10-13`):** No authentication, no server database, no full chat-history archive, no impact prioritization (`HIGH`/`MEDIUM`/`LOW` belongs to M2), and no browser project persistence/clarification endpoint (`POST /api/clarify` belongs to M3).
- **Controlled Workflow (`.planning/config.json:4-9`, `ANTIGRAVITY.md:34-35, 605-609`):** Do not modify application source code or commit/deploy without developer approval.

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
| :--- | :--- | :--- |
| **R2-01** | Preserve `GET /health`, `GET /docs`, `GET /openapi.json`, and `POST /api/analyze` compatibility | Keep `RequirementItem.evidence_quote` & `evidence_status` synchronized with `evidence_items`; default new response fields (`evidence_items=[]`, `conflicts=[]`, `linked_conflict_id=None`) and keep `AnalysisRequest` untouched. |
| **R2-02** | Preserve verbatim `original_request`, 3-state classification, quote normalization/word boundaries, splitting, 12-dimension completeness + exclusions, confirmed-only brief/deliverables | Extend `QuoteVerificationResult` and `_normalize_with_spans` without altering matching semantics; maintain `is_deliverable_eligible` and `build_project_brief` rules; downgrade conflicting `CONFIRMED` items to `UNCLEAR` so contradicted claims never leak into deliverables. |
| **R2-03** | Preserve Gemini multi-model fallback, `429` cooldowns, bounded retries, and `ErrorResponse` mapping | Keep single-call extraction in `GeminiRequirementExtractor.extract` (`_build_generation_config` using extended `ExtractedAnalysisPayload`), preserving `call_count == 1`, `ModelCooldownRegistry`, and sanitized error codes. |
| **L1** | Eliminate false `MISSING` classifications and duplicate/already-answered clarification questions via semantic evidence-to-question reconciliation | Add deterministic semantic dimension/topic inference across `completeness.py` & `brief_builder.py`; expand coverage heuristics (e.g., `"online payments"`, written timelines, single-role internal apps, common cloud hosts); prune Gemini `MISSING` items covered by verified requirements; add topic-level question deduplication while preserving distinct sub-facets. |
| **L3 / I1-01** | Support multiple verified evidence passages per requirement (`source_id`, `quote`, `start_offset`, `end_offset`, `verification_status`) | Add `EvidenceSourceId`, `EvidenceItem`, and `RequirementItem.evidence_items` (`brief.py`); extend `ExtractedRequirementCandidate.evidence_quotes` (`list[str]`) alongside legacy `evidence_quote`. |
| **I1-02** | Deterministically verify every quoted passage against its own named source (`original_request` or future `latest_clarification_response`) | Add `verify_quote_in_sources` and `find_all_quote_matches` over `_normalize_with_spans` (`evidence_verifier.py`), never cross-verifying against another source, and disambiguating repeated identical phrases via span tracking. |
| **I1-03** | Detect contradictions across distant passages (and prepare source-aware verification for cross-stage M3) | Combine single-call Gemini `ExtractedConflictCandidate` extraction with deterministic contradiction heuristics in `conflict_analyzer.py` across the full request text and verified requirements. |
| **I1-04** | Classify `CONTRADICTION`, `CONDITIONAL_OVERLAP`, `POSSIBLE_CONFLICT`, and compatible conditional/exception rules without inventing resolution rules | Explicit conditional/exception markers (`except`, `unless`, `below ₹X`, `premium members`, `additional handling charge`) prevent misclassifying compatible rules as `CONTRADICTION`; disjoint compatible rules emit no false conflict; ambiguous interactions emit `CONDITIONAL_OVERLAP` / `POSSIBLE_CONFLICT` with `NEEDS_REVIEW`. |
| **I1-05** | Provide `conflict_id`, `involved_requirement_ids`, `explanation`, verified `evidence_items`, `resolution_status`, and `linked_question_id` + frontend UI | Add `ConflictItem` schema (`brief.py`), `ConflictsPanel.tsx`, codepoint-safe offset highlighting in `OriginalRequestPanel.tsx`, multi-passage display in `RequirementCard.tsx`, and runtime guards in `api.ts`. |
</phase_requirements>

---

## Summary

Phase 1 (Milestone 1) upgrades BriefReady's core analysis pipeline from single-quote string matching to **source-aware multi-passage evidence intelligence**, **semantic evidence-to-question reconciliation (L1)**, and **conditional conflict analysis (L3 / Improvement 1)** while preserving 100% compatibility with Round 2's `POST /api/analyze` contract and 158 passing backend tests.

In the current codebase, `_normalize_with_spans()` (`backend/app/services/evidence_verifier.py:133-167`) already computes exact `(orig_start, orig_end)` character offsets into the source string, and `verify_quote()` (`evidence_verifier.py:212-214`) computes `orig_start` and `orig_end` internally before discarding them and returning only `matched_quote`. Exposing `start_offset`, `end_offset`, `source_id`, and `find_all_quote_matches()` unlocks exact multi-passage `EvidenceItem` provenance, reliable disambiguation of repeated identical phrases, and offset-accurate frontend highlighting in `OriginalRequestPanel.tsx` (replacing `text.indexOf(quote)` at `OriginalRequestPanel.tsx:15`, which breaks on repeated phrases and lacks multi-source support).

For **L1**, inspection of `completeness.py` (1,570 lines) and `brief_builder.py` reveals three exact failure modes: (1) narrow regex coverage predicates (`_budget_covered`, `_timeline_covered`, `_payments_covered`, `_hosting_covered`, `_users_roles_covered`) miss valid phrasing when Gemini omits `category`, notably requiring `distinct_role_groups >= 2` in `_users_roles_covered` (`completeness.py:917`) and omitting policy-scoped `"online payments only"` / concrete methods from `_CONCRETE_PAYMENT_METHOD_RE` (`completeness.py:147-153`); (2) `_should_prune_inapplicable_missing()` (`completeness.py:1474-1500`) only prunes excluded capabilities, not Gemini-emitted `MISSING` items already satisfied by verified `CONFIRMED` or `UNCLEAR` requirements; and (3) `build_clarification_questions()` (`brief_builder.py:264`) deduplicates only by exact normalized string `_normalize_question_key()`, emitting semantically duplicate questions across overlapping items and synthetic `req-gap-*` items.

For **L3 / Improvement 1**, extending the existing single Gemini structured call (`ExtractedAnalysisPayload` in `brief.py:327-333`) with `evidence_quotes` and `conflicts` avoids an extra LLM round-trip (preserving `call_count == 1` and timeout budgets) while a new deterministic `conflict_analyzer.py` service verifies every quoted conflict passage against its own `source_id`, runs deterministic contradiction safety nets, distinguishes `CONTRADICTION` from compatible `CONDITIONAL_OVERLAP` / `POSSIBLE_CONFLICT`, downgrades contradicted `CONFIRMED` items to `UNCLEAR` so contradicted claims never enter deliverables, and links focused clarification questions.

**Primary recommendation:** Execute M1 as a tracer-first four-wave sequence (`M1A -> M1B -> M1C -> M1D`): (1) M1A: schema + offset-aware `EvidenceItem` verification with Round 2 field sync (`01-01`), (2) M1B: L1 semantic reconciliation in `completeness.py` / `brief_builder.py` (`01-02`), (3) M1C: `conflict_analyzer.py` + single-call Gemini extraction + `analyzer.py` wiring (`01-03`), and (4) M1D: frontend `ConflictsPanel.tsx`, codepoint-safe offset highlighting, and `api.ts` runtime guards (`01-04`).

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
| :--- | :--- | :--- | :--- |
| Verbatim source preservation & size/input validation | API / Backend | Browser / Client | `AnalysisRequest` (`brief.py:35-72`) and `enforce_max_body_size` (`main.py:51-88`) enforce authoritative bounds; client validation (`api.ts:58-82`) only provides early UX feedback. |
| Candidate requirement, multi-quote, and conflict extraction | API / Backend (Gemini integration) | — | Server-only `GeminiRequirementExtractor` (`gemini_client.py:523`) keeps `GEMINI_API_KEY` (`SecretStr`) off the client and treats AI output as untrusted (`extra="ignore"`). |
| Deterministic quote, offset, and `source_id` verification | API / Backend (`evidence_verifier.py`) | — | AI cannot be trusted to report accurate substrings or offsets; Python deterministically computes `start_offset`, `end_offset`, `matched_quote`, and downgrades unsupported claims. |
| Conflict verification, conditional classification & brief safety | API / Backend (`conflict_analyzer.py`) | — | Deterministic verification of conflict quotes against each `source_id`, conditional/exception guardrails, and downgrading contradicted `CONFIRMED` items to `UNCLEAR` before `ProjectBrief` assembly. |
| Semantic evidence-to-question & completeness reconciliation (L1) | API / Backend (`completeness.py`, `brief_builder.py`) | — | Deterministic reconciliation ensures one canonical requirement state, suppresses false `MISSING` gaps and duplicate questions, and preserves confirmed-only deliverables. |
| Multi-passage rendering, `ConflictsPanel`, & offset highlighting | Browser / Client (`src/components/`, `src/lib/api.ts`) | — | Runtime shape validation (`api.ts`) guards untrusted payloads; React components render verified evidence spans, conflicts, and codepoint-safe `<mark>` highlights without business logic. |

---

## Standard Stack

No new external third-party packages are required for Phase 1; M1 builds strictly on the verified existing stack already installed in `backend/requirements.txt` and `frontend/package.json`.

### Core (Existing Verified Stack)
| Library | Version | Purpose | Why Standard |
| :--- | :--- | :--- | :--- |
| FastAPI | `>=0.165.0,<0.166.0` | HTTP API (`POST /api/analyze`) & DI | Verified in `backend/requirements.txt:1` |
| Pydantic / pydantic-settings | `>=2.9.0,<3.0.0` / `>=2.6.0,<3.0.0` | Strict domain invariants (`extra="forbid"`), untrusted AI parsing (`extra="ignore"`), config | Verified in `backend/requirements.txt:4-5` |
| google-genai | `>=3.7.0,<4.0.0` | Structured JSON extraction (`response_schema=ExtractedAnalysisPayload`) | Verified in `backend/requirements.txt:6` |
| Next.js / React / TypeScript | `16.5.0` / `19.3.1` / `^5` | App Router client workspace, strict typing (`strict: true`) | Verified in `frontend/package.json:12-14, 24` |
| Tailwind CSS | `4.3.3` | Utility-first styling (`@tailwindcss/turbopack`) | Verified in `frontend/package.json:17, 23` |

### Supporting / Testing (Existing Verified Stack)
| Library | Version | Purpose | When to Use |
| :--- | :--- | :--- | :--- |
| pytest + httpx | `>=8.3.0,<9.0.0` / `>=0.27.0,<1.0.0` | Backend unit & `TestClient` integration tests | Verified in `backend/requirements.txt:7-8` |
| Node `node:test` + `--experimental-strip-types` | Node `v24.16.0` | Frontend unit tests (`src/lib/*.test.mjs`) without Jest/Vitest bloat | Verified in `ROUND3_BASELINE.md:234` and runtime `node --version` |

### Package Legitimacy Audit
- **Not applicable (no new external packages installed in Phase 1).** All implementation uses standard library modules (`unicodedata`, `re`, `dataclasses`, `enum`) and existing verified dependencies.

---

## Architecture Patterns

### System Architecture Diagram

```text
  [Browser UI: RequestInputForm]
                |
                v  POST /api/analyze { client_request }
  [FastAPI: analyze_request -> analyzer.analyze_client_request]
                |
                +--> (1) GeminiRequirementExtractor.extract (single structured call)
                |         └─> ExtractedAnalysisPayload (requirements + evidence_quotes + conflicts)
                |
                +--> (2) evidence_verifier.verify_requirements(sources={"original_request": verbatim})
                |         ├─> _normalize_with_spans + find_all_quote_matches -> (start_offset, end_offset, exact_slice)
                |         ├─> Syncs evidence_items[] <-> legacy evidence_quote & evidence_status
                |         └─> Downgrades unsupported CONFIRMED -> UNCLEAR(UNSUPPORTED); strips MISSING quotes
                |
                +--> (3) conflict_analyzer.analyze_conflicts(sources, requirements, candidate_conflicts)
                |         ├─> Verifies every conflict quote against its exact source_id
                |         ├─> Distinguishes CONTRADICTION vs CONDITIONAL_OVERLAP vs POSSIBLE_CONFLICT
                |         ├─> Applies deterministic contradiction checks (exclusion vs inclusion, incompatible rules)
                |         └─> Downgrades contradicted CONFIRMED items -> UNCLEAR(VERIFIED) w/ explanation note
                |
                +--> (4) completeness.evaluate_completeness + L1 semantic reconciliation
                |         ├─> Infers canonical dimensions from category_by_id + semantic evidence/title matching
                |         ├─> Prunes redundant Gemini MISSING items already covered by verified evidence
                |         └─> Emits req-gap-* only for genuinely absent applicable dimensions
                |
                +--> (5) brief_builder.build_clarification_questions + build_project_brief
                |         ├─> Links conflict questions to UNCLEAR targets (linked_conflict_id <-> linked_question_id)
                |         ├─> Suppresses already-answered & semantically duplicate questions
                |         └─> Builds confirmed-only ProjectBrief + DeliverableItem[] (no contradicted/unclear scope)
                |
                v  AnalysisResponse (Pydantic cross-reference validated)
  [Frontend: api.ts (isAnalysisResponse) -> BriefReadyWorkspace]
        ├─> OriginalRequestPanel (codepoint-safe Array.from offset <mark> highlighting)
        ├─> ConflictsPanel (relationship/resolution badges, evidence quotes, req/question links)
        ├─> RequirementsBoard -> RequirementCard (multi-passage EvidenceItem list + source badges)
        └─> ClarificationQuestionsPanel, EditableBriefPanel, DeliverablesChecklistPanel
```

### Recommended Project Structure (M1 Scope)
```text
backend/app/
├── schemas/
│   ├── __init__.py          # Export EvidenceSourceId, EvidenceItem, ConflictItem, ConflictRelationship, ConflictResolutionStatus
│   └── brief.py             # Extended RequirementItem, ClarificationQuestion, AnalysisResponse, Extracted* candidates
├── services/
│   ├── __init__.py          # Export conflict_analyzer symbols + new evidence_verifier types
│   ├── analyzer.py          # Wire conflict_analyzer between verify_requirements and evaluate_completeness
│   ├── evidence_verifier.py # Source-aware multi-passage verification, offsets, find_all_quote_matches
│   ├── conflict_analyzer.py # [NEW] Conditional/exception/contradiction verification & deterministic analysis
│   ├── completeness.py      # L1 semantic coverage, redundant MISSING pruning, canonical dimension resolution
│   ├── brief_builder.py     # Semantic question deduplication, conflict question linking, build_analysis_response sync
│   └── gemini_client.py     # Updated _SYSTEM_INSTRUCTION for multi-passage quotes & conditional/conflict extraction
frontend/src/
├── types/brief.ts           # EvidenceSourceId, EvidenceItem, ConflictItem, HighlightTarget, optional R2-compat fields
├── lib/api.ts               # Runtime type guards for evidence_items, conflicts, linked_conflict_id + normalization
└── components/
    ├── ConflictsPanel.tsx        # [NEW] Conflict cards with relationship/status badges, quotes, req/question links
    ├── OriginalRequestPanel.tsx  # Codepoint-safe offset highlighting + source-aware highlight label
    ├── RequirementCard.tsx       # Multi-passage evidence list + source badge + per-passage highlight button
    ├── RequirementsBoard.tsx     # Pass HighlightTarget callback down to RequirementCard
    ├── ClarificationQuestionsPanel.tsx # Anchor id="question-{id}" + conflict badge when linked_conflict_id set
    └── BriefReadyWorkspace.tsx   # HighlightTarget state, ConflictsPanel wiring, nav jump link
```

---

### Pattern 1: Source-Aware `EvidenceItem` with 100% Round 2 Backward Compatibility

**Verified existing constraints (`backend/app/schemas/brief.py:75-177`, `backend/tests/test_schemas.py:44-191`):**
- `RequirementItem` currently declares (`brief.py:78-86`):
  ```python
  model_config = ConfigDict(extra="forbid")
  id: str
  title: str
  description: str
  status: RequirementStatus
  evidence_quote: str | None = None
  evidence_status: EvidenceStatus = EvidenceStatus.NOT_APPLICABLE
  evidence_note: str | None = None
  ```
- Existing unit tests in `test_schemas.py`, `test_evidence_verifier.py`, `test_brief_builder.py`, and `test_completeness.py` instantiate `RequirementItem(..., evidence_quote="...", evidence_status=EvidenceStatus.VERIFIED)` **without** supplying `original_request` or `evidence_items`.

**Prescriptive M1 Design:**
1. Add `EvidenceSourceId(StrEnum)` and `EvidenceItem(BaseModel)` (`extra="forbid"`):
   - `EvidenceSourceId`: `ORIGINAL_REQUEST = "original_request"`, `LATEST_CLARIFICATION_RESPONSE = "latest_clarification_response"`.
   - `EvidenceItem`:
     - `source_id: EvidenceSourceId = EvidenceSourceId.ORIGINAL_REQUEST`
     - `quote: str` (validated non-blank without `.strip()`, preserving exact slice whitespace)
     - `start_offset: int | None = None` (`ge=0`)
     - `end_offset: int | None = None` (`gt=0`)
     - `verification_status: EvidenceStatus = EvidenceStatus.VERIFIED`
     - Model validator on `EvidenceItem`:
       - If `verification_status == EvidenceStatus.VERIFIED`: `start_offset` and `end_offset` must both be non-`None` with `0 <= start_offset < end_offset`.
       - If `verification_status != EvidenceStatus.VERIFIED`: `start_offset` and `end_offset` must both be `None` (never attach fake offsets to unverified evidence).
2. Extend `RequirementItem` with `evidence_items: list[EvidenceItem] = Field(default_factory=list)`:
   - **Never fabricate offsets when `RequirementItem` is constructed directly in legacy unit tests:** If a caller provides `evidence_quote="..."` and `evidence_status=VERIFIED` with `evidence_items=[]`, leave `evidence_items == []` (do NOT invent `start_offset=0, end_offset=len(quote)`).
   - **Sync `evidence_items` -> legacy `evidence_quote` / `evidence_status`:**
     - If `evidence_items` is non-empty:
       - If `status == MISSING`: raise `ValueError("Missing requirements must not contain source quotations.")`.
       - All items stored in `RequirementItem.evidence_items` must have `verification_status == EvidenceStatus.VERIFIED` (consistent with `test_schemas.py:110-120`: unsupported quotes must be removed rather than attached). If `evidence_status == UNSUPPORTED` while `evidence_items` is non-empty, raise `ValueError`.
       - If `evidence_quote is None`: auto-populate `evidence_quote = evidence_items[0].quote` and set `evidence_status = EvidenceStatus.VERIFIED` (if `NOT_APPLICABLE`).
       - If `evidence_quote is not None`: verify `evidence_quote` matches one of `[e.quote for e in evidence_items]` so legacy and multi-passage fields never contradict each other.
   - **Propagate in `ReclassificationRequest.apply()` (`brief.py:155-176`) and `verify_reclassification()` (`evidence_verifier.py:581-627`):**
     - Moving to `MISSING` clears `evidence_quote=None`, `evidence_status=NOT_APPLICABLE`, `evidence_items=[]`.
     - Moving between `UNCLEAR` and `CONFIRMED` re-verifies each `EvidenceItem` against its `source_id` (defaulting to `original_request` if only `item.evidence_quote` was provided) and preserves `evidence_items`.
3. Extend `ExtractedRequirementCandidate` (`extra="ignore"`, `brief.py:293-309`):
   - Keep `evidence_quote: str | None = None` and add `evidence_quotes: list[str] = Field(default_factory=list)` (or optional `evidence_passages` if needed in M3; for M1 `list[str]` keeps Gemini's structured JSON schema flat and reliable).
   - In `verify_requirements()`, gather candidate quotes in order: `[candidate.evidence_quote, *candidate.evidence_quotes]`, verify each via `verify_quote_in_sources()`, deduplicate by `(source_id, start_offset, end_offset)`, attach all verified `EvidenceItem`s to `evidence_items`, and set `evidence_quote = evidence_items[0].quote`.
   - If *some* quotes for a `CONFIRMED` candidate verify and *one* extra quote is fabricated, emit a warning for the rejected quote while keeping the verified passage(s) (or downgrade to `UNCLEAR(UNSUPPORTED)` only when **zero** quotes verify). Document this explicitly in `evidence_note` / `warnings`!

---

### Pattern 2: Exposing Reliable Offsets & Disambiguating Repeated Phrases in `evidence_verifier.py`

**Verified existing behavior (`backend/app/services/evidence_verifier.py:114-226`):**
- `_normalize_with_spans(text)` (`lines 133-167`) builds `normalized_chars` and `spans: list[tuple[int, int]]`, tracking grapheme/combining clusters, stripping `_IGNORED_CHARS` (`\u200b`, `\u200c`, `\u200d`, `\ufeff`, `\u00ad`), applying `NFKC` + `_PUNCTUATION_MAP` + `.casefold()`, and collapsing internal whitespace.
- `verify_quote()` (`lines 211-218`) already computes:
  ```python
  orig_start = source_spans[pos][0]
  orig_end = source_spans[pos + len(norm_quote) - 1][1]
  exact_slice = original_request[orig_start:orig_end]
  ```
  before returning `QuoteVerificationResult(is_verified=True, matched_quote=exact_slice)`.

**Prescriptive M1 Design:**
1. Extend `QuoteVerificationResult` (`evidence_verifier.py:114-121`) with defaulted fields:
   ```python
   @dataclass(frozen=True)
   class QuoteVerificationResult:
       is_verified: bool
       matched_quote: str | None
       reason: str | None = None
       start_offset: int | None = None
       end_offset: int | None = None
       source_id: str | None = None
   ```
   Existing callers checking `.is_verified`, `.matched_quote`, `.reason` are 100% unaffected.
2. Add `find_all_quote_matches(source_text: str, candidate_quote: str | None) -> list[tuple[int, int, str]]`:
   - Reuses `_normalize_with_spans` + `_has_word_boundaries` across `search_from = pos + 1`, collecting every non-overlapping `(orig_start, orig_end, source_text[orig_start:orig_end])` match (advance `search_from` past `pos + len(norm_quote)` once matched, or `pos + 1` if rejected by `_has_word_boundaries`).
3. Add `verify_quote_in_sources(sources: Mapping[str, str], candidate_quote: str | None, *, source_id: str = "original_request", excluded_spans: set[tuple[str, int, int]] | None = None) -> QuoteVerificationResult`:
   - Looks up **only** `sources.get(source_id)`. If `source_id` is not present in `sources`, returns `is_verified=False` (`"Unknown evidence source"`). **Never** silently falls back to searching a different source!
   - Uses `find_all_quote_matches(source_text, candidate_quote)`:
     - If `excluded_spans` is provided (e.g., when resolving two distinct conflict passages that quote an identical repeated phrase in the same source), selects the first `(start, end, slice)` not in `excluded_spans`; if all matches are already in `excluded_spans`, returns the first match (or lets the caller see the span collision).
     - `verify_quote(original_request, candidate_quote)` remains a clean thin wrapper calling `verify_quote_in_sources({"original_request": original_request}, candidate_quote, source_id="original_request")`, preserving 100% compatibility with all existing tests.

---

### Pattern 3: Fixing L1 (Evidence-to-Question Reconciliation & Semantic Deduplication)

**Verified root causes in current code:**
1. **Narrow regex coverage + missing `category` handling in `completeness.py`:**
   - `_CONCRETE_PAYMENT_METHOD_RE` (`completeness.py:147-153`) matches specific gateways/methods (`stripe|razorpay|paypal|...|upi|cash on delivery|cod|...`) but does **not** recognize explicit policy-scoped `"online payments only"`, `"bank transfer"`, `"wire transfer"`, `"Paytm"`, `"PhonePe"`, `"digital wallets"`, or `"QR payments"` (note: bare `"online payments"` without a method or `"only"` must remain uncovered per Round 2 `test_completeness.py:1064, 1251`). Furthermore, line 1078 (`has_deferral = bool(_TENTATIVE_INTEGRATION_RE.search(original_request))`) sets `has_deferral` globally across the whole request and line 1091 triggers sentence-level exclusion if `_INDECISION_OR_DEFERRAL_RE` matches *another* clause in the same sentence (`"Accept Razorpay and maybe add gift cards later"`).
   - `_TIMELINE_REQ_RE` (`completeness.py:221-224`) omits `"release date"`, `"completion date"`, `"target date"`, and `_CONCRETE_TIMELINE_RE` (`lines 137-145`) requires `\d+` (missing written-out durations like `"within two weeks"` or `"in six weeks"` and `"before <event/month>"`).
   - `_BUDGET_REQ_RE` (`completeness.py:216-219`) misses `"spend limit"`, `"funding"`, `"financial cap"`, `"allocated amount"`.
   - `_CONCRETE_HOSTING_RE` (`completeness.py:155-162`) omits `"cloudflare"`, `"railway"`, `"fly.io"`, `"firebase hosting"` / `"deployed on firebase"` (note: never bare `"firebase"` because `"Push notifications via Firebase"` in `test_completeness.py:1848, 1882` is an integration, not hosting), `"supabase"`, `"linode"`, `"hostinger"`, `"self-hosted"`, `"internal servers"`, `"company servers"`.
   - `_users_roles_covered` (`completeness.py:878-918`) requires `distinct_role_groups >= 2` unless `_ROLE_MODEL_EXPLICIT_RE` or `_is_confirmed_portfolio_single_owner()` matches, causing false `MISSING` gaps on single-role internal tools (`"internal tool for warehouse staff only"`), and `_GUEST_CHECKOUT_RE` (`lines 272-280`) misses `"without logging in"` / `"no login required"`.
2. **Gemini-emitted `MISSING` items not pruned when already covered (`completeness.py:1474-1530`):**
   - `_should_prune_inapplicable_missing()` only checks explicitly excluded `payments`/`delivery_fulfillment`/integrations and portfolio single-owner `users_roles`. If Gemini emits a redundant `MISSING` item (e.g., `"Payment Gateway"` when `"Accept UPI and Razorpay"` is already `CONFIRMED`, or `"Budget"` when `"Total budget is ₹1,20,000"` is `CONFIRMED`), `evaluate_completeness` preserves the false `MISSING` item!
3. **Exact-string-only question deduplication (`brief_builder.py:206-210, 261-319`):**
   - `_normalize_question_key` only collapses whitespace and strips trailing `?.!`. If an `UNCLEAR` item (e.g. `"Visual Design"` or `"Online Payment Options"`) and a `MISSING` item (or two overlapping extracted `UNCLEAR` items) ask about the same decision with slightly different wording, both questions are emitted.

**Prescriptive L1 Reconciliation Architecture:**
1. **Canonical Dimension Inference (`_infer_requirement_dimension`):**
   - Resolve each requirement's dimension using `category_by_id.get(item.id)` first, then deterministic semantic pattern inference over `item.title`, `item.description`, and verified `evidence_items` quotes (normalized across synonyms like spend/budget/cost, launch/release/deadline, payment/billing/checkout, hosting/cloud/server).
   - **Critical Sub-Facet Guardrail:** Keep distinct sub-facets separate so existing `test_completeness.py` contracts never regress:
     - `domain_ownership` != `infrastructure_hosting` (`test_completeness.py:441`)
     - `delivery_tracking` != `delivery_logistics` (`test_completeness.py:663`)
     - `payments` != non-payment `integrations` (`test_completeness.py:796`)
     - `admin_role` != `customer_role` (`test_completeness.py:552`)
2. **Coverage & Redundant-`MISSING` Reconciliation in `completeness.py`:**
   - Expand concrete/semantic coverage patterns (`"online payments"`, `"bank transfer"`, `"wallets"`, written-out timeline numbers `"two weeks"`, `"release date"`, `"spend limit"`, `"self-hosted"` / `"Cloudflare"` / `"Firebase"`, single-role internal tools `"staff only"` / `"internal tool for <role>s only"` / `"without logging in"`).
   - Fix `_payments_covered` sentence deferral check so an unrelated `"maybe ... later"` in another clause of the same sentence does not invalidate an explicit concrete payment clause.
   - In `evaluate_completeness`, prune any Gemini-emitted `MISSING` item (`not id.startswith("req-gap-")`) whose inferred dimension is **already covered** by a verified `CONFIRMED` or `UNCLEAR` item (or concrete evidence in `original_request`), emitting a reconciliation adjustment note if needed or cleanly omitting the false `MISSING` item. (Check: `test_gemini_generated_missing_items_are_not_duplicated` at `test_completeness.py:241` expects Gemini-generated `MISSING` items for *truly missing* dimensions to be kept and NOT duplicated by `req-gap-*`; pruning only happens when the dimension IS already covered by verified evidence!).
3. **Semantic Question Deduplication & Answered-State Suppression in `brief_builder.py`:**
   - Add `_build_question_semantic_key(question_text, target_item, inferred_dimension)`:
     - Suppress a question if `target_item.status == CONFIRMED` (already present) or if another `CONFIRMED` item already satisfies the exact inferred sub-facet.
     - Compute both exact `_normalize_question_key` AND a normalized topic-intent signature (e.g., `(inferred_dimension_or_subfacet, normalized_keyword_stems)`) + token-overlap check (e.g., Jaccard >= 0.65 on content words within the same inferred dimension).
     - When two unresolved items map to the exact same semantic topic (e.g., an extracted `UNCLEAR` payment item without `category` and a duplicate extracted `MISSING` payment item), keep the first/more-specific question, mark the duplicate target in `covered_item_ids`, and do NOT generate a generic fallback question.
     - Keep sub-facets (`domain` vs `hosting`, `admin` vs `customer`, `payments` vs `CRM/ERP integrations`) distinct!

---

### Pattern 4: Designing `conflict_analyzer.py` + Single-Call Gemini Extraction (L3 / Improvement 1)

**Schema Design (`backend/app/schemas/brief.py`):**
```python
class ConflictRelationship(StrEnum):
    CONTRADICTION = "CONTRADICTION"
    CONDITIONAL_OVERLAP = "CONDITIONAL_OVERLAP"
    POSSIBLE_CONFLICT = "POSSIBLE_CONFLICT"

class ConflictResolutionStatus(StrEnum):
    UNRESOLVED = "UNRESOLVED"
    RESOLVED = "RESOLVED"
    NEEDS_REVIEW = "NEEDS_REVIEW"

class ConflictItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conflict_id: str
    title: str
    involved_requirement_ids: list[str] = Field(default_factory=list)
    relationship: ConflictRelationship
    explanation: str
    evidence_items: list[EvidenceItem]
    resolution_status: ConflictResolutionStatus
    linked_question_id: str | None = None
```
- **Invariants on `ConflictItem`:**
  - `conflict_id`, `title`, `explanation` non-blank via `_require_non_blank`.
  - `len(evidence_items) >= 2`, and every `EvidenceItem` must have `verification_status == EvidenceStatus.VERIFIED` with valid `start_offset < end_offset`.
  - In `AnalysisResponse` (`conflicts: list[ConflictItem] = Field(default_factory=list)`):
    - `enforce_cross_references` verifies:
      1. `conflict_id` values are unique.
      2. Every `req_id` in `conflict.involved_requirement_ids` exists in `items_by_id`.
      3. If `conflict.linked_question_id is not None`, it exists in `questions_by_id`.
      4. If `ClarificationQuestion.linked_conflict_id is not None` (`linked_conflict_id: str | None = None` on `ClarificationQuestion`), it exists in `conflicts_by_id`.
- **Breaking-change check on Round 2 tests:**
  - `backend/tests/test_brief_builder.py:214-235` (`test_round3_features_are_absent_from_clarification_and_brief_models`) explicitly asserts `assert "conflicts" not in dumped`!
  - In M1, `conflicts` is an intentional Round 3 M1 addition to `AnalysisResponse` (`ANTIGRAVITY.md:170-175, 463-468`). The planner MUST include updating that specific assertion in `test_brief_builder.py` (e.g., `assert dumped["conflicts"] == []` while keeping `impact_level`, `priority`, and `change_history` absent until M2/M3).

**Single-Call Extraction Schema (`ExtractedAnalysisPayload` in `brief.py` & `_SYSTEM_INSTRUCTION` in `gemini_client.py`):**
- Add `ExtractedConflictEvidenceCandidate` (`source_id: str = "original_request"`, `quote: str`) and `ExtractedConflictCandidate` (`id: str = ""`, `title: str`, `involved_requirement_ids: list[str] = Field(default_factory=list)`, `proposed_relationship: ConflictRelationship`, `explanation: str`, `evidence_passages: list[ExtractedConflictEvidenceCandidate] = Field(default_factory=list)`, `clarification_question: str | None = None`) with `ConfigDict(extra="ignore")`.
- Add `conflicts: list[ExtractedConflictCandidate] = Field(default_factory=list)` to `ExtractedAnalysisPayload`.
- Update `_SYSTEM_INSTRUCTION` in `gemini_client.py` with explicit rules:
  1. Scan both adjacent sentences and distant paragraphs for conflicting or overlapping rules.
  2. Classify `CONTRADICTION` ONLY for genuinely incompatible statements (e.g., `"Shipping is free for all orders"` vs `"Shipping costs ₹50 for orders below ₹2,000"`, or `"no online payments"` vs `"accept UPI"`).
  3. Classify `CONDITIONAL_OVERLAP` for compatible conditional rules, tier overrides, or exceptions where rules interact or precedence may need review (e.g., `"Shipping is free for premium members"` vs `"Shipping costs ₹50 below ₹2,000"` vs `"Large appliances have an additional ₹100 handling charge"`). Do NOT emit conflicts for cleanly disjoint rules (e.g. `>= ₹2,000` vs `< ₹2,000`).
  4. Classify `POSSIBLE_CONFLICT` when interaction is ambiguous.
  5. Never invent resolution rules; never treat `MISSING` information as a contradiction.
  6. Quote each passage verbatim from `<client_request>`.

**Deterministic Verification & Heuristic Safety Net (`conflict_analyzer.py`):**
1. **Quote Verification per Source:** Verify every `evidence_passage` via `verify_quote_in_sources(sources, p.quote, source_id=p.source_id, excluded_spans=used_spans)`. Track `used_spans` per conflict so if two passages repeat an identical short phrase at different locations, they resolve to distinct `(start_offset, end_offset)` spans. If `< 2` passages verify (or any essential opposing passage is absent from its source), reject the candidate conflict and append a warning to `AnalysisResponse.warnings`.
2. **Conditional / Exception Guardrail:** Even if Gemini proposes `CONTRADICTION`, check deterministically if one passage is a scoped conditional/exception (`except`, `unless`, `for premium members`, `for large appliances`, `additional ... handling charge`, `above ₹X`, `below ₹X`, `only for`) while the other is NOT an explicit universal quantifier (`for all orders`, `never`, `no ...`). If so, reclassify to `CONDITIONAL_OVERLAP` (`resolution_status = NEEDS_REVIEW`) with a structured explanation noting that the rules may be compatible exceptions whose interaction needs confirmation.
3. **Deterministic Contradiction & Conditional Detector (Fallback when Gemini emits `conflicts=[]`):**
   - Scan `original_request` clauses + verified non-`MISSING` requirements for:
     - **Exclusion vs. Inclusion contradictions:** e.g. explicit negation of a capability (`"no online payments"`, `"does not require online payments"`, `"no shipping"`, `"local pickup only"`) vs. explicit inclusion of that capability (`"accept UPI"`, `"Razorpay"`, `"nationwide shipping"`).
     - **Universal-Free vs. Conditional-Fee contradiction:** e.g. `"free shipping for all orders"` / `"free delivery on all orders"` vs. `"shipping costs ₹50"` / `"delivery charge"`.
     - **Distant numeric timeline or budget contradictions:** two distinct verified requirements/clauses in the same single-phase scope stating incompatible fixed budgets (`₹50,000` vs `₹2,00,000`) or deadlines (`within 2 weeks` vs `within 3 months`) without phase qualifiers (`Phase 2`, `future`).
     - **Conditional fee/exception overlap detection (Shipping example from `ANTIGRAVITY.md:177-185`):** When a request contains conditional rules/exceptions on the same domain (e.g., `free for premium members` + `₹50 below ₹2,000` + `₹100 handling charge for large appliances`), recognize compatible conditional exceptions (`CONDITIONAL_OVERLAP`, `NEEDS_REVIEW`) if precedence/stacking (e.g. whether premium members still pay appliance handling) is unstated, without mislabeling them `CONTRADICTION`.
4. **Requirement Status & Brief Protection:**
   - Any `CONFIRMED` requirement involved in a `CONTRADICTION` (or unresolved `POSSIBLE_CONFLICT` on a mutually exclusive claim) is downgraded to `UNCLEAR` (`evidence_status=VERIFIED`, `evidence_items` preserved, `evidence_note` explaining the conflict), preventing contradicted claims from entering `ProjectBrief.confirmed_scope` or `DeliverableItem`s!
   - Compatible `CONDITIONAL_OVERLAP` requirements can remain `CONFIRMED` (if each rule itself is concrete) or `UNCLEAR` (if ambiguous), while `ConflictItem` (`NEEDS_REVIEW`) generates a focused clarification question on the ambiguous interaction (linked via `ClarificationQuestion` targeting an `UNCLEAR` requirement, or if all involved conditional rules are `CONFIRMED`, marking the ambiguous interaction requirement `UNCLEAR` so `AnalysisResponse.enforce_cross_references` stays 100% valid!).

---

### Pattern 5: Frontend Multi-Passage Highlighting & `ConflictsPanel.tsx`

1. **`frontend/src/types/brief.ts`:**
   - Add `EvidenceSourceId`, `EvidenceItem`, `ConflictRelationship`, `ConflictResolutionStatus`, `ConflictItem`, `HighlightTarget`.
   - Extend `RequirementItem` with `evidence_items?: EvidenceItem[];` (optional in TS for backward compatibility with `export.test.mjs:21-58` and any R2 payload).
   - Extend `ClarificationQuestion` with `linked_conflict_id?: string | null;`.
   - Extend `AnalysisResponse` with `conflicts?: ConflictItem[];`.
2. **`frontend/src/lib/api.ts`:**
   - Add `isEvidenceItem`, `isConflictItem`; update `isRequirementItem`, `isClarificationQuestion`, `isAnalysisResponse` so missing `evidence_items`/`conflicts`/`linked_conflict_id` pass (defaulting to `[]`/`null` during normalization) while malformed present arrays are rejected!
3. **`frontend/src/components/OriginalRequestPanel.tsx`:**
   - Accept `highlightedEvidence: HighlightTarget | null` instead of `highlightedQuote: string | null`.
   - Render exact span via **codepoint-safe** `Array.from(text)`:
     ```ts
     const chars = Array.from(text);
     // Verify bounds and slice parity before falling back to indexOf
     ```
     This solves both repeated-phrase ambiguity and Python-vs-JS surrogate-pair offset drift!
4. **`frontend/src/components/RequirementCard.tsx`:**
   - Render `item.evidence_items` (falling back to `[ { source_id: "original_request", quote: item.evidence_quote, ... } ]` if `evidence_items` is empty and `evidence_quote` is non-null).
   - Show source badge (`"Original request"` / `"Latest clarification"`), quote blockquote, and per-passage `"Highlight in source"` button.
5. **`frontend/src/components/ConflictsPanel.tsx` (New):**
   - Renders `conflicts` with accessible semantic cards, clear badge differentiation (`Contradiction` vs `Conditional overlap` vs `Possible conflict`), resolution status (`Unresolved`, `Needs review`, `Resolved`), structured explanation, verified evidence passages with `"Highlight in source"` buttons, jump links to involved requirements (`onSelectRequirement`), and jump links to `linked_question_id` (`#question-${id}`).

### Anti-Patterns to Avoid
- **Inventing synthetic offsets (`0..len`):** Never fabricate `start_offset`/`end_offset` on legacy `RequirementItem` objects constructed without source verification.
- **Cross-source quote fallback:** Never verify a quote tagged `latest_clarification_response` against `original_request` (or vice versa).
- **Marking `MISSING` items as conflicts:** Missing information is a completeness gap, never a `ConflictItem` (`ANTIGRAVITY.md:167`).
- **Second mandatory LLM call in `/api/analyze`:** Never add a separate Gemini network call for conflicts; keep extraction in one structured call to preserve `call_count == 1`, latency, and free-tier quotas.
- **Over-broad semantic question merging:** Never merge distinct sub-facets (`domain_ownership` vs `infrastructure_hosting`, `delivery_tracking` vs `delivery_logistics`, `payments` vs `integrations`, `admin_role` vs `customer_role`).

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
| :--- | :--- | :--- | :--- |
| Unicode/whitespace span mapping | New regex or string `.find()` offset tracker | Existing `_normalize_with_spans` in `evidence_verifier.py:133-167` | Already handles grapheme combining marks, NFKC ligatures, `_IGNORED_CHARS`, `_PUNCTUATION_MAP`, and whitespace collapsing with exact `(orig_start, orig_end)` spans. |
| Untrusted JSON validation | Manual `dict.get()` parsing in services | Pydantic v2 `ConfigDict(extra="ignore")` on `Extracted*` and `extra="forbid"` on public schemas | Existing pattern (`brief.py`) enforces structural invariants and prevents prompt-injected extra fields. |
| AI error mapping & model fallback | Separate Gemini wrapper for conflicts | Existing `GeminiRequirementExtractor` + `_build_generation_config` (`gemini_client.py`) | Reuses `ModelCooldownRegistry`, bounded retries, `ThinkingLevel.LOW`, and secret redaction. |
| Client-side DOM test framework | Installing Jest/Vitest/jsdom in M1 | Node built-in `node --experimental-strip-types --test` for `.lib/*.test.mjs` | Zero new dependency bloat; matches `TESTING.md:20-34`. |

---

## Common Pitfalls

### Pitfall 1: UTF-16 vs. Python Codepoint Offset Drift in `OriginalRequestPanel.tsx`
**What goes wrong:** Python `original_request[orig_start:orig_end]` counts Unicode code points, whereas JavaScript `text.slice(start, end)` counts UTF-16 code units. Any astral character (emoji like `🚀`, mathematical symbol) before a quote shifts `text.slice()` by +1 per astral character, highlighting the wrong characters.
**Why it happens:** JS UTF-16 surrogate pairs have `.length === 2` while Python `len()` counts `1`.
**How to avoid:** Use `Array.from(text)` in `OriginalRequestPanel.tsx` when `startOffset !== null && endOffset !== null`, and double-check that the sliced string matches `quote` before highlighting (falling back to `text.indexOf(quote)` only on mismatch).
**Warning signs:** Highlighted `<mark>` shifts right by 1–2 characters on inputs containing emojis.

### Pitfall 2: Breaking `test_round3_features_are_absent_from_clarification_and_brief_models`
**What goes wrong:** `backend/tests/test_brief_builder.py:233` explicitly asserts `assert "conflicts" not in dumped` on `AnalysisResponse.model_dump()`.
**Why it happens:** That test was authored as a Round 2 scope guard before M1.
**How to avoid:** Plan explicitly to update `test_brief_builder.py:214-235` in M1 to assert `dumped["conflicts"] == []` (when no conflicts exist) while preserving `assert "impact_level" not in ClarificationQuestion.model_fields`, `assert "priority" not in ClarificationQuestion.model_fields`, and `assert "change_history" not in dumped`.

### Pitfall 3: Cross-Reference Validation Failure on Conflict-Linked Questions
**What goes wrong:** `AnalysisResponse.enforce_cross_references()` (`brief.py:247-257`) raises `ValidationError` if a `ClarificationQuestion.target_item_id` references a `CONFIRMED` requirement or non-existent ID.
**Why it happens:** A conflict between two `CONFIRMED` requirements (e.g., `"Free shipping for all orders"` vs `"₹50 below ₹2,000"`) or between two conditional rules might try to attach a `ClarificationQuestion` to a `CONFIRMED` item.
**How to avoid:** In `conflict_analyzer.py`, downgrade contradicted `CONFIRMED` items to `UNCLEAR` (preserving `VERIFIED` evidence and adding an `evidence_note`) BEFORE `build_clarification_questions()` runs, OR ensure any conflict requiring clarification has an `UNCLEAR` target requirement (or synthetic `UNCLEAR` conflict-resolution requirement with verified evidence from the conflict).

### Pitfall 4: False `CONTRADICTION` on Compatible Conditional Rules
**What goes wrong:** Flagging `"Shipping is free for premium members"` alongside `"Shipping costs ₹50 for orders below ₹2,000"` and `"Large appliances have an additional ₹100 handling charge"` as `CONTRADICTION` instead of `CONDITIONAL_OVERLAP` / compatible rules.
**Why it happens:** Naive rule matching sees `"free"` vs `"₹50"` / `"₹100"` without checking scoping qualifiers (`for premium members`, `for orders below ₹2,000`, `for large appliances`).
**How to avoid:** Check scope/condition modifiers explicitly in both Gemini prompt and `conflict_analyzer.py`; distinguish universal rules (`for all orders`) from scoped tiers/exceptions.

### Pitfall 5: Over-Pruning Distinct Completeness Sub-Facets During L1 Reconciliation
**What goes wrong:** Collapsing `"I already own a domain name"` into `infrastructure_hosting` coverage, or collapsing `"Razorpay"` into `integrations` coverage, or collapsing `"order tracking"` into `delivery_fulfillment` coverage.
**Why it happens:** Broad semantic matching treats any keyword in a dimension as full coverage of that dimension.
**How to avoid:** Preserve the exact sub-facet distinctions verified by `test_completeness.py` (`domain` != `hosting`, `payment gateway` != `CRM/ERP integration`, `delivery tracking` != `delivery zones/fees/partner`, `admin panel` != `customer accounts`).

### Pitfall 6: Forgetting `evidence_items` in `ReclassificationRequest` and `verify_reclassification`
**What goes wrong:** `ReclassificationRequest.apply()` (`brief.py:155-176`) and `verify_reclassification()` (`evidence_verifier.py:581-627`) construct new `RequirementItem(...)` instances with explicit field lists — dropping `evidence_items` if not updated!
**How to avoid:** Update both methods in lockstep with `RequirementItem` and add regression tests in `test_schemas.py` and `test_evidence_verifier.py`.

---

## Code Examples

### Verified Existing Span Calculation (`backend/app/services/evidence_verifier.py:211-218`)
```python
# Source: backend/app/services/evidence_verifier.py:211-218
if _has_word_boundaries(norm_source, pos, norm_quote):
    orig_start = source_spans[pos][0]
    orig_end = source_spans[pos + len(norm_quote) - 1][1]
    exact_slice = original_request[orig_start:orig_end]
    return QuoteVerificationResult(
        is_verified=True,
        matched_quote=exact_slice,
    )
```
Extending this loop to collect all `(orig_start, orig_end, exact_slice)` tuples and return `start_offset=orig_start, end_offset=orig_end, source_id=source_id` preserves exact normalization and boundary logic.

### Verified Existing `RequirementItem` Validator (`backend/app/schemas/brief.py:102-132`)
```python
# Source: backend/app/schemas/brief.py:102-118
@model_validator(mode="after")
def enforce_evidence_invariants(self) -> "RequirementItem":
    if self.status == RequirementStatus.CONFIRMED:
        if self.evidence_status != EvidenceStatus.VERIFIED or not self.evidence_quote:
            raise ValueError(
                "Confirmed requirements must have verified supporting evidence from the original request."
            )
    elif self.status == RequirementStatus.UNCLEAR:
        ...
        if self.evidence_status == EvidenceStatus.UNSUPPORTED and self.evidence_quote is not None:
            raise ValueError(
                "Unsupported evidence quotations must be removed rather than attached as evidence."
            )
```
Syncing `evidence_items` with `evidence_quote` / `evidence_status` inside this validator ensures both legacy callers (passing only `evidence_quote`) and M1 callers (passing `evidence_items`) satisfy all invariants.

---

## State of the Art

| Old Approach (Round 2) | Current Approach (Round 3 M1) | When Changed | Impact |
| :--- | :--- | :--- | :--- |
| Single `evidence_quote: str \| None` per requirement without source ID or offsets | Multi-passage `evidence_items: list[EvidenceItem]` with `source_id`, `start_offset`, `end_offset`, `verification_status` + synced `evidence_quote` | Phase 1 (M1) | Enables multi-passage support, exact highlighting on repeated phrases, and M3 cross-source traceability. |
| Zero conflict detection (`conflicts` absent) | `conflict_analyzer.py` + `ConflictItem` (`CONTRADICTION`, `CONDITIONAL_OVERLAP`, `POSSIBLE_CONFLICT`, `resolution_status`, `linked_question_id`) | Phase 1 (M1) | Detects adjacent/distant contradictions and distinguishes compatible conditional overrides without inventing rules. |
| Regex-only `completeness.py` coverage + exact-string question dedup | Semantic dimension reconciliation + covered `MISSING` pruning + topic-aware question dedup | Phase 1 (M1) | Eliminates L1 false `MISSING` gaps and duplicate/already-answered clarification questions. |
| `text.indexOf(quote)` highlighting in `OriginalRequestPanel.tsx` | Codepoint-safe (`Array.from`) offset highlighting via `HighlightTarget` | Phase 1 (M1) | Fixes first-occurrence bug on repeated identical phrases. |

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
| :--- | :--- | :--- | :--- |
| A1 | `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite` handle nested `EvidencePassage` / `ExtractedConflictCandidate` arrays inside `response_schema=ExtractedAnalysisPayload` cleanly within the 45s timeout | Pattern 4 (Single-Call Extraction) | If Gemini structured output rejects deeper nesting or degrades accuracy, keep `ExtractedConflictCandidate` flat (string quotes + source_id string) and rely more on deterministic rules; verify against live API in M4/M5. |

---

## Open Questions (RESOLVED)

1. **Visibility of cleanly compatible conditional rules in `ConflictsPanel.tsx`**
   - *What we know:* `ANTIGRAVITY.md:187-191` states: "Compatible conditions are not automatically flagged as direct contradictions" and `ANTIGRAVITY.md:177-185` gives the shipping example (general free shipping vs ₹50 under ₹2,000 vs premium members vs ₹100 appliance handling), expecting potential conflict between universal free-shipping and under-₹2,000, while recognizing premium membership and appliance handling may be separate conditions with a focused question if interaction remains ambiguous.
   - *Resolution (adopted in `01-03-PLAN.md`):* Emit `conflicts = []` for cleanly disjoint/unambiguous complementary rules (`no-conflict` test case), and emit `CONDITIONAL_OVERLAP` (`NEEDS_REVIEW`) when overlapping exceptions have unstated interaction/precedence (e.g., premium free shipping + large appliance ₹100 handling charge).

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
| :--- | :--- | :--- | :--- | :--- |
| Python (`backend\.venv\Scripts\python.exe`) | Backend tests & FastAPI server | ✓ | `3.12.10` | — |
| Node.js / npm | Frontend lint, `tsc`, `node:test`, Next.js build | ✓ | Node `v24.16.0` / npm `11.13.0` | — |
| Windows socket permissions (`BypassSandbox: true`) | Starlette `TestClient` / `anyio` `socketpair` in `test_analyze_api.py` & `test_health.py` | Conditional | — | Run pure unit tests (`test_schemas.py`, `test_evidence_verifier.py`, `test_conflict_analyzer.py`, `test_completeness.py`, `test_brief_builder.py`) in standard sandbox; use `BypassSandbox: true` for `TestClient` suite (`ROUND3_BASELINE.md:228-230`). |
| Outbound HTTPS (`fonts.googleapis.com`) | `npm run build` (`next/font/google` in `layout.tsx`) | Conditional | — | Use `npm run lint`, `npx tsc --noEmit`, and `node --experimental-strip-types --test` offline; run `npm run build` with `BypassSandbox: true` (`ROUND3_BASELINE.md:235-236`). |

---

## Validation Architecture

### Test Framework
| Property | Value |
| :--- | :--- |
| Backend Framework | `pytest` (`>=8.3.0,<9.0.0`, `backend/pyproject.toml`) |
| Frontend Framework | `node --experimental-strip-types --test` (`node:test`, `node:assert/strict`) + ESLint + `tsc --noEmit` |
| Config file | `backend/pyproject.toml` (`testpaths = ["tests"]`, `pythonpath = ["."]`, `addopts = "-v"`); `frontend/tsconfig.json` |
| Quick run command (Backend unit) | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_evidence_verifier.py tests/test_conflict_analyzer.py tests/test_brief_builder.py tests/test_completeness.py -v` |
| Full suite command (Backend, `BypassSandbox: true`) | `cd backend; .\.venv\Scripts\python.exe -m pytest -v` |
| Quick run command (Frontend) | `cd frontend; npm run lint; npx tsc --noEmit; node --experimental-strip-types --test src/lib/*.test.mjs` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
| :--- | :--- | :--- | :--- | :--- |
| **R2-01..03** | All 158 existing Round 2 tests pass (with updated `test_brief_builder.py:214` `conflicts` check) | unit + integration | `cd backend; .\.venv\Scripts\python.exe -m pytest -v` | ✅ Existing (`8` files) |
| **I1-01 / I1-02** | Multi-passage `EvidenceItem`, exact `(start_offset, end_offset)`, `source_id` isolation, absent quote rejection, repeated phrase disambiguation | unit | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_schemas.py tests/test_evidence_verifier.py -v` | ✅ Extend existing |
| **L3 / I1-03..05** | Direct adjacent, distant long-request, compatible conditional, exception/override, ambiguous interaction, no-conflict, unverifiable quote, missing-not-conflict, brief protection | unit + API | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_conflict_analyzer.py tests/test_analyze_api.py -v` | ❌ Wave 0 (`test_conflict_analyzer.py`) |
| **L1** | Semantic coverage (budget/timeline/payments/single-role), pruning covered Gemini `MISSING` items, duplicate question suppression, vague->`UNCLEAR`, absent->`MISSING` | unit + API | `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_completeness.py tests/test_brief_builder.py -v` | ✅ Extend existing |
| **I1-05 (FE)** | Runtime guards for `evidence_items` / `conflicts` (`api.ts`), offset codepoint slicing helper | unit | `cd frontend; node --experimental-strip-types --test src/lib/api.test.mjs src/lib/export.test.mjs` | ❌ Wave 0 (`api.test.mjs`) |

### Sampling Rate
- **Per task commit:** Quick unit command (backend unit tests without `TestClient` + frontend `lint`, `tsc --noEmit`, `node --test`).
- **Per wave merge:** Full backend `pytest -v` (`BypassSandbox: true`) + frontend `npm run lint`, `npx tsc --noEmit`, `node --test`, `npm run build` (`BypassSandbox: true`).
- **Phase gate:** All L1, L3, Improvement 1, and Round 2 regression tests green before moving to M2.

### Wave 0 Gaps
- [ ] `backend/tests/test_conflict_analyzer.py` — covers direct, distant, conditional, exception, ambiguous, no-conflict, unverifiable quote, repeated phrase span disambiguation, and missing-is-not-conflict rules.
- [ ] `frontend/src/lib/api.test.mjs` — covers `isAnalysisResponse` runtime guards with M1 `evidence_items` / `conflicts` and backward-compatible R2 payloads, plus codepoint-safe highlight offset helper tests.

---

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
| :--- | :--- | :--- |
| V2 Authentication | no | Explicitly out of scope (`AGENTS.md` §10, `.planning/config.json`) |
| V3 Session Management | no | Stateless MVP / browser-local workspace only |
| V4 Access Control | no | Single-user stateless workspace |
| V5 Input Validation | yes | Pydantic `AnalysisRequest` (`brief.py:35-72`), `extra="forbid"` on API contracts, `extra="ignore"` on untrusted Gemini JSON (`ExtractedAnalysisPayload`), deterministic Python verification of every quote/offset |
| V6 Cryptography | no | No custom crypto; server-side `SecretStr` for `GEMINI_API_KEY` |

### Known Threat Patterns for BriefReady M1

| Pattern | STRIDE | Standard Mitigation |
| :--- | :--- | :--- |
| Prompt injection via `<client_request>` causing fabricated requirements or fake conflicts | Tampering | `<client_request>` delimiters + `AutomaticFunctionCallingConfig(disable=True)` (`gemini_client.py:326`) + deterministic Python `verify_quote_in_sources` rejecting any quote absent from its named source (`conflict_analyzer.py`, `evidence_verifier.py`). |
| XSS / DOM injection when rendering conflict explanations or highlighted quotes | Tampering | Plain React text nodes and `<mark>` slices in `OriginalRequestPanel.tsx` / `ConflictsPanel.tsx` (never `dangerouslySetInnerHTML`). |
| Secret or client-PII leakage in verification warnings / logs | Information Disclosure | Keep `SecretStr` scrubbing (`_sanitize_provider_text`) and log only counts/IDs (`request_id`, `conflict_count`), never raw client text. |

---

## Sources

### Primary (Verified In-Repo Sources)
- `c:\BriefReady\ANTIGRAVITY.md` (lines 65–194, 400–471, 529–547) — L1, L3, Improvement 1 specification, Evidence integrity rules, M1 exit gate, Section 8 mandatory test matrix.
- `c:\BriefReady\ROUND3_BASELINE.md` (lines 123–340) — M0 baseline audit, test counts (`158 passed`), and file-by-file M1 plan.
- `c:\BriefReady\.planning\REQUIREMENTS.md` & `c:\BriefReady\.planning\ROADMAP.md` — Milestone 1 requirements (`R2-01..03`, `L1`, `L3`, `I1-01..05`).
- `c:\BriefReady\backend\app\schemas\brief.py` (lines 12–333) — `RequirementStatus`, `EvidenceStatus`, `RequirementItem`, `ReclassificationRequest`, `ClarificationQuestion`, `AnalysisResponse`, `ExtractedAnalysisPayload`.
- `c:\BriefReady\backend\app\services\evidence_verifier.py` (lines 114–627) — `_normalize_with_spans`, `_has_word_boundaries`, `verify_quote`, `verify_requirements`, `verify_reclassification`.
- `c:\BriefReady\backend\app\services\completeness.py` (lines 137–1570) — `COMPLETENESS_DIMENSIONS`, coverage predicates, `_should_prune_inapplicable_missing`, `evaluate_completeness`.
- `c:\BriefReady\backend\app\services\brief_builder.py` (lines 206–530) — `_normalize_question_key`, `build_clarification_questions`, `is_deliverable_eligible`, `build_project_brief`, `build_analysis_response`.
- `c:\BriefReady\backend\app\services\analyzer.py` (lines 44–102) & `gemini_client.py` (lines 30–58, 319–330) — Single-call pipeline and `_SYSTEM_INSTRUCTION`.
- `c:\BriefReady\backend\tests\test_brief_builder.py` (lines 214–235), `test_schemas.py` (lines 44–279), `test_evidence_verifier.py` (lines 14–428), `test_analyze_api.py` (lines 50–423), `test_completeness.py` (lines 39–1364).
- `c:\BriefReady\frontend\src\types\brief.ts`, `frontend\src\lib\api.ts`, `frontend\src\components\OriginalRequestPanel.tsx`, `RequirementCard.tsx`, `RequirementsBoard.tsx`, `ClarificationQuestionsPanel.tsx`, `BriefReadyWorkspace.tsx`.

---

## Metadata

**Confidence breakdown:**
- Standard stack & existing contracts: HIGH — verified directly against `requirements.txt`, `package.json`, schemas, and test files.
- Architecture & L1/L3 implementation design: HIGH — all root causes, line references, and backward-compatibility constraints observed in source code.
- Pitfalls & edge cases: HIGH — derived directly from existing test assertions (`test_brief_builder.py:214`, `test_completeness.py`, `test_analyze_api.py:101`) and string/Unicode offset mechanics.

**Research date:** 2026-12-10
**Valid until:** 2027-01-10 (30 days; stable internal domain and locked Round 2/3 specs)
