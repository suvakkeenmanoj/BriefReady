---
phase: 01-evidence-intelligence-reconciliation
plan: 05-D
type: execute
wave: 4
depends_on:
  - "01-05-WAVE-A"
  - "01-05-WAVE-B"
  - "01-05-WAVE-C"
files_modified:
  - backend/app/services/brief_builder.py
  - backend/tests/test_brief_builder.py
autonomous: true
requirements:
  - L1
  - L3
  - R2-01
  - R2-02
  - R2-03
  - I1-04
  - I1-05
must_haves:
  truths:
    - "Targets assigned in target_to_conflict are reserved for conflict-specific questions in the candidate loop, and Loop 2 prioritizes conflict_questions then deterministic conflict_by_id fallback ahead of generic suggested_questions, so ordinary candidates or non-conflict suggestions never displace the conflict resolution prompt; non-conflict candidates keep full eligibility."
    - "Semantic question deduplication groups by normalized sub-decision topics (e.g., hosting_provider vs deployment_ownership vs cicd_dns_ssl; payment_methods vs refunds vs tax_invoicing vs billing_cadence vs currency; delivery_zones vs delivery_charges vs courier_method vs special_handling; support_sla vs content_ownership) using full inflection normalization in _TOKEN_STEM_MAP and explicit single-topic provider-alias sets, never conflates distinct sub-decisions or unmerged cicd_dns_ssl topics, and recovers distinct completeness suggestions via 'if target_item.id not in suggestions' when a paraphrased AI candidate duplicates another question."
    - "Confirmed subfacet suppression evaluates decision-level resolution cleanly even when UNSUPPORTED or disjoint-subdecision UNCLEAR items coexist in requirements, preserves distinct MISSING/UNSUPPORTED sub-decisions (refunds, unconfirmed providers like Stripe vs confirmed UPI, CI/CD ownership vs Railway, courier partners vs zones+charges, pricing structure/milestones/granular RBAC when unconfirmed) and conflict targets, and suppresses duplicate confirmed decisions ('Total Budget', duplicate 'UPI'/'Payment Methods')."
    - "Out-of-current-scope exclusions (OUT_OF_CURRENT_SCOPE_RE) apply only to the capability named or anaphorically referenced (splitting ', and it is...' cleanly and ignoring wrapper verbs, generic action nouns, and trailing contextual phrases) while retaining unrelated deliverables such as 'Include spreadsheet export' when 'PDF export is not part of the current scope' is present."
    - "test_brief_builder.py:1002-1081 includes a competing ordinary candidate, verifies exact conflict prompt text, and uses a confirmed subfacet with a suppressed non-conflict sibling control to directly exercise brief_builder.py:464."
  artifacts:
    - path: "backend/app/services/brief_builder.py"
      provides: "Sub-decision semantic deduplication + fallback recovery, conflict target reservation in candidate loop, decision-level confirmed-state suppression reusing completeness.py without modifying it, and capability-scoped out-of-current-scope filtering"
      contains: "_has_applicable_scope_exclusion"
    - path: "backend/tests/test_brief_builder.py"
      provides: "Updated linked-question competing-candidate test (Nitpick 1078-1081) plus regression tests for PR #1 Majors #1-#4, hosting/payment/delivery distinct sub-decision preservation, and Wave B->D confirmed-subfacet handoff"
      contains: "test_conflict_target_reservation_preserves_conflict_prompt_over_ordinary_candidate"
  key_links:
    - from: "backend/app/services/brief_builder.py"
      to: "backend/app/services/completeness.py"
      via: "Reuses _confirmed_evidence_answers_missing_decision() and infer_requirement_dimension() read-only without modifying completeness.py"
      pattern: "_confirmed_evidence_answers_missing_decision"
    - from: "backend/app/services/brief_builder.py"
      to: "backend/app/services/analyzer.py"
      via: "Preserves build_clarification_questions() and build_project_brief() signatures and Return contracts for analyzer.py and Round 2 callers"
      pattern: "build_clarification_questions"
---

<objective>
Plan Wave D hardening across `backend/app/services/brief_builder.py` and `backend/tests/test_brief_builder.py` to resolve PR #1 CodeRabbit Majors `#1`–`#4`, close Nitpick `test_brief_builder.py:1078-1081`, and fulfill the Wave B cross-wave handoff in `01-05-WAVE-B-SUMMARY.md` — while preserving Waves A, B, and C, `completeness.py`, `evidence_verifier.py`, `conflict_analyzer.py`, `gemini_client.py`, `analyzer.py`, `schemas/brief.py`, frontend files, and Round 2 API contracts untouched.
</objective>

<execution_context>
@ANTIGRAVITY.md
@.planning/STATE.md
@.planning/phases/01-evidence-intelligence-reconciliation/01-05-PLAN.md
@.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-A-SUMMARY.md
@.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-B-SUMMARY.md
@.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-C-SUMMARY.md
@backend/app/services/brief_builder.py
@backend/app/services/completeness.py
@backend/app/services/evidence_verifier.py
@backend/tests/test_brief_builder.py
</execution_context>

