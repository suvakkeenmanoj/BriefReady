---
phase: 01-evidence-intelligence-reconciliation
plan: 05-B
type: execute
wave: 2
depends_on:
  - "01-01"
  - "01-02"
  - "01-03"
  - "01-05-WAVE-A"
files_modified:
  - backend/app/services/completeness.py
  - backend/tests/test_completeness.py
autonomous: true
requirements:
  - R2-01
  - R2-02
  - R2-03
  - L1
  - L2
must_haves:
  truths:
    - "An UNCLEAR requirement in a completeness dimension never causes _should_prune_inapplicable_missing() to delete a separate Gemini-extracted MISSING decision in that same dimension."
    - "A CONFIRMED requirement that answers only one sub-decision (e.g., UPI payments, delivery fee rule, GDPR compliance, responsive layout, domain ownership/DNS) does not prune a distinct undecided MISSING sub-decision (e.g., refund window, courier partner selection, SSO/2FA, brand guidelines, hosting provider), while redundant broad MISSING items concretely answered by verified CONFIRMED evidence are still pruned cleanly."
    - "evaluate_completeness() matches existing MISSING items to dimension_question by infer_requirement_subfacet() == dimension.id (not rolled-up infer_requirement_dimension()), and domain_ownership-only MISSING items (even with category='infrastructure_hosting') do not suppress hosting provider discovery."
    - "Hospitality/rail app subjects such as 'railway ticket reservations' and 'railway services' do not trigger Railway hosting suppression, while explicit Railway deployment/hosting phrases ('Deploy on Railway', 'Railway hosting') continue to satisfy hosting coverage."
    - "Trailing uncertainty qualifiers and reversal clauses after a comma on payment choices (e.g., 'Accept Razorpay, maybe.', 'Accept Razorpay, not yet decided.', 'Accept Razorpay, we might skip it.') stay attached to the clause and keep payments uncovered, while distinct additive deferred subclauses ('Accept Razorpay and maybe add gift cards later.' / 'Accept Razorpay, maybe add gift cards later.') preserve concrete payment coverage."
  artifacts:
    - path: "backend/app/services/completeness.py"
      provides: "Strictly concrete confirmed-only decision-level MISSING pruning helpers, broad plural/synonym-aware MISSING facet detectors, subfacet-strict existing-item question assignment in evaluate_completeness(), domain-ownership guard in _hosting_covered(), context-qualified Railway hosting regexes, and qualifier-preserving _PAYMENT_DEFERRAL_CLAUSE_SPLIT_RE"
      contains: "_confirmed_evidence_answers_missing_decision"
    - path: "backend/tests/test_completeness.py"
      provides: "Wave B regression tests for UNCLEAR vs MISSING preservation, sub-decision pruning precision, subfacet-strict tracking/domain vs logistics/hosting prompts, Railway domain vs PaaS isolation, trailing payment qualifiers/reversals, and secondary evidence_items passage isolation"
      contains: "test_unclear_item_does_not_prune_distinct_missing_requirement_in_same_dimension"
  key_links:
    - from: "backend/app/services/completeness.py"
      to: "backend/app/services/analyzer.py"
      via: "evaluate_completeness(original_request, verified_requirements, category_by_id) preserving CompletenessOutcome signature"
      pattern: "evaluate_completeness"
    - from: "backend/app/services/completeness.py"
      to: "backend/app/services/brief_builder.py"
      via: "suggested_questions keys keep separate tracking/domain vs logistics/hosting prompts so build_clarification_questions() exact-key deduplication does not drop logistics/hosting questions"
      pattern: "infer_requirement_subfacet"
---

<objective>
Plan and execute Wave B hardening in `backend/app/services/completeness.py` and `backend/tests/test_completeness.py` to resolve PR #1 CodeRabbit Major #5, Major #6 (including sibling `domain_ownership`), Minor `completeness.py:163`/`373`, Minor `completeness.py:1098-1099`, and Nitpick `test_completeness.py:2210-2218`, while preserving all Round 2 completeness guarantees, Wave A (`evidence_verifier.py`) changes, and existing public function/API contracts.
</objective>

<execution_context>
@ANTIGRAVITY.md
@.planning/STATE.md
@.planning/phases/01-evidence-intelligence-reconciliation/01-05-PLAN.md
@.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-A-SUMMARY.md
@backend/app/services/completeness.py
@backend/app/services/analyzer.py
@backend/app/services/brief_builder.py
@backend/tests/test_completeness.py
</execution_context>

<context>
Wave A (`evidence_verifier.py` + `test_evidence_verifier.py`) is complete and verified (`74 passed`, `188 passed`).
During Wave B:
- Do NOT touch Wave A files (`evidence_verifier.py`, `test_evidence_verifier.py`).
- Do NOT implement Wave C (`conflict_analyzer.py`, `gemini_client.py`) or Wave D (`brief_builder.py`) changes.
- `analyzer.py` requires zero edits for Wave B (`evaluate_completeness()` preserves its exact signature and `CompletenessOutcome` contract).
- Wave B -> Wave D handoff boundary: `brief_builder.py` requires zero edits in Wave B, and fixing Major #6 in `completeness.py:1815` immediately stops `suggested_questions` from attaching logistics/hosting prompts onto `delivery_tracking`/`domain_ownership` `MISSING` items so `brief_builder.py:578` keeps separate questions cleanly. Note that `completeness.py:1634-1690` (`resolved_confirmed_subfacets()`) stays subfacet-scoped during Wave B to avoid breaking `test_brief_builder.py:870`; therefore, end-to-end `build_clarification_questions()` / `POST /api/analyze` question emission for a sub-decision `MISSING` item coexisting with a `CONFIRMED` sibling in that same subfacet (e.g., `CONFIRMED` `"Accept UPI"` + `MISSING` `"Refund window policy"`) completes in **Wave D** when `brief_builder.py:463-471` (`_is_answered_in_confirmed_state()`) is updated. Wave B directly guarantees `evaluate_completeness()` stops *pruning* those `MISSING` items from `outcome.requirements` and `outcome.suggested_questions`.
</context>

<tasks>

<task type="auto">
  <name>Task B1: Context-qualify Railway hosting matching in _CONCRETE_HOSTING_RE and _HOSTING_REQ_RE</name>
  <files>backend/app/services/completeness.py</files>
  <action>
    1. Define a reusable module regex fragment `_RAILWAY_HOSTING_PATTERN` requiring explicit software hosting or deployment context around `railway`, strictly excluding transport/domain nouns such as `"railway services"` or `"railway ticket reservations"`:
       `(?:railway\.app|railway\s+(?:hosting|cloud|platform|deployment|app\s+hosting)|(?:deploy(?:ed|ing)?|host(?:ed|ing)?|run(?:ning)?)\s+(?:on|to|with)\s+railway|(?:hosting(?:\s+provider)?|host|deployment(?:\s+platform)?|platform)\s*(?:is|:)\s*railway)`
    2. Replace bare `railway` in both `_CONCRETE_HOSTING_RE` (around line 163) and `_HOSTING_REQ_RE` (around line 373) with `{_RAILWAY_HOSTING_PATTERN}`, preserving word boundaries and case-insensitivity while leaving `"Deploy on Railway"`, `"Hosted on Railway"`, `"Use Railway hosting"`, and existing cloud/PaaS providers untouched.
    3. Verify `_strip_comparative_references()` (line 536) continues stripping comparative mentions (`"simpler than Railway"`) and app domain nouns (`"railway ticket reservations"`, `"railway services"`, `"railway booking system"`) no longer satisfy `_CONCRETE_HOSTING_RE` or `_HOSTING_REQ_RE`.
  </action>
  <verify>Focused unit assertions verifying `_CONCRETE_HOSTING_RE.search("Build an app for railway ticket reservations")` and `_CONCRETE_HOSTING_RE.search("Indian railway services booking portal")` are `None` (same for `_HOSTING_REQ_RE`), while `"Deploy on Railway"` and `"Use Railway hosting"` match both `_CONCRETE_HOSTING_RE` and `_HOSTING_REQ_RE`.</verify>
  <done>App subjects containing `"railway"` or `"railway services"` retain the hosting provider completeness question while real Railway hosting statements resolve hosting coverage cleanly.</done>
</task>