<context>
Waves A (`evidence_verifier.py`), B (`completeness.py`), and C (`conflict_analyzer.py`, `gemini_client.py`) are complete and verified (`209 passed`).
During Wave D:
- Modify ONLY `backend/app/services/brief_builder.py` and `backend/tests/test_brief_builder.py` (plus GSD tracking docs after verification).
- Do NOT modify `schemas/brief.py`, `evidence_verifier.py`, `completeness.py`, `conflict_analyzer.py`, `gemini_client.py`, `analyzer.py`, or frontend files.
- Preserve exact public signatures (`build_clarification_questions(...)`, `reconcile_conflict_questions(...)`, `is_deliverable_eligible(...)`, `build_deliverables(...)`, `build_project_brief(...)`, `build_analysis_response(...)`) so `analyzer.py` and Round 2 callers remain 100% compatible.
</context>

<tasks>

<task type="auto">
  <name>Task D1: Reserve conflict targets against ordinary candidates in build_clarification_questions (Major #3)</name>
  <files>backend/app/services/brief_builder.py</files>
  <action>
    1. In `build_clarification_questions()` (`brief_builder.py:479-545`), update BOTH the ordinary `candidates` loop (`L500`) and Loop 2 prompt resolution (`L479-482, L564-570`):
       - **Candidate-loop reservation (`L500`):** When `is_conflict_target` (`target_item.id in target_to_conflict`) is `True`, **skip emitting the ordinary candidate (`continue`)** without adding `target_item.id` to `covered_item_ids`, `seen_question_keys`, or `seen_topic_tokens`. Targets mapped in `target_to_conflict` belong strictly to conflict resolution in Loop 2, so ordinary candidates targeting `target_item_id` (such as `"Which destinations qualify for free shipping?"`) cannot hijack `linked_conflict_id` or mark `covered_item_ids`.
       - **Loop 2 conflict-prompt precedence (`L479-482, L564-570`):** Keep `conflict_questions_map = dict(conflict_questions or {})` separate from `suggested_questions_map = dict(suggested_questions or {})` instead of relying on merged dictionary order before `L566`:
         - If `linked_conflict_id` and `item.id in conflict_questions_map`: use `conflict_questions_map[item.id]`.
         - Else if `linked_conflict_id` and `linked_conflict_id in conflict_by_id`: emit deterministic conflict fallback (`L567-569`).
         - Else if `item.id in suggested_questions_map`: use `suggested_questions_map[item.id]`.
         - Else fall through to standard `UNCLEAR`/`MISSING` fallback (`L570-575`).
         (This ensures a direct caller passing `suggested_questions` for `item.id` alongside `conflicts` with `conflict_questions=None` still gets the conflict resolution prompt rather than a generic completeness prompt!)
       - Preserve existing behavior cleanly for non-conflict targets (`is_conflict_target == False`) and keep `warnings == []` expectations intact when ordinary candidates overlap an active conflict target.
  </action>
  <verify>Verify with competing ordinary candidates targeting a conflict requirement that the emitted question has `linked_conflict_id == conflict.conflict_id`, uses the conflict-specific prompt (from `conflict_questions` or deterministic fallback), and ordinary candidates on non-conflict targets emit normally.</verify>
  <done>Conflict-assigned requirement IDs are strictly reserved for conflict-specific clarification questions.</done>
</task>

<task type="auto">
  <name>Task D2: Fix semantic question deduplication for distinct hosting/payment/delivery sub-decisions and fallback recovery (Major #1)</name>
  <files>backend/app/services/brief_builder.py</files>
  <action>
    1. **Add complete stem normalization and sub-decision topic awareness (`brief_builder.py:282-372`):**
       - Expand `_TOKEN_STEM_MAP` cleanly for all plurals, verb forms, and nouns used in decision matching:
         - Hosting/Ops: `own`/`owns`/`ownership`/`owner` -> `"owner"`, `handles`/`handling`/`handle` -> `"handle"`, `manage`/`manages`/`managing` -> `"manage"`, `deployments`/`deployed`/`deploying` -> `"deployment"`, `hosted` -> `"host"`, `domains` -> `"domain"`, `certificates` -> `"certificate"`, `pipelines` -> `"pipeline"`.
         - Payments: `invoicing`/`invoices` -> `"invoice"`, `receipts` -> `"receipt"`, `refunds`/`refunded`/`refunding` -> `"refund"`, `cancellations` -> `"cancellation"`, `subscriptions` -> `"subscription"`, `plans` -> `"plan"`, `tiers` -> `"tier"`, `currencies` -> `"currency"`, `cards` -> `"card"`, `wallets` -> `"wallet"`.
         - Delivery: `destinations` -> `"destination"`, `regions` -> `"region"`, `areas` -> `"area"`, `locations` -> `"location"`, `rates` -> `"rate"`, `thresholds` -> `"threshold"`, `partners` -> `"partner"`, `couriers` -> `"courier"`, `carriers` -> `"carrier"`, `riders` -> `"rider"`, `shipping` -> `"shipping"`, `fulfilment`/`fulfillment` -> `"fulfillment"`.
       - Define explicit `_SUBFACET_DECISION_TOPICS: dict[str, dict[str, frozenset[str]]]` partitioning multi-decision subfacets:
         - `"infrastructure_hosting"`: `"hosting_provider"` (`host`, `cloud`, `server`, `platform`, `environment`, `provider`, `aws`, `gcp`, `azure`, `vercel`, `render`, plus `"deployment"` ONLY when no ownership/CI/DNS/SSL token applies), `"deployment_ownership"` (`owner`, `manage`, `handle`, `responsibility`, `responsible`), `"cicd_dns_ssl"` (`ci`, `cd`, `pipeline`, `dns`, `ssl`, `certificate`, `domain`).
         - `"payments"`: `"payment_methods"` (`payment`, `gateway`, `method`, `checkout`, `provider`, `upi`, `stripe`, `razorpay`, `paypal`, `cod`, `card`, `wallet`), `"refunds"` (`refund`, `cancellation`, `chargeback`, `dispute`), `"tax_invoicing"` (`tax`, `gst`, `vat`, `invoice`, `receipt`), `"billing_cadence"` (`billing`, `cadence`, `cycle`, `subscription`, `monthly`, `annual`, `tier`, `plan`), `"currency"` (`currency`, `inr`, `usd`, `eur`).
         - `"delivery_fulfillment"`: `"delivery_zones"` (`zone`, `region`, `area`, `coverage`, `destination`, `location`, `radius`, `local`, `nationwide`, `international`), `"delivery_charges"` (`fee`, `charge`, `cost`, `rate`, `threshold`, `free`, `price`), `"courier_method"` (`courier`, `partner`, `carrier`, `rider`, `fleet`, `dispatch`, `pickup`, `fulfillment`, plus generic `shipping`/`delivery` ONLY when none of `delivery_zones`/`delivery_charges`/`special_handling` matched), `"special_handling"` (`perishable`, `handling`, `cold`, `fragile`).
         - `"maintenance_support"`: `"support_sla"` (`sla`, `support`, `maintenance`, `retainer`, `bug`, `backup`, `uptime`), `"content_ownership"` (`owner`, `content`, `data`, `update`, `manage`).
         - `"budget"`: `"budget_amount"` (`budget`, `cost`, `spend`, `cap`, `funding`, `price`), `"pricing_structure"` (`retainer`, `milestone`, `installment`, `schedule`).
         - `"timeline_constraints"`: `"launch_date"` (`launch`, `release`, `deadline`, `timeline`, `date`), `"milestones"` (`milestone`, `phase`, `schedule`, `cadence`).
       - Define explicit `_SINGLE_TOPIC_INTENT_ALIASES: dict[tuple[str, str], frozenset[str]]` strictly for synonymous single-topic paraphrases (without merging `cicd_dns_ssl`, `deployment_ownership`, `refunds`, etc.):
         - `("infrastructure_hosting", "hosting_provider")`: `{"host", "cloud", "server", "platform", "environment", "provider", "aws", "gcp", "azure", "vercel", "render", "deployment"}`
         - `("payments", "payment_methods")`: `{"payment", "gateway", "method", "checkout", "provider", "upi", "stripe", "razorpay", "paypal", "cod", "card", "wallet"}`
         - `("budget", "budget_amount")`: `{"budget", "cost", "price", "spend", "funding", "cap"}`
         - `("timeline_constraints", "launch_date")`: `{"timeline", "deadline", "launch", "release", "date", "schedule"}`
         - `("maintenance_support", "support_sla")`: `{"maintenance", "support", "sla", "retainer", "bug", "backup", "uptime"}`
         - `("acceptance_criteria", "acceptance_criteria")`: `{"acceptance", "sign", "done", "criteria", "uat", "metric"}`
       - Add `_question_decision_topics(subfacet: str, tokens: frozenset[str]) -> set[str]`. (Note for `"Where should deployment run?"`, no ownership token matches so `"deployment"` resolves to `"hosting_provider"` cleanly; for `"Who owns deployment?"` / `"Who handles deployment?"`, `"owner"`/`"handle"` resolves cleanly to `{"deployment_ownership"}`!)
    2. **Refine `_is_semantically_duplicate_question()` (`L346-372`, Major `#1` at `L369-370`):**
       - Remove the blanket subfacet-wide match (`if has_intent and intent_group and (prev & intent_group): return True`).
       - Extract `cur_topics = _question_decision_topics(subfacet, tokens)` and `prev_topics = _question_decision_topics(subfacet, prev)`:
         - If both `cur_topics` and `prev_topics` are non-empty and `cur_topics != prev_topics`: **continue (NOT a duplicate!)** even if generic nouns yield lexical overlap `>= 0.5`.
         - Return `True` when `(jaccard >= 0.5 or overlap >= 0.5)` AND topic scopes don't conflict (`not cur_topics or not prev_topics or cur_topics == prev_topics`).
         - Otherwise, return `True` ONLY when `len(cur_topics) == 1` and `cur_topics == prev_topics` and `(single_topic := next(iter(cur_topics)))` has an explicit `_SINGLE_TOPIC_INTENT_ALIASES.get((subfacet, single_topic))` intersecting BOTH `tokens` and `prev` (allowing synonymous `"Where should we host?"` vs `"Which cloud server?"` deduplication while keeping `"Where should we host?"`, `"Who owns deployment?"`, and `"Do we need CI/CD or SSL?"` strictly distinct!).
    3. **Fix candidate-loop fallback suppression (`L519-526`):**
       - Align `L525` inside `_is_semantically_duplicate_question` suppression with `L515`: use `if target_item.id not in suggestions: covered_item_ids.add(target_item.id)` before `continue` (note `suggestions` for non-conflict items resolves to `suggested_questions_map`), so a paraphrased duplicate AI candidate on `target_item` does NOT silence a distinct completeness suggestion in `suggestions[target_item.id]` during Loop 2 (`L564`), while genuinely duplicate fallback prompts are still suppressed at `L578-588`.
  </action>
  <verify>Verify distinct questions on `"Where should we host?"` + `"Who owns deployment?"`, `"Which payment gateway?"` + `"What is the refund policy?"`, and `"What are the delivery charges?"` + `"Which courier partners?"` are all preserved (including when a duplicate AI candidate precedes a distinct `suggestions` fallback), while same-decision duplicates (`req-pay-unclear` + `req-pay-missing`) still deduplicate to 1 question.</verify>
  <done>Semantic question deduplication preserves distinct hosting, payment, and delivery sub-decisions without weakening same-decision duplicate suppression.</done>
</task>

<task type="auto">
  <name>Task D3: Reconcile _is_answered_in_confirmed_state with decision-level confirmed evidence (Major #2 + Wave B handoff)</name>
  <files>backend/app/services/brief_builder.py</files>
  <action>
    **Depends on:** Task D1, Task D2.
    1. Import `infer_requirement_dimension` and `_confirmed_evidence_answers_missing_decision` from `app.services.completeness` (zero edits to `completeness.py`).
    2. Update `_is_answered_in_confirmed_state(item: RequirementItem, subfacet: str | None)` (`brief_builder.py:463-471`):
       - Keep early guards intact:
         - If `item.id in target_to_conflict`: return `False` (conflict review exemption).
         - If `not (item.status == RequirementStatus.MISSING or item.evidence_status == EvidenceStatus.UNSUPPORTED)`: return `False` (verified `UNCLEAR` items keep their clarifying question per Round 2 & `test_brief_builder.py:914-942`).
         - If `not subfacet or subfacet not in confirmed_subfacets`: return `False`.
       - **Build an isolated `eval_requirements` slice (preventing `completeness._is_dimension_uncontested_by_unclear()` false blocks!):**
         - Remember `completeness.py:1803-1817` sets `uncontested = False` for *any* `UNCLEAR` item in that dimension regardless of `evidence_status` or sub-decision topic.
         - Construct `eval_requirements` containing ONLY:
           (a) `CONFIRMED` items,
           (b) `MISSING` items (with `r.id != item.id`), and
           (c) **verified** `UNCLEAR` items (`r.status == RequirementStatus.UNCLEAR and r.evidence_status == EvidenceStatus.VERIFIED and r.id != item.id`) whose decision topic (`_question_decision_topics(subfacet, _question_content_tokens(f"{r.title} {r.description}"))`) is empty or overlaps `item`'s decision topic (or falls in the same sub-decision)!
         - Exclude `UNSUPPORTED` `UNCLEAR` siblings (`r.evidence_status != EvidenceStatus.VERIFIED`) and disjoint-subdecision `UNCLEAR` siblings from `eval_requirements` so e.g. an `UNSUPPORTED` `"30-Day Refund Window"` or `"Stripe Integration"` never prevents suppressing duplicate `MISSING` `"Payment Methods"` / `UNSUPPORTED` `"UPI Support"`!
       - Invoke `_confirmed_evidence_answers_missing_decision(item, infer_requirement_dimension(item, category_by_id), subfacet, "", eval_requirements, category_by_id or {})`. If it returns `False`, return `False`.
       - **Enforce explicit `brief_builder.py` sub-decision guards not covered in `completeness.py:1880-1925, 1992-2011`:**
         - `payments`: inspect concrete payment providers (`_UNCONFIRMED_PAYMENT_PROVIDER_RE`: `upi`, `stripe`, `razorpay`, `paypal`, `paytm`, `phonepe`, `cashfree`, `payu`, `square`, `adyen`, `apple pay`, `google pay`, `cod`, `cash on delivery`, `credit cards?`, `debit cards?`, `net\s*banking`) named in `item`'s text (`title + description`), canonicalizing aliases (`"cash on delivery"` -> `"cod"`, `"credit cards"` -> `"credit card"`, `"debit cards"` -> `"debit card"`, `"netbanking"` -> `"net banking"`). If canonical concrete provider(s) are named and NOT all appear in canonicalized confirmed payment items' text, return `False` (`CONFIRMED` UPI never silences an `UNSUPPORTED` `"Stripe Integration"` claim, while `"Cash on Delivery"` and `"COD"` match cleanly!).
         - `budget`: if `item`'s text explicitly asks about `"pricing structure"`, `"retainer"`, `"installment"`, `"milestone payment"`, or `"payment terms"` (`_BUDGET_PRICING_SUBTOPIC_RE`) and `confirmed_text` lacks those terms, return `False` (while still suppressing `"Total Budget"` when concrete budget is confirmed!).
         - `timeline_constraints`: if `item`'s text explicitly asks about interim `"milestones"`, `"phase breakdown"`, or `"release cadence"` and `confirmed_text` lacks those terms, return `False` (while still suppressing duplicate `"Target Launch Date"`!).
         - `users_roles`: if `item`'s text explicitly asks about `"granular permissions"`, `"rbac"`, `"permission matrix"`, or `"approval hierarchy"` (`_ROLE_GRANULAR_PERMISSIONS_RE`) and `confirmed_text` lacks permission/RBAC/approval terms, return `False` (while keeping `test_brief_builder.py:890-943` passing!).
       - Otherwise return `True`.
  </action>
  <verify>Verify: (a) confirmed `"Accept UPI"` + unsupported `UNCLEAR` `"30-Day Refund Window"` (`category="payments"`) keeps the refund question; (b) confirmed `"Accept UPI"` + `MISSING` `"Tax & GST Rules"` keeps the tax question; (c) confirmed `"Accept UPI"` + unsupported `"Stripe integration"` keeps the Stripe clarification question; (d) confirmed `"Accept UPI"` + duplicate `MISSING` or `UNSUPPORTED` `"Accept UPI"` / `"Payment Gateway"` IS suppressed; (e) confirmed `"Deploy on Railway"` keeps `MISSING` `"CI/CD & Deployment Ownership"`; (f) confirmed `"Nationwide shipping costs ₹50"` keeps `MISSING` `"Courier Partners"`; (g) `test_brief_builder.py:870-943` (`req-roles-miss`, `req-pay-tentative`, `req-bud-miss` suppressed) keeps passing.</verify>
  <done>Confirmed-state question suppression operates at decision granularity, preserving distinct sub-decisions and unsupported divergent claims.</done>
</task>

<task type="auto">
  <name>Task D4: Scope OUT_OF_CURRENT_SCOPE_RE deliverable and question filtering to the named excluded capability (Major #4)</name>
  <files>backend/app/services/brief_builder.py</files>
  <action>
    **Depends on:** Task D1–D3 (shares `_has_applicable_scope_exclusion()` with `_is_explicitly_out_of_current_scope()` and `is_deliverable_eligible()`).
    1. Define clause splitting inside `brief_builder.py` covering sentence breaks, parens, contrastive conjunctions, and `, and it/this/that/they/which` / ` and it is...` anaphora (`_SCOPE_EXCLUSION_SPLIT_RE`), reusing `OUT_OF_CURRENT_SCOPE_RE` cleanly while preserving `evidence_verifier.py` untouched.
    2. Implement `_has_applicable_scope_exclusion(item: RequirementItem) -> bool`:
       - Return `True` immediately if `OUT_OF_CURRENT_SCOPE_RE.search(item.title)`.
       - Gather target capability text strictly from **exclusion-free** texts (mirroring `evidence_verifier.py:252`): `[item.title]`, plus `[item.description]` iff `not OUT_OF_CURRENT_SCOPE_RE.search(item.description)`, plus each unique quote from `[item.evidence_quote, *(ev.quote for ev in item.evidence_items)]` iff `not OUT_OF_CURRENT_SCOPE_RE.search(quote)`. Never inject non-exclusion clauses taken from inside an exclusion-containing passage into `target_tokens`, avoiding self-pollution on `"We consider PDF export. This feature is not part of the current scope."`!
       - Separately, for `item.description` and each unique quote that DOES match `OUT_OF_CURRENT_SCOPE_RE`, split via `_SCOPE_EXCLUSION_SPLIT_RE` into `clause_list`, recording every `(clause_list, idx, clause)` where `OUT_OF_CURRENT_SCOPE_RE.search(clause)`. If none match `OUT_OF_CURRENT_SCOPE_RE`, return `False`.
       - Define wrapper/glue normalization:
         - `_SCOPE_WRAPPER_AND_PROPOSAL_WORDS`: generic stopwords/pronouns/auxiliaries (`this`, `that`, `these`, `those`, `it`, `they`, `which`, `not`, `part`, `we`, `our`, `you`, `i`, `only`, `is`, `are`, `be`, `will`, `may`, `might`, `could`, `would`, `should`, `can`), generic scope-subject nouns (`feature`, `features`, `functionality`, `functionalities`, `capability`, `capabilities`, `option`, `options`, `item`, `items`, `requirement`, `requirements`, matching `evidence_verifier.py:123-133`), temporal modifiers (`phase`, `future`, `later`, `v2`, `mvp`, `current`, `initial`, `optional`, `planned`, `1`, `2`), proposal/glue verbs (`consider`, `considering`, `add`, `adding`, `include`, `including`, `implement`, `implementing`, `support`, `supporting`, `build`, `building`, `generate`, `generating`, `create`, `creating`, `use`, `using`, `enable`, `enabling`, `need`, `want`), and context prepositions; plus strip trailing contextual prepositional suffixes matching `r"\bfor\s+(?:the\s+)?(?:orders?|customers?|users?|admins?|products?|items?|store|website|app|clients?|checkout)\b"`.
         - `_GENERIC_CAPABILITY_ACTION_HEADS`: non-distinguishing generic capability action/artifact heads (`export`, `exports`, `download`, `downloads`, `integration`, `integrations`, `module`, `modules`, `system`, `systems`, `workflow`, `workflows`, `tool`, `tools`, `service`, `services`, `file`, `files`, `support`, `sync`, `mode`, `report`, `reports`) — intentionally NOT including generic subject nouns like `feature` or `functionality`, which live in `_SCOPE_WRAPPER_AND_PROPOSAL_WORDS`.
         - Normalize plurals (`spreadsheets` -> `spreadsheet`, `exports` -> `export`, `orders` -> `order`, etc.) consistently for both `positive_tokens` (`target_tokens`) and fragment tokens.
       - Compute `positive_tokens = _normalize_scope_capability_tokens(" ".join(exclusion_free_target_texts), strip_action_heads=False)`.
       - For each `(clause_list, idx, excl_clause)`:
         - Extract `prefix = excl_clause[:OUT_OF_CURRENT_SCOPE_RE.search(excl_clause).start()]`, strip trailing contextual prepositional qualifiers, and split on conjunctions/separators (`r"\s*(?:,|/|\band\b|\bor\b)\s*"`) into subject fragments.
         - Strip `_SCOPE_WRAPPER_AND_PROPOSAL_WORDS` from each fragment cleanly (so e.g. `"This feature"` -> `set()`, `"Export functionality"` -> `{"export"}`):
           - **Case A — Fragment(s) with capability tokens present (e.g., `"PDF export"`, `"Optional analytics integration"`, `"PDF and CSV export"`, `"PDF export for orders"`, `"Export functionality"`):**
             For each non-empty `frag_tokens`:
             - Compute `specific_frag = frag_tokens - _GENERIC_CAPABILITY_ACTION_HEADS`.
             - If `specific_frag` is non-empty: check `specific_frag <= positive_tokens` (`"PDF export for orders"` -> `specific_frag = {"pdf"} <= {"pdf", "export", ...}` -> `True`; `"PDF and CSV export"` splits into `{"pdf"}` and `{"csv"}` -> `"csv" <= {"csv", "file", "download", ...}` -> `True` on `"CSV File Download"`; `"PDF export"` has `{"pdf"}` NOT `<= {"spreadsheet", "export", ...}` -> `False` so `"Spreadsheet Export"` stays intact!; `"Optional future analytics integration"` -> `frag_tokens = {"analytics"}` matching `"Google Analytics"` -> `True`!).
             - If `specific_frag` is empty (`frag_tokens` consists solely of action head(s) like `"Export functionality is not part of the current scope"`, where `"functionality"` was stripped as a wrapper word leaving `frag_tokens = {"export"}`): check `frag_tokens <= positive_tokens` (`{"export"} <= {"spreadsheet", "export"}` -> `True`!).
           - **Case B — Pronominal / generic-subject / empty fragment (e.g., `", but it is not part of the current scope"`, `", and it is not part of the current scope"`, `"This feature is not part of the current scope"`, or standalone `"not part of the current scope"`):**
             If `idx > 0`: inspect the preceding clause `clause_list[idx - 1]` using the exact same `_normalize_scope_capability_tokens` + `specific_frag` check (with wrapper/proposal words `"we"`, `"may"`, `"consider"`, `"adding"`, `"this"`, `"feature"` stripped cleanly!): if `prev_frag_tokens` is empty OR `prev_specific_frag` matches `positive_tokens` -> return `True`; if `prev_specific_frag` names a foreign capability (e.g. `"Consider PDF export"` alongside `"Spreadsheet Export"`) -> continue cleanly without blocking! If `idx == 0` (passage itself starts with `"It is not part of..."`, `"This feature is not part of..."`, or `"not part of the current scope"`), return `True`.
    3. Update `_is_explicitly_out_of_current_scope(item)` (`L169-170`) and `is_deliverable_eligible()` (`L688`) to call `_has_applicable_scope_exclusion(item)` instead of `OUT_OF_CURRENT_SCOPE_RE.search(combined)` (while keeping `_NEGATED_TITLE_EXCLUSION_RE.search(title)` returning `False` cleanly).
    4. Inspect `_FEATURE_NOUN_GUARD_RE` (`L33-38`): safely include `"export"`, `"exports"`, `"download"`, `"downloads"`, `"report"`, `"reports"` alongside existing feature nouns while preserving `_SCOPE_CONSTRAINT_TITLE_RE` precedence at `L691` so `"Checkout Scope Rule"` and existing negative tests (`test_brief_builder.py:360-715`) pass identically.
  </action>
  <verify>Verify: (a) `"Spreadsheet Export"` (`"Include spreadsheet export"`, second passage `"PDF export is not part of the current scope."`) returns `is_deliverable_eligible == True` and enters `deliverables`; (b) `"PDF Export"` with `"PDF export for orders is not part of the current scope."`, `"Spreadsheet Export"` with `"Export functionality is not part of the current scope."`, AND `"CSV File Download"` with `"PDF and CSV export are not part of the current scope."` all return `is_deliverable_eligible == False`; (c) `, and it is not part of the current scope.`, `, but it is not part of the current scope.`, AND `"We consider Google Analytics. This feature is not part of the current scope."` exclude `"Google Analytics"` cleanly while `"We consider PDF export. This feature is not part of the current scope."` preserves `"Spreadsheet Export"`; (d) `"Checkout Scope Rule"` still returns `False`.</verify>
  <done>Capability-specific scope exclusions remove only the excluded capability and preserve unrelated confirmed deliverables.</done>
</task>

<task type="auto">
  <name>Task D5: Update linked-question test and add comprehensive Wave D regression tests</name>
  <files>backend/tests/test_brief_builder.py</files>
  <action>
    **Depends on:** Tasks D1–D4.
    1. **Update `test_conditional_overlap_question_exempted_from_confirmed_subfacet_suppression()` (`test_brief_builder.py:1002-1081`, Nitpick `1078-1081`):**
       - Add a competing ordinary `ExtractedClarificationCandidate` targeting `req-conflict-conf-1` (e.g., `"Which regions count as standard shipping zones?"`).
       - Explicitly assert `questions[0].question == "Do premium members still pay the ₹100 large appliance handling charge?"` (proving the conflict-specific prompt won over the competing ordinary candidate, not just ID checks!).
       - Add a paired subfacet-exemption test/assertion case where the subfacet **IS** concretely confirmed in `resolved_confirmed_subfacets()` (e.g., `"Accept UPI"` `CONFIRMED` for `"payments"` alongside a suppressed non-conflict duplicate `MISSING` `"Payment Gateway"` control AND a conflict-targeted `MISSING`/`UNSUPPORTED` item `"req-pay-conflict"` assigned in `target_to_conflict`), verifying that the non-conflict control is suppressed while `"req-pay-conflict"` directly hits `brief_builder.py:464` exemption and keeps its conflict question!
    2. **Add Wave D regression tests in `backend/tests/test_brief_builder.py`:**
       - `test_distinct_hosting_payment_and_delivery_subdecision_questions_not_deduplicated` (Major `#1` & Objective 5):
         - Pair 1 (`infrastructure_hosting`): `"Where should we host?"` + `"Who owns deployment?"` + `"Do we need CI/CD or SSL configuration?"` -> all `3` kept cleanly!
         - Pair 2 (`infrastructure_hosting` fallback recovery `L519-526`): paraphrased semantic duplicate AI candidate `"Which cloud server should host the app?"` (targeting `"req-deploy-own"`, bypassing exact-string check `L513` and hitting `L520-526`) alongside distinct `suggested_questions["req-deploy-own"] = ("Who owns deployment and CI/CD?", ...)` recovers the distinct fallback (`2` questions)!
         - Pair 3 (`payments`): `"Which payment gateway should checkout support?"` + `"What refund policy applies to orders?"` + `"What tax and invoicing rules apply?"` -> all `3` kept; while true duplicate `"What payment gateway and methods do you want for checkout?"` still deduplicates cleanly.
         - Pair 4 (`delivery_fulfillment`): `"Which shipping zones do you support?"` + `"What are the delivery charges?"` + `"Which courier partners should we integrate?"` -> all `3` kept!
       - `test_conflict_target_reservation_preserves_conflict_prompt_over_ordinary_candidate` (Major `#3`):
         - Conflict `"conf-ship"` (`Free Shipping vs. Order Fee`, target `"req-free"`) alongside competing ordinary candidate `"Which destinations qualify for free shipping?"` targeting `"req-free"` PLUS ordinary non-conflict candidate `"Which brand colors do you prefer?"` targeting `"req-colors"`, AND a direct-caller subcase where `conflict_questions=None` while `suggested_questions` supplies a non-conflict prompt on `"req-free"`:
           - `"req-free"` emits ONLY the conflict prompt (or deterministic conflict fallback when `conflict_questions=None`) with `linked_conflict_id="conf-ship"`, NOT the ordinary destination prompt or generic suggestion.
           - `"req-colors"` emits its ordinary candidate prompt cleanly (`linked_conflict_id=None`).
       - `test_confirmed_subfacet_keeps_distinct_missing_and_unsupported_subdecisions` (Major `#2` + Wave B handoff):
         - Confirmed `"Accept UPI"` (`category="payments"`) alongside:
           - `UNCLEAR`/`UNSUPPORTED` `"30-Day Refund Window"` (`category="payments"`) -> question KEPT!
           - `UNCLEAR`/`UNSUPPORTED` `"Stripe Integration"` (`category="payments"`) -> question KEPT!
           - `MISSING` `"Tax & GST Rules"` (`category="payments"`) -> question KEPT!
           - Duplicate `MISSING` `"Payment Methods"` & duplicate `UNCLEAR`/`UNSUPPORTED` `"UPI Support"` -> SUPPRESSED even with the `UNSUPPORTED` payment siblings coexisting; plus confirmed `"Accept Cash on Delivery"` suppressing duplicate `UNSUPPORTED` `"COD Support"`!
         - Confirmed `"Deploy on Railway"` (`category="infrastructure_hosting"`) + `MISSING` `"CI/CD & Deployment Ownership"` -> question KEPT; duplicate `MISSING` `"Hosting Provider"` -> SUPPRESSED!
         - Confirmed `"Nationwide shipping costs ₹50"` (`category="delivery_fulfillment"`, zones + charges) + `MISSING` `"Courier Partners"` -> question KEPT; duplicate `MISSING` `"Shipping Fee"` -> SUPPRESSED!
         - Confirmed `"Total budget is ₹75,000"` (`category="budget"`) + `MISSING` `"Pricing Structure & Milestone Retainer"` -> question KEPT; duplicate `MISSING` `"Total Budget"` -> SUPPRESSED!
       - `test_capability_scoped_exclusion_retains_unrelated_deliverable_while_blocking_excluded_capability` (Major `#4`):
         - `req-sheet` (`CONFIRMED`, `"Spreadsheet Export"`, `"Include spreadsheet export"`, `evidence_items=[ev("Include spreadsheet export"), ev("PDF export is not part of the current scope.")]`) -> `is_deliverable_eligible` is `True`, enters `deliverables`, and non-excluded `UNCLEAR` spreadsheet clarification is not suppressed!
         - `req-sheet-multiclause` (`CONFIRMED`, `"Spreadsheet Export"`, `"Include spreadsheet export"`, `evidence_items=[ev("Include spreadsheet export"), ev("We consider PDF export. This feature is not part of the current scope.")]`) -> `is_deliverable_eligible` is `True` (introductory clause in exclusion passage never self-pollutes `positive_tokens`)!
         - `req-pdf-orders` (`CONFIRMED`, `"PDF Export"`, `"Generate PDF export."`, `"PDF export for orders is not part of the current scope."`) -> `is_deliverable_eligible` is `False` (excluded cleanly even with `"for orders"` context)!
         - `req-csv` (`CONFIRMED`, `"CSV File Download"`, `"Download CSV."`, `"PDF and CSV export are not part of the current scope."`) -> `is_deliverable_eligible` is `False` (blocked via `"csv"` even though `"export"` is not in title)!
         - `req-and-anaphora` (`CONFIRMED`, `"Google Analytics"`, `"Track analytics."`, `"We may consider Google Analytics later, and it is not part of the current scope."`) -> `is_deliverable_eligible` is `False`!
         - `req-this-feature` (`CONFIRMED`, `"Google Analytics"`, `"Track analytics."`, `"We may consider Google Analytics. This feature is not part of the current scope."`) -> `is_deliverable_eligible` is `False`!
         - `req-export-func` (`CONFIRMED`, `"Spreadsheet Export"`, `"Include export."`, `"Export functionality is not part of the current scope."`) -> `is_deliverable_eligible` is `False`!
         - `req-pron` (`CONFIRMED`, `"Google Analytics"`, `"We may consider Google Analytics later, but it is not part of the current scope."`) -> `is_deliverable_eligible` is `False`!
  </action>
  <verify>Run `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_brief_builder.py -v` (Standard Sandbox), complete sync unit suites, async suites (`BypassSandbox: true`), and full `backend/tests -v` (`BypassSandbox: true`).</verify>
  <done>All Wave D tests, updated Nitpick assertions, and all existing Round 2 + Wave A + Wave B + Wave C tests pass with 0 failures and 0 skips.</done>
</task>

</tasks>

<verification>
After Wave D implementation:
1. `git diff --check` (Standard Sandbox: 0 errors)
2. `backend\.venv\Scripts\python.exe -m compileall -q backend/app backend/tests` (Standard Sandbox: exited 0)
3. Sandboxed sync unit tests (`Standard Sandbox`):
   `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_brief_builder.py backend/tests/test_evidence_verifier.py backend/tests/test_schemas.py backend/tests/test_conflict_analyzer.py -v`
4. Async + Completeness + Full backend regression suite (`BypassSandbox: true` for Windows `asyncio.run()` / `TestClient` `socketpair()`):
   `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_completeness.py backend/tests/test_gemini_client.py backend/tests/test_analyze_api.py -v`
   `backend\.venv\Scripts\python.exe -m pytest backend/tests -v`
5. Post-PR-#1 Frontend regression verification (optional final M1 hygiene check since frontend stays untouched in Wave D): `cd frontend; npm run lint`, `npx tsc --noEmit`, `node --test src/lib/api.test.mjs src/lib/export.test.mjs`, `npm run build` (all expected 0 errors; re-confirm `git status --short` shows only intended files).
</verification>

<success_criteria>
- All 5 tasks implemented cleanly inside `backend/app/services/brief_builder.py` and `backend/tests/test_brief_builder.py`.
- All 4 remaining PR #1 Major findings (#1–#4), Nitpick `test_brief_builder.py:1078-1081`, and Wave B->D confirmed-subfacet reconciliation resolved cleanly.
- Zero changes to schemas, `evidence_verifier.py`, `completeness.py`, `conflict_analyzer.py`, `gemini_client.py`, `analyzer.py`, or frontend files.
- Complete backend test suite passes with 0 failures and 0 skips; Round 2 contracts and `build_clarification_questions()` / `build_project_brief()` / `is_deliverable_eligible()` signatures preserved.
</success_criteria>

<risks_and_rollback>
- **Risk 1 — Over-broad vs under-matched sub-decision topic tokens (`Task D2` / `Task D3`):** If a duplicate question uses unexpected synonyms across two phrasings of the same sub-decision, lexical `jaccard/overlap >= 0.5` plus single-topic synonymous matching handles exact paraphrases, while distinct sub-topic tags protect genuinely different decisions (`hosting_provider` vs `deployment_ownership`, `payment_methods` vs `refunds`).
- **Risk 2 — Coordinated or multi-clause scope exclusions (`Task D4`):** Splitting `prefix` on conjunctions and isolating temporal qualifiers (`phase`, `future`, `later`, `mvp`) prevents false misses when an excluded phrase says `"Spreadsheet and PDF export in Phase 2 are not part of current scope"`, while subset matching stops `"PDF export"` from wrongly deleting `"Spreadsheet Export"`.
- **Rollback:** Wave D touches only `brief_builder.py` and `test_brief_builder.py`; reverting Wave D preserves Waves A, B, and C intact.
</risks_and_rollback>

<output>
After Wave D implementation & verification, update `.planning/STATE.md`, `.planning/phases/01-evidence-intelligence-reconciliation/01-05-PLAN.md`, and create `.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-D-SUMMARY.md`, then stop for developer review.
</output>