<task type="auto">
  <name>Task B2: Keep trailing uncertainty qualifiers and reversals bound to payment choices in _PAYMENT_DEFERRAL_CLAUSE_SPLIT_RE</name>
  <files>backend/app/services/completeness.py</files>
  <action>
    1. Update `_INDECISION_OR_DEFERRAL_RE` (`completeness.py:129`) to include `(?:yet\s+)?` in the first branch (`not\s+(?:yet\s+)?(?:sure|decided|confirmed|finalized|fixed)`) so `"not yet decided"`, `"not yet confirmed"`, and `"not yet sure"` are recognized alongside `"not yet selected"`.
    2. Update `_PAYMENT_DEFERRAL_CLAUSE_SPLIT_RE` (lines 1097-1101) so commas and non-clause words never sever trailing qualifiers, `"not yet ..."` phrases, `"for a while"`, or reversal clauses from the payment choice they modify:
       - Split cleanly at:
         - sentence/semicolon/newline delimiters `[.!?\n;]+`
         - explicit contrastive conjunctions with trailing whitespace: `(?:\s*,\s*|\s+)(?:but|however|though|although|while)\s+` and comma-introduced `,\s*yet\s+` (never unguarded `\s+yet\b`, so `"not yet decided"` and `"not yet selected Razorpay"` stay together, and `\s+while\s+` avoids `"for a while"`).
         - `\s+\band\s+(?=(?:maybe|might|could|later|(?:we|they|i)\s+(?:may|might|could)|add|integrate|defer|phase\s*2)\b)`
         - comma-introduced separate additive deferred proposals requiring an action verb: `,\s*(?=(?:maybe|might|could|(?:we|they|i)\s+(?:may|might|could))\s+(?:add|integrate|include|defer|enable|support|connect)\b)` (so `"Accept Razorpay, maybe."`, `"Accept Razorpay, not yet decided."`, `"Accept Razorpay, we might skip it."`, `"Accept UPI, or maybe Razorpay."` remain a single deferred clause).
    3. Confirm `_has_non_deferred_concrete_payment()` and `_payments_covered()` return `False` for `"Accept Razorpay, maybe."`, `"Accept Razorpay, not yet decided."`, `"We have not yet selected Razorpay."`, `"Accept Razorpay, we might skip it."`, `"Accept UPI, or maybe Razorpay."`, and `"Accept Razorpay for a while, maybe later."`, while returning `True` for `"Accept Razorpay and maybe add gift cards later."` and `"Accept Razorpay, maybe add gift cards later."`.
  </action>
  <verify>Unit assertions confirming trailing uncertainty qualifiers, `"not yet"` phrases, and reversal clauses retain `req-gap-payments`, while separate additive deferred proposals keep preceding concrete payment choices covered.</verify>
  <done>Trailing uncertainty qualifiers and reversal phrases stay bound to the payment option they modify without breaking additive partial-deferral clause splitting.</done>
</task>

<task type="auto">
  <name>Task B3: Decouple synthetic fallback is_covered() from strictly concrete decision-level MISSING pruning</name>
  <files>backend/app/services/completeness.py</files>
  <action>
    **Depends on:** Task B1, Task B2 (uses tightened hosting and payment predicates).
    1. Keep `dimension.is_covered(original_request, base_requirements, resolved_categories)` at `evaluate_completeness()` line 1819 strictly for deciding whether to add a broad synthetic `req-gap-<dim>` fallback when `CONFIRMED` OR `UNCLEAR` evidence already covers that dimension.
    2. Replace `_covered_dimensions_from_evidence()` (lines 1693-1706) with strictly concrete, confirmed-only decision resolution helpers — **never** calling non-concrete `dimension.is_covered` predicates (`_design_ux_covered`, `_acceptance_covered`, `_hosting_covered` which matches bare `"hosting"`/`"dns"`, or `_users_roles_covered("", ...)` with stripped `original_request`) and **never** letting an `UNCLEAR` item cause a sibling `MISSING` item to be pruned:
       - Define `_is_dimension_uncontested_by_unclear(dimension_id, requirements, resolved_categories)` returning `True` only when no `UNCLEAR` item resolves to `dimension_id` (`infer_requirement_dimension`).
       - Build confirmed context helper `_confirmed_decision_context(dimension_id, original_request, requirements, resolved_categories)` returning joined `_combined_req_text` of `CONFIRMED` items, plus `original_request` fallback only when uncontested by `UNCLEAR` items in `dimension_id` (and using `_strip_comparative_references` / `_strip_excluded_clauses` as appropriate so conflict-downgraded or negated text in `original_request` never triggers false pruning).
    3. Define broad plural/synonym-aware `MISSING` topic detectors and strictly concrete `CONFIRMED` answer detectors inside `_confirmed_evidence_answers_missing_decision(item, inferred_dim, inferred_subfacet, original_request, requirements, resolved_categories) -> bool`, called inside `_should_prune_inapplicable_missing()` (replacing `L1739-1760`):
       - Keep protected subfacets (`domain_ownership`, `delivery_tracking`, `admin_role`, `customer_role`) permanently non-prunable (`L1739-1744`).
       - Keep explicit exclusion/inapplicability/portfolio-single-owner pruning (`L1724-1737`) intact.
       - **`delivery_fulfillment`:** Use broad `MISSING` topic regexes covering plurals and synonyms (`_MISSING_DELIVERY_ZONES_TOPIC_RE`, `_MISSING_DELIVERY_CHARGES_TOPIC_RE` including cost/pricing/rates, `_MISSING_DELIVERY_METHOD_TOPIC_RE` including plural `courier partners`, `delivery partners`, `shipping providers`, `pickup options`, `dispatch rules`, and `_MISSING_DELIVERY_HANDLING_TOPIC_RE` for `special handling` / `perishable`). Prune ONLY if `_DELIVERY_PICKUP_ONLY_RE` is confirmed (without `_COURIER_OR_DELIVERY_INDECISION_RE`) OR every specific logistics topic named in the `MISSING` item is concretely satisfied by `_DELIVERY_ZONES_RE` / `_DELIVERY_CHARGES_RE` / `_DELIVERY_FULFILLMENT_METHOD_RE` in confirmed context (without `_COURIER_OR_DELIVERY_INDECISION_RE`), AND when the `MISSING` item has no specific sub-topic match (broad placeholder), prune only when pickup-only or all 3 core logistics facets are confirmed (failing safe by preserving unclear/specific courier items).
       - **`payments`:** Prune ONLY when `_has_non_deferred_concrete_payment(confirmed_text)` is True AND any specific sub-decision referenced in the `MISSING` item (refunds/cancellations, tax/invoicing/gst, currency, billing cadence) is also confirmed in `confirmed_text` rather than only a payment method (`"Accept UPI"` never prunes `MISSING "Refund window policy"` or `"Tax and invoicing rules"`).
       - **`security_privacy`:** Prune ONLY when `_CONCRETE_SECURITY_RE` matches confirmed context AND any specific compliance/auth token requested in the `MISSING` item (`gdpr`, `hipaa`, `dpdp`, `pci`, `soc 2`, `iso 27001`, `sso`, `saml`, `2fa`, `mfa`, `oauth`, `rbac`, `data retention`) is also present in confirmed context.
       - **`infrastructure_hosting`:** Prune ONLY when `_CONCRETE_HOSTING_RE.search(cleaned_confirmed_ctx)` matches (never bare `_HOSTING_REQ_RE` like `"dns"` or `"hosting"`) AND `_HOSTING_INDECISION_RE` / `_INDECISION_OR_DEFERRAL_RE` do not negate hosting confirmation, AND if the `MISSING` item asks specifically about CI/CD or deployment ownership rather than provider choice, keep it unless confirmed.
       - **`design_ux` / `acceptance_criteria` / `maintenance_support` / `budget` / `timeline_constraints`:** Prune ONLY via their **strictly concrete** non-deferred predicates (`_DESIGN_UX_CONCRETE_RE`, `_CONCRETE_ACCEPTANCE_RE`, `_CONCRETE_MAINTENANCE_RE`, `_CONCRETE_BUDGET_RE` without `_VAGUE_BUDGET_RE`/`_INDECISION_OR_DEFERRAL_RE` on confirmed items, `_CONCRETE_TIMELINE_RE` without `_INDECISION_OR_DEFERRAL_RE` on confirmed items) — never `_DESIGN_UX_REQ_RE` or `_ACCEPTANCE_REQ_RE`.
       - **`users_roles`:** Prune generic `users_roles` `MISSING` only when confirmed items satisfy `_users_roles_covered("", confirmed_only, resolved_categories)` AND neither `_confirmed_ctx` nor `original_request` triggers `_ROLE_PERMISSION_INDECISION_RE`.
       - **`integrations`:** Expand token extraction regex `_INTEGRATION_SUBDECISION_TOKEN_RE` to cover services recognized by `_NON_PAYMENT_INTEGRATION_RE` (`analytics`, `ga4`, `mixpanel`, `posthog`, `segment`, `amplitude`, `hubspot`, `salesforce`, `zoho`, `crm`, `erp`, `sap`, `xero`, `tally`, `accounting`, `quickbooks`, `inventory`, `email`, `smtp`, `sendgrid`, `mailgun`, `postmark`, `mailchimp`, `whatsapp`, `sms`, `twilio`, `firebase`, `fcm`, `push`, `webhook`, `slack`, `calendar`, `shiprocket`, `delhivery`, `courier`, `zapier`), and extract `active_tokens` from uncontested concrete non-tentative clauses (stripping tentative clauses matching `_TENTATIVE_INTEGRATION_RE` / `_INDECISION_OR_DEFERRAL_RE` and ignoring `UNCLEAR` items) so `MISSING` `"Email Notification Provider"` or `"CRM integration"` is NEVER pruned simply because `"WhatsApp"` is `CONFIRMED` or `"CRM"` was mentioned tentatively (`"may add CRM sync later"`).
  </action>
  <verify>Verify that `UNCLEAR` `"Delivery fees"` + `MISSING` `"Courier Partners"` preserves both items without synthetic duplication, partial `CONFIRMED` zones+charges preserves `MISSING` `"Courier Partners"`, `CONFIRMED` `"Existing DNS records..."` does not prune `"Hosting Provider Selection"`, `"Responsive layout"` does not prune `"Brand guidelines"`, `"WhatsApp"` + `"may add CRM later"` does not prune `MISSING` `"Email Notification Provider"` or `"CRM Sync"`, while confirmed UPI+Razorpay and confirmed `₹75,000` still prune redundant broad `MISSING` `"Payment Gateway"` and `"Project Budget"` items.</verify>
  <done>`UNCLEAR` items, tentative mentions, and partial single-subdecision confirmations never prune distinct undecided `MISSING` decisions across any of the 12 completeness dimensions.</done>
</task>

<task type="auto">
  <name>Task B4: Match existing MISSING items to dimension questions by subfacet and protect domain-only MISSING items in _hosting_covered()</name>
  <files>backend/app/services/completeness.py</files>
  <action>
    **Depends on:** Task B3.
    1. In `evaluate_completeness()` (`completeness.py:1812-1817`), change `infer_requirement_dimension(existing, resolved_categories) == dimension.id` to:
       `infer_requirement_subfacet(existing, resolved_categories) == dimension.id`
       while keeping `infer_requirement_dimension()` itself intact for existing callers/tests (`test_completeness.py:2270-2272`).
    2. Mirror `_delivery_covered` line 1156 in `_hosting_covered` (`completeness.py:999` and `980`) so a non-`CONFIRMED` item matching `_DOMAIN_HINT_RE` without concrete/general hosting keywords (`infer_requirement_subfacet == "domain_ownership"`) does NOT mark `"infrastructure_hosting"` covered merely because `category="infrastructure_hosting"` was set on it.
    3. Verify both distinct rolled-up subfacets cleanly:
       - `MISSING` `"Order Tracking"` (`subfacet == "delivery_tracking"`): keeps its own tracking question path instead of receiving the `delivery_fulfillment` shipping-logistics prompt, while `req-gap-delivery_fulfillment` retains the logistics prompt without exact-key deduplication.
       - `MISSING` `"Domain Ownership"` (`subfacet == "domain_ownership"`, with or without `category="infrastructure_hosting"`): does not steal the `infrastructure_hosting` provider prompt and does not suppress `req-gap-infrastructure_hosting`.
  </action>
  <verify>Assert `suggested_questions` excludes tracking/domain items from `delivery_fulfillment`/`infrastructure_hosting` prompts while `req-gap-delivery_fulfillment` and `req-gap-infrastructure_hosting` remain intact cleanly.</verify>
  <done>Order tracking and domain ownership gaps stay cleanly separated from shipping logistics and hosting provider questions.</done>
</task>

<task type="auto">
  <name>Task B5: Add comprehensive Wave B unit and integration regression tests</name>
  <files>backend/tests/test_completeness.py</files>
  <action>
    **Depends on:** Tasks B1–B4.
    Add focused AAA regression tests in `backend/tests/test_completeness.py` covering every Wave B fix, blocker edge case, and warning nuance:
    1. `test_railway_subject_keeps_hosting_gap_while_railway_hosting_satisfies_it`:
       - `"Build an app for railway ticket reservations."` and `"Build a portal for Indian railway services and booking."` keep `"req-gap-infrastructure_hosting"`.
       - `"Build a booking portal and deploy on Railway."` and `"Use Railway hosting for this app."` resolve `"req-gap-infrastructure_hosting"`.
    2. `test_trailing_payment_qualifier_keeps_payment_gap_open`:
       - `"Build an online shop. Accept Razorpay, maybe."`, `"Build an online shop. Accept Razorpay, not yet decided."`, `"Build an online shop. We have not yet selected Razorpay."`, `"Build an online shop. Accept Razorpay, we might skip it."`, `"Build an online shop. Accept Razorpay, TBD."`, and `"Build an online shop. Accept UPI, or maybe Razorpay."` all retain `"req-gap-payments"`.
       - `"Build an online shop. Accept Razorpay, maybe add gift cards later."` keeps `"req-gap-payments"` resolved via concrete `"Accept Razorpay"`.
    3. `test_unclear_item_does_not_prune_distinct_missing_requirement_in_same_dimension`:
       - `UNCLEAR` `"Delivery fees need clarification"` + `MISSING` `"Courier Partners"` (`category="delivery_fulfillment"`) retains BOTH items without synthetic `req-gap-delivery_fulfillment` duplication.
       - `CONFIRMED` zones+charges (`"Ship nationwide"`, `"Flat ₹50 shipping"`) + `MISSING` `"Courier Partners Selection"` preserves `MISSING` courier selection.
       - `CONFIRMED` `"Accept UPI"` alongside `MISSING` `"Refund window policy"` (with `category_by_id={...: "payments"}`) preserves refund `MISSING`, while redundant `MISSING` `"Payment Gateway"` is pruned.
       - `UNCLEAR` `"Checkout tax uncertainty"` (`category="payments"`) alongside `MISSING` `"Payment gateway selection"` preserves the `MISSING` gateway item.
       - `CONFIRMED` `"GDPR compliance"` alongside `MISSING` `"SSO and MFA policy"`, `CONFIRMED` `"Responsive layout"` alongside `MISSING` `"Brand guidelines"`, `CONFIRMED` `"Existing DNS records"` alongside `MISSING` `"Hosting Provider Selection"`, and `CONFIRMED` `"WhatsApp notifications"` + tentative `"may add CRM later"` alongside `MISSING` `"Email Notification Provider"` and `"CRM sync"` all preserve their distinct `MISSING` items.
    4. `test_order_tracking_and_domain_missing_keep_separate_logistics_and_hosting_questions`:
       - Online store with category-less `MISSING` `"Order Tracking Functionality"` preserves separate tracking question AND `"req-gap-delivery_fulfillment"` shipping logistics question end-to-end through `build_clarification_questions()`.
       - Store with `MISSING` `"Domain Ownership"` (tested both category-less and with `category="infrastructure_hosting"`) preserves both domain question AND `"req-gap-infrastructure_hosting"` hosting question through `build_clarification_questions()`.
    5. `test_l1_pruning_uses_secondary_evidence_items_passages_not_only_primary_quote` (addresses CodeRabbit Nitpick `test_completeness.py:2210-2218`):
       - Neutral `original_request` (`"Build a portal for our team."`) + neutral primary `evidence_quote` (`"Portal checkout capability"`, `"Agreed project terms"`, neither matching `_PAYMENTS_REQ_RE` nor `_BUDGET_REQ_RE`), paired with secondary `evidence_items[1]` passages (`"Accept UPI and Razorpay"`, `"Spend limit is ₹75,000"`).
       - Assert redundant `MISSING` `"Payment Gateway"` and `"Project Budget"` ARE pruned when `evidence_items[1]` is present, and are NOT pruned when `evidence_items[1]` is absent (confirming `original_request` + `evidence_quote` alone cannot produce pruning).
  </action>
  <verify>Run sync unit suites in Standard Sandbox (`test_brief_builder.py`, `test_schemas.py`, `test_conflict_analyzer.py`, `test_evidence_verifier.py`, and sync tests in `test_completeness.py`) and complete `test_completeness.py` + all 9 backend suites with `BypassSandbox: true`.</verify>
  <done>All Wave B regression tests and all existing Round 2 + M1 backend suites pass with zero failures, zero skips, and clean `git diff --check`.</done>
</task>

</tasks>

<verification>
After Wave B implementation:
1. `git diff --check` (Standard Sandbox: zero whitespace/EOF/conflict issues)
2. `backend\.venv\Scripts\python.exe -m compileall -q backend/app backend/tests` (Standard Sandbox: exited 0)
3. Unit regression suites without Windows `socketpair()` (`Standard Sandbox`):
   `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_evidence_verifier.py backend/tests/test_schemas.py backend/tests/test_brief_builder.py backend/tests/test_conflict_analyzer.py -v`
4. Full `test_completeness.py` + complete backend regression suite (`BypassSandbox: true` — required on Windows because 10 `asyncio.run()` tests in `test_completeness.py` and FastAPI `TestClient` in `test_analyze_api.py` call `socketpair()`, which is blocked inside Windows Standard Sandbox per `01-VALIDATION.md:27` and `01-02-SUMMARY.md:40`):
   `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_completeness.py -v`
   `backend\.venv\Scripts\python.exe -m pytest backend/tests -v`
</verification>

<success_criteria>
- All 5 tasks implemented cleanly inside `backend/app/services/completeness.py` and `backend/tests/test_completeness.py`.
- Zero regressions across existing Round 2 completeness tests, M1A Wave A verifier tests, M1B/M1C tests, and `POST /api/analyze` tests.
- All Wave B acceptance truths pass measurably via automated tests without weakening any existing assertions.
- No changes to Wave A (`evidence_verifier.py`, `test_evidence_verifier.py`), Wave C (`conflict_analyzer.py`, `gemini_client.py`), Wave D (`brief_builder.py`), schemas, or frontend.
</success_criteria>

<risks_and_rollback>
- **Risk 1 — Over-pruning vs under-pruning when `original_request` confirms a dimension without an extracted `CONFIRMED` item:** Solved by restricting `original_request` fallback inside `_should_prune_inapplicable_missing` to uncontested dimensions (no `UNCLEAR` items present in that dimension) and enforcing concrete non-deferred predicates per decision facet.
- **Risk 2 — Cross-wave limitation before Wave D (`brief_builder.py`):** `resolved_confirmed_subfacets()` (`completeness.py:1634-1690`) stays untouched in Wave B so existing `brief_builder` tests remain compatible; Wave D will refine `_is_answered_in_confirmed_state()` so sub-decision clarification questions remain visible end-to-end when another facet in the same category is confirmed.
- **Risk 3 — Trailing comma splitting regressions in multi-payment lists:** Mitigated by keeping commas inside `"Accept Razorpay, UPI, and cards"` unified and splitting commas only before explicit contrastive clauses or additive deferred verb clauses (`", maybe add ..."`).
- **Rollback:** Wave B modifies only `completeness.py` and `test_completeness.py` (preserving public function signatures and API schemas), so reverting Wave B is self-contained without touching Wave A (`evidence_verifier.py`) or `analyzer.py`.
</risks_and_rollback>

<output>
After Wave B execution & verification, update `.planning/STATE.md`, `.planning/phases/01-evidence-intelligence-reconciliation/01-05-PLAN.md`, and create `.planning/phases/01-evidence-intelligence-reconciliation/01-05-WAVE-B-SUMMARY.md`, then stop for developer review before Wave C.
</output>
