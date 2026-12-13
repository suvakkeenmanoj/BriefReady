import assert from "node:assert/strict";
import test from "node:test";
import {
  BRIEF_EXPORT_FILENAME,
  BRIEF_EXPORT_MIME_TYPE,
  DELIVERABLES_EXPORT_FILENAME,
  DELIVERABLES_EXPORT_MIME_TYPE,
  QUESTIONS_EXPORT_FILENAME,
  QUESTIONS_EXPORT_MIME_TYPE,
  WORKSPACE_EXPORT_MD_FILENAME,
  WORKSPACE_EXPORT_TXT_FILENAME,
  calculateChecklistProgress,
  copyTextToClipboard,
  downloadTextFile,
  formatBriefMarkdownForExport,
  formatClarificationQuestionsText,
  formatDeliverablesText,
  formatWorkspaceExportMarkdown,
  formatWorkspaceExportText,
  isBriefEdited,
  toggleDeliverableById,
  validateBriefDraft,
} from "./export.ts";

const SAMPLE_REQUIREMENTS = new Map([
  [
    "req-1",
    {
      id: "req-1",
      title: "Booking portal",
      description: "Patients book appointments online.",
      status: "CONFIRMED",
      evidence_quote: "booking portal",
      evidence_status: "VERIFIED",
      evidence_note: null,
    },
  ],
  [
    "req-2",
    {
      id: "req-2",
      title: "Visual style",
      description: "Modern aesthetic needs clarification.",
      status: "UNCLEAR",
      evidence_quote: "modern aesthetic",
      evidence_status: "VERIFIED",
      evidence_note: null,
    },
  ],
  [
    "req-3",
    {
      id: "req-3",
      title: "Hosting provider",
      description: "Client has not specified hosting.",
      status: "MISSING",
      evidence_quote: null,
      evidence_status: "NOT_APPLICABLE",
      evidence_note: null,
    },
  ],
]);

test("brief editing detects unsaved changes, rejects blank drafts, and restores baseline", () => {
  const generated = "# Project Brief\n\n## Confirmed Scope\n- Booking portal";
  assert.equal(isBriefEdited(generated, generated), false);

  const edited = `${generated}\n- Custom note`;
  assert.equal(isBriefEdited(edited, generated), true);
  assert.equal(formatBriefMarkdownForExport(edited), edited);

  assert.ok(validateBriefDraft("   \n\t ") !== null);
  assert.throws(() => formatBriefMarkdownForExport("   "), /cannot be empty/);

  // Restoring sets draft back to preserved generated string
  assert.equal(isBriefEdited(generated, generated), false);
});

test("copyTextToClipboard succeeds when clipboard writes and reports failure safely", async () => {
  let written = "";
  const okResult = await copyTextToClipboard("# Brief", {
    async writeText(value) {
      written = value;
    },
  });
  assert.deepEqual(okResult, { ok: true });
  assert.equal(written, "# Brief");

  const emptyResult = await copyTextToClipboard("   ");
  assert.equal(emptyResult.ok, false);

  const unavailableResult = await copyTextToClipboard("# Brief", undefined);
  assert.equal(unavailableResult.ok, false);
  assert.match(unavailableResult.error, /unavailable/i);

  const deniedResult = await copyTextToClipboard("# Brief", {
    async writeText() {
      throw new Error("NotAllowedError");
    },
  });
  assert.equal(deniedResult.ok, false);
  assert.match(deniedResult.error, /blocked|permissions/i);
});

test("formatClarificationQuestionsText formats linked Unclear and Missing questions", () => {
  const text = formatClarificationQuestionsText(
    [
      {
        id: "q-1",
        question: "Which visual style references do you prefer?",
        target_item_id: "req-2",
        target_status: "UNCLEAR",
        rationale: "'Modern aesthetic' is subjective.",
      },
      {
        id: "q-2",
        question: "Where should the portal be hosted?",
        target_item_id: "req-3",
        target_status: "MISSING",
        rationale: null,
      },
    ],
    SAMPLE_REQUIREMENTS
  );

  assert.match(text, /1\. \[Unclear — Visual style\]/);
  assert.match(text, /Which visual style references do you prefer\?/);
  assert.match(text, /Context: 'Modern aesthetic' is subjective\./);
  assert.match(text, /2\. \[Missing — Hosting provider\]/);
  assert.match(text, /Where should the portal be hosted\?/);
});

test("formatClarificationQuestionsText includes priority badges and risk lines when M2 fields are present", () => {
  const prioritizedText = formatClarificationQuestionsText(
    [
      {
        id: "q-budget",
        question: "What is your target total budget?",
        target_item_id: "req-3",
        target_status: "MISSING",
        rationale: "Total budget defines feasible scope.",
        impact_level: "HIGH",
        impact_score: 10,
        risk_if_unresolved: "Scope may exceed affordable client budget.",
      },
    ],
    SAMPLE_REQUIREMENTS
  );

  assert.match(prioritizedText, /1\. \[HIGH\] \[Missing — Hosting provider\]/);
  assert.match(prioritizedText, /Context: Total budget defines feasible scope\./);
  assert.match(
    prioritizedText,
    /Risk if unresolved: Scope may exceed affordable client budget\./
  );
});

test("checklist toggling, progress calculation, export content, and new-analysis reset work accurately", () => {
  const initialDeliverables = [
    {
      id: "del-1",
      title: "Booking portal",
      description: "Build online appointment scheduling.",
      source_requirement_id: "req-1",
      completed: false,
    },
    {
      id: "del-2",
      title: "Email confirmations",
      description: "Send email alerts on booking.",
      source_requirement_id: "req-1",
      completed: false,
    },
  ];

  assert.deepEqual(calculateChecklistProgress(initialDeliverables), {
    completed: 0,
    total: 2,
    percent: 0,
  });

  const updated = toggleDeliverableById(initialDeliverables, "del-1");
  assert.deepEqual(calculateChecklistProgress(updated), {
    completed: 1,
    total: 2,
    percent: 50,
  });

  const exported = formatDeliverablesText(updated, SAMPLE_REQUIREMENTS);
  assert.match(exported, /Progress: 1 of 2 checked/);
  assert.match(exported, /\[x\] 1\. Booking portal \(Source: Booking portal\)/);
  assert.match(exported, /\[ \] 2\. Email confirmations \(Source: Booking portal\)/);

  // Simulating a new analysis replacing deliverables resets progress cleanly
  const newAnalysisDeliverables = [
    {
      id: "del-new-1",
      title: "New scope item",
      description: "Fresh deliverable.",
      source_requirement_id: "req-1",
      completed: false,
    },
  ];
  assert.deepEqual(calculateChecklistProgress(newAnalysisDeliverables), {
    completed: 0,
    total: 1,
    percent: 0,
  });
});

test("export metadata uses expected filenames and MIME types and handles non-browser download safely", () => {
  assert.equal(BRIEF_EXPORT_FILENAME, "briefready-project-brief.md");
  assert.equal(BRIEF_EXPORT_MIME_TYPE, "text/markdown;charset=utf-8");
  assert.equal(QUESTIONS_EXPORT_FILENAME, "briefready-clarification-questions.txt");
  assert.equal(QUESTIONS_EXPORT_MIME_TYPE, "text/plain;charset=utf-8");
  assert.equal(DELIVERABLES_EXPORT_FILENAME, "briefready-deliverables.txt");
  assert.equal(DELIVERABLES_EXPORT_MIME_TYPE, "text/plain;charset=utf-8");

  const nonBrowserResult = downloadTextFile("# Brief", BRIEF_EXPORT_FILENAME, BRIEF_EXPORT_MIME_TYPE);
  assert.equal(nonBrowserResult.ok, false);
  assert.match(nonBrowserResult.error, /unavailable/i);
});

test("M3 custom tasks and synchronized Markdown/plain-text workspace exports work accurately", () => {
  assert.equal(WORKSPACE_EXPORT_MD_FILENAME, "briefready-workspace-summary.md");
  assert.equal(WORKSPACE_EXPORT_TXT_FILENAME, "briefready-workspace-summary.txt");

  const customTasks = [
    {
      id: "task-1",
      title: "Confirm staging DNS TTL",
      description: "Verify TTL drop 24h pre-launch.",
      completed: true,
      created_at: "2026-12-12T10:00:00.000Z",
    },
    {
      id: "task-2",
      title: "Review GST invoice footer",
      description: "",
      completed: false,
      created_at: "2026-12-12T10:05:00.000Z",
    },
  ];

  // Zero deliverables + non-empty custom tasks still formats custom tasks cleanly
  const customOnlyText = formatDeliverablesText([], SAMPLE_REQUIREMENTS, customTasks);
  assert.match(customOnlyText, /Progress: 1 of 2 checked/);
  assert.match(customOnlyText, /Custom Workspace Tasks/);
  assert.match(customOnlyText, /\[x\] C1\. Confirm staging DNS TTL/);
  assert.match(customOnlyText, /\[ \] C2\. Review GST invoice footer/);

  const projectRecord = {
    project_id: "proj-ecom",
    name: "E-Commerce Portal",
    schema_version: 1,
    updated_at: "2026-12-12T12:00:00.000Z",
    original_request: "Build an e-commerce store with online payments and cash on delivery.",
    latest_clarification_response: "We decided not to offer cash on delivery. Customers must pay online only.",
    previous_project_snapshot: null,
    current_project_snapshot: {
      analysis: {
        original_request: "Build an e-commerce store with online payments and cash on delivery.",
        requirements: [
          SAMPLE_REQUIREMENTS.get("req-1"),
          SAMPLE_REQUIREMENTS.get("req-3"),
        ],
        clarification_questions: [
          {
            id: "q-host",
            question: "Where should the portal be hosted?",
            target_item_id: "req-3",
            target_status: "MISSING",
            rationale: null,
          },
        ],
        conflicts: [],
        prioritized_decisions: [],
        project_brief: {
          summary: "Confirmed online payments.",
          confirmed_scope: ["Booking portal: Patients book appointments online."],
          unresolved_decisions: ["Hosting provider — [To be confirmed]: Client has not specified hosting."],
          deliverables: [
            {
              id: "del-1",
              title: "Booking portal",
              description: "Build booking.",
              source_requirement_id: "req-1",
              completed: true,
            },
          ],
          rendered_markdown: "# Project Brief\n\n## Confirmed Scope\n- Booking portal",
        },
        warnings: [],
        latest_clarification_response: "We decided not to offer cash on delivery. Customers must pay online only.",
      },
      brief_draft: "# Custom Brief Draft\n\n- Edited confirmed scope item",
      deliverable_checks_by_req_id: { "req-1": true },
    },
    change_summary: {
      answered_count: 0,
      partially_answered_count: 0,
      unanswered_count: 1,
      superseded_count: 1,
      new_requirements: [],
      changed_requirements: ["Online Payments"],
      superseded_requirements: ["Cash on Delivery"],
      question_resolutions: [],
      requirement_changes: [],
      concise_summary: "Cash on Delivery superseded; Online Payments updated.",
    },
    custom_tasks: customTasks,
  };

  const md = formatWorkspaceExportMarkdown(projectRecord);
  assert.match(md, /# E-Commerce Portal — BriefReady Workspace Export/);
  assert.match(md, /not a cloud backup or security boundary/i);
  assert.match(md, /We decided not to offer cash on delivery/);
  assert.match(md, /Cash on Delivery superseded; Online Payments updated\./);
  assert.match(md, /# Custom Brief Draft/);
  assert.match(md, /Progress: 2 of 3 checked/);
  assert.match(md, /Confirm staging DNS TTL/);

  const txt = formatWorkspaceExportText(projectRecord);
  assert.match(txt, /E-Commerce Portal — BriefReady Workspace Summary/);
  assert.match(txt, /Hosting provider — \[To be confirmed\]/);
  assert.match(txt, /Where should the portal be hosted\?/);
  assert.match(txt, /Confirm staging DNS TTL/);
});

test("Wave 3 exports separate client decisions, developer responsibilities, evidence traceability, and omit numerical scores", () => {
  const chocolateText =
    "The website should work properly on mobile phones and desktops. We want a simple, attractive design that reflects our chocolate brand.";
  const requirements = [
    {
      id: "req-resp",
      title: "Responsive mobile and desktop support",
      description: "Works on phones and desktop browsers.",
      status: "CONFIRMED",
      evidence_quote: "work properly on mobile phones and desktops.",
      evidence_status: "VERIFIED",
      evidence_items: [
        {
          source_id: "original_request",
          quote: "work properly on mobile phones and desktops.",
          start_offset: 22,
          end_offset: 64,
          verification_status: "VERIFIED",
        },
      ],
      parent_requirement_id: "req-brand",
      subfacet_key: "responsive_support",
      decision_owner: "CLIENT",
    },
    {
      id: "req-brand-guide",
      title: "Chocolate brand identity and visual guidelines",
      description: "Brand colors, typography, and imagery need confirmation.",
      status: "UNCLEAR",
      evidence_quote: "reflects our chocolate brand.",
      evidence_status: "VERIFIED",
      evidence_items: [
        {
          source_id: "original_request",
          quote: "reflects our chocolate brand.",
          start_offset: 108,
          end_offset: 137,
          verification_status: "VERIFIED",
        },
      ],
      parent_requirement_id: "req-brand",
      subfacet_key: "brand_guidelines",
      decision_owner: "CLIENT",
      impact_level: "MEDIUM",
    },
    {
      id: "req-dev-cache",
      title: "Database and Caching Architecture",
      description: "Internal database indexing and cache selection.",
      status: "MISSING",
      evidence_quote: null,
      evidence_status: "NOT_APPLICABLE",
      decision_owner: "DEVELOPER",
      impact_level: "MEDIUM",
    },
  ];

  const reqMap = new Map(requirements.map((item) => [item.id, item]));
  const clarificationQuestions = [
    {
      id: "q-brand",
      question: "Do you already have brand colors, logo files, or product photos we should match?",
      target_item_id: "req-brand-guide",
      target_status: "UNCLEAR",
      rationale: "Needed to design the storefront visuals accurately.",
      impact_level: "MEDIUM",
    },
    {
      id: "q-dev-leak",
      question: "Which cache eviction policy should the backend use?",
      target_item_id: "req-dev-cache",
      target_status: "MISSING",
      rationale: "Internal technical question should never be exported for the client.",
      impact_level: "MEDIUM",
    },
  ];

  // Client-facing clarification export must omit DEVELOPER-owned targets
  const exportedQuestions = formatClarificationQuestionsText(clarificationQuestions, reqMap);
  assert.match(exportedQuestions, /brand colors, logo files/);
  assert.doesNotMatch(exportedQuestions, /cache eviction policy/);

  const projectRecord = {
    project_id: "proj-choc",
    name: "Artisan Chocolate Store",
    schema_version: 1,
    updated_at: "2026-12-13T10:00:00.000Z",
    original_request: chocolateText,
    latest_clarification_response: null,
    previous_project_snapshot: null,
    current_project_snapshot: {
      analysis: {
        original_request: chocolateText,
        requirements,
        clarification_questions: clarificationQuestions,
        conflicts: [],
        prioritized_decisions: [
          {
            decision_id: "dec-brand",
            target_type: "REQUIREMENT",
            target_id: "req-brand-guide",
            title: "Chocolate brand identity and visual guidelines",
            target_status: "UNCLEAR",
            priority: "MEDIUM",
            score: 7,
            factor_scores: {
              scope: 2,
              budget_cost: 1,
              timeline: 1,
              architecture: 1,
              operational_risk: 2,
              total_score: 7,
            },
            reason: "Design styling depends on existing brand assets.",
            risk_if_unresolved: "Visual layout and styling may need revision after review.",
            dependency_notes: [],
            related_requirement_id: "req-brand-guide",
            related_conflict_id: null,
            linked_question_id: "q-brand",
            dimension_id: null,
            rank: 1,
            decision_owner: "CLIENT",
          },
          {
            decision_id: "dec-dev",
            target_type: "REQUIREMENT",
            target_id: "req-dev-cache",
            title: "Database and Caching Architecture",
            target_status: "MISSING",
            priority: "MEDIUM",
            score: 5,
            factor_scores: {
              scope: 1,
              budget_cost: 0,
              timeline: 1,
              architecture: 3,
              operational_risk: 0,
              total_score: 5,
            },
            reason: "Selected by the engineering team during implementation.",
            risk_if_unresolved: "Internal database structure could need tuning later.",
            dependency_notes: [],
            related_requirement_id: "req-dev-cache",
            related_conflict_id: null,
            linked_question_id: null,
            dimension_id: null,
            rank: 2,
            decision_owner: "DEVELOPER",
          },
        ],
        project_brief: {
          summary: "Responsive storefront for a chocolate brand.",
          confirmed_scope: ["Responsive mobile and desktop support"],
          unresolved_decisions: ["Chocolate brand identity — [To be confirmed]"],
          deliverables: [
            {
              id: "del-resp",
              title: "Responsive mobile and desktop support",
              description: "Implement responsive layout across phones and desktops.",
              source_requirement_id: "req-resp",
              completed: false,
            },
          ],
          rendered_markdown: "# Project Brief\n\n## Confirmed Scope\n- Responsive mobile and desktop support",
        },
        warnings: [],
      },
      brief_draft: "# Project Brief\n\n## Confirmed Scope\n- Responsive mobile and desktop support",
      deliverable_checks_by_req_id: { "req-resp": false },
    },
    change_summary: null,
    custom_tasks: [],
  };

  const md = formatWorkspaceExportMarkdown(projectRecord);
  assert.match(md, /## Confirmed Requirements & Evidence Traceability/);
  assert.match(md, /work properly on mobile phones and desktops\./);
  assert.match(md, /## Open Client Decisions & Risks/);
  assert.match(md, /Medium severity/);
  assert.match(md, /Risk if unresolved: Visual layout and styling may need revision/);
  assert.match(md, /## Client Clarification Questions/);
  assert.match(md, /## Developer Implementation Notes/);
  assert.match(md, /\*\*Database and Caching Architecture\*\* — \[Developer responsibility\]/);
  assert.doesNotMatch(md, /Which cache eviction policy should the backend use\?/);
  assert.doesNotMatch(md, /\bScore\b/i);
  assert.doesNotMatch(md, /\b\d\/3\b/);

  const txt = formatWorkspaceExportText(projectRecord);
  assert.match(txt, /Confirmed Requirements & Evidence Traceability/);
  assert.match(txt, /Open Client Decisions \(\[To be confirmed\]\) & Risks:/);
  assert.match(txt, /Developer Implementation Notes/);
  assert.match(txt, /Database and Caching Architecture — \[Developer responsibility\]/);
  assert.match(txt, /Do you already have brand colors, logo files/);
  assert.doesNotMatch(txt, /Which cache eviction policy should the backend use\?/);
  assert.doesNotMatch(txt, /\bScore\b/i);
  assert.doesNotMatch(txt, /\b\d\/3\b/);

  // Answered CONFIRMED or SUPERSEDED targets must also be filtered from question exports
  const confirmedOrSupersededReqMap = new Map([
    ["req-email", { id: "req-email", title: "Order Confirmation Emails", status: "CONFIRMED", change_status: "NEW", decision_owner: "CLIENT" }],
    ["req-sms", { id: "req-sms", title: "SMS Alerts", status: "CONFIRMED", change_status: "SUPERSEDED", decision_owner: "CLIENT" }],
    ["req-open", { id: "req-open", title: "Payments", status: "MISSING", change_status: "UNCHANGED", decision_owner: "CLIENT" }],
  ]);
  const staleAndActiveQuestions = [
    { id: "q-email", question: "Need order emails?", target_item_id: "req-email", target_status: "MISSING", rationale: null, impact_level: "MEDIUM" },
    { id: "q-sms", question: "Need SMS alerts?", target_item_id: "req-sms", target_status: "MISSING", rationale: null, impact_level: "LOW" },
    { id: "q-pay", question: "Which payment methods should customers use?", target_item_id: "req-open", target_status: "MISSING", rationale: null, impact_level: "HIGH" },
  ];
  const filteredExport = formatClarificationQuestionsText(staleAndActiveQuestions, confirmedOrSupersededReqMap);
  assert.match(filteredExport, /Which payment methods should customers use\?/);
  assert.doesNotMatch(filteredExport, /Need order emails\?/);
  assert.doesNotMatch(filteredExport, /Need SMS alerts\?/);
});

test("Domain-agnostic healthcare workspace exports synchronize Client Clarification Questions and Developer Notes", () => {
  const orig = "Build a clinic appointment portal for patients and clinicians. Need HIPAA compliance and fast scheduling.";
  const requirements = [
    {
      id: "req-appt",
      title: "Patient Appointment Portal",
      description: "Patients schedule clinic visits with clinicians.",
      status: "CONFIRMED",
      evidence_quote: "clinic appointment portal for patients and clinicians",
      evidence_status: "VERIFIED",
      evidence_note: null,
      decision_owner: "CLIENT",
    },
    {
      id: "req-hipaa",
      title: "HIPAA Retention and Consent Rules",
      description: "Specify retention duration and patient consent archival rules.",
      status: "MISSING",
      evidence_quote: null,
      evidence_status: "NOT_APPLICABLE",
      evidence_note: null,
      decision_owner: "CLIENT",
      impact_level: "HIGH",
    },
    {
      id: "req-api-design",
      title: "Internal API and Database Schema",
      description: "Design internal endpoints and table indexing.",
      status: "MISSING",
      evidence_quote: null,
      evidence_status: "NOT_APPLICABLE",
      evidence_note: null,
      decision_owner: "DEVELOPER",
      impact_level: "MEDIUM",
    },
  ];
  const questions = [
    {
      id: "q-hipaa",
      question: "How long must clinic visit logs and patient consent records be retained for HIPAA audits?",
      target_item_id: "req-hipaa",
      target_status: "MISSING",
      rationale: "Regulatory retention directly affects archival storage and privacy controls.",
      impact_level: "HIGH",
    },
    {
      id: "q-api-leak",
      question: "Which internal ORM and REST routes should the backend define?",
      target_item_id: "req-api-design",
      target_status: "MISSING",
      rationale: "Developer choice must remain omitted from client exports.",
      impact_level: "MEDIUM",
    },
  ];
  const projectRecord = {
    project_id: "proj-clinic",
    name: "City Care Clinic",
    schema_version: 1,
    updated_at: "2026-12-13T12:00:00.000Z",
    original_request: orig,
    latest_clarification_response: null,
    previous_project_snapshot: null,
    current_project_snapshot: {
      analysis: {
        original_request: orig,
        requirements,
        clarification_questions: [questions[0]],
        conflicts: [],
        prioritized_decisions: [],
        project_brief: {
          summary: "Confirmed clinic appointment scheduling; 1 client compliance item open.",
          confirmed_scope: ["Patient Appointment Portal: Patients schedule clinic visits with clinicians."],
          unresolved_decisions: ["HIPAA Retention and Consent Rules — [To be confirmed]: Specify retention duration."],
          deliverables: [
            {
              id: "del-1",
              title: "Patient Appointment Portal",
              description: "Build clinic scheduling.",
              source_requirement_id: "req-appt",
              completed: false,
            },
          ],
          rendered_markdown:
            "# Project Brief\n\n## Summary\nConfirmed clinic appointment scheduling.\n\n## Client Clarification Questions\n1. **[High severity] HIPAA Retention and Consent Rules:** How long must clinic visit logs and patient consent records be retained for HIPAA audits?",
        },
        warnings: [],
      },
      brief_draft:
        "# Project Brief\n\n## Summary\nConfirmed clinic appointment scheduling.\n\n## Client Clarification Questions\n1. **[High severity] HIPAA Retention and Consent Rules:** How long must clinic visit logs and patient consent records be retained for HIPAA audits?",
      deliverable_checks_by_req_id: { "req-appt": false },
    },
    change_summary: null,
    custom_tasks: [],
  };

  const md = formatWorkspaceExportMarkdown(projectRecord);
  const txt = formatWorkspaceExportText(projectRecord);
  for (const out of [md, txt]) {
    assert.match(out, /Client Clarification Questions/);
    assert.match(out, /patient consent records be retained for HIPAA audits/);
    assert.match(out, /Internal API and Database Schema/);
    assert.doesNotMatch(out, /internal ORM and REST routes/);
    assert.doesNotMatch(out, /\bScore\b/i);
  }
});

test("Workspace exports route deferred future-phase items into Future-Phase Scope Notes without polluting Open Client Decisions", () => {
  const orig = "Build a factory floor portal for operators. Predictive analytics will be Phase 2.";
  const requirements = [
    {
      id: "req-ops",
      title: "Shop-Floor Work Orders",
      description: "Operators manage work orders.",
      status: "CONFIRMED",
      evidence_quote: "factory floor portal for operators",
      evidence_status: "VERIFIED",
      evidence_note: null,
      decision_owner: "CLIENT",
      is_future_phase: false,
    },
    {
      id: "req-perf",
      title: "Line Telemetry Speed",
      description: "Clarify line status latency expectations.",
      status: "UNCLEAR",
      evidence_quote: null,
      evidence_status: "UNSUPPORTED",
      evidence_note: null,
      decision_owner: "CLIENT",
      impact_level: "MEDIUM",
      risk_if_unresolved: "Production delays and operational disruption across factory shifts.",
      is_future_phase: false,
    },
    {
      id: "req-p2-oee",
      title: "Predictive Analytics Dashboard",
      description: "Forecast downtime in Phase 2.",
      status: "UNCLEAR",
      evidence_quote: "Predictive analytics will be Phase 2.",
      evidence_status: "VERIFIED",
      evidence_items: [
        {
          source_id: "original_request",
          quote: "Predictive analytics will be Phase 2.",
          start_offset: 40,
          end_offset: 75,
          verification_status: "VERIFIED",
        },
      ],
      evidence_note: "Future-phase consideration explicitly excluded from the current project scope.",
      decision_owner: "CLIENT",
      impact_level: "LOW",
      is_future_phase: true,
    },
  ];
  const record = {
    project_id: "proj-mfg",
    name: "Manufacturing Operations",
    schema_version: 1,
    updated_at: "2026-12-13T15:00:00.000Z",
    original_request: orig,
    latest_clarification_response: null,
    previous_project_snapshot: null,
    current_project_snapshot: {
      analysis: {
        original_request: orig,
        requirements,
        clarification_questions: [
          {
            id: "q-perf",
            question: "What response-time target applies to work-order status updates?",
            target_item_id: "req-perf",
            target_status: "UNCLEAR",
            rationale: "Avoid production delays.",
            impact_level: "MEDIUM",
          },
          {
            id: "q-p2",
            question: "Should predictive analytics be scoped now?",
            target_item_id: "req-p2-oee",
            target_status: "UNCLEAR",
            rationale: "Deferred item should be filtered out.",
            impact_level: "LOW",
          },
        ],
        conflicts: [],
        prioritized_decisions: [],
        project_brief: {
          summary: "Confirmed shop-floor work orders; 1 active open item.",
          confirmed_scope: ["Shop-Floor Work Orders: Operators manage work orders."],
          unresolved_decisions: ["Line Telemetry Speed — [To be confirmed]: Clarify line status latency expectations."],
          future_phase_scope: ["Predictive Analytics Dashboard — [Deferred to future phase]: Forecast downtime in Phase 2."],
          deliverables: [
            {
              id: "del-1",
              title: "Shop-Floor Work Orders",
              description: "Build work-order workflow.",
              source_requirement_id: "req-ops",
              completed: false,
            },
          ],
          rendered_markdown: "# Project Brief\n\n## Future-Phase Scope Notes\n- Predictive Analytics Dashboard",
        },
        warnings: [],
      },
      brief_draft: "# Project Brief\n\n## Future-Phase Scope Notes\n- Predictive Analytics Dashboard",
      deliverable_checks_by_req_id: { "req-ops": false },
    },
    change_summary: null,
    custom_tasks: [],
  };

  const md = formatWorkspaceExportMarkdown(record);
  const txt = formatWorkspaceExportText(record);
  for (const out of [md, txt]) {
    assert.match(out, /Future-Phase Scope Notes/);
    assert.match(out, /Predictive Analytics Dashboard(?:\*\*)? — \[Deferred to future phase\]/);
    assert.match(out, /Predictive analytics will be Phase 2\./);
    assert.doesNotMatch(out, /Should predictive analytics be scoped now/);
  }
  const openMdSection = md.split("## Open Client Decisions & Risks")[1].split("## Future-Phase Scope Notes")[0];
  assert.match(openMdSection, /Line Telemetry Speed/);
  assert.doesNotMatch(openMdSection, /Predictive Analytics Dashboard/);
});

test("workspace exports include Superseded / Removed items and omit empty question section in TXT", () => {
  const orig = "Internal portal for shifts. SMS alerts removed.";
  const settledRecord = {
    project_id: "proj-settled",
    name: "Settled Portal",
    schema_version: 1,
    updated_at: "2026-12-13T16:00:00.000Z",
    original_request: orig,
    latest_clarification_response: "No SMS alerts.",
    previous_project_snapshot: null,
    current_project_snapshot: {
      analysis: {
        original_request: orig,
        requirements: [
          {
            id: "req-shifts",
            title: "Shift Tracking",
            description: "Track operator shifts.",
            status: "CONFIRMED",
            evidence_quote: "Internal portal for shifts.",
            evidence_status: "VERIFIED",
            decision_owner: "CLIENT",
          },
          {
            id: "req-sms",
            title: "SMS Alerts",
            description: "Removed from scope.",
            status: "CONFIRMED",
            evidence_quote: "SMS alerts removed.",
            evidence_status: "VERIFIED",
            change_status: "SUPERSEDED",
            decision_owner: "CLIENT",
          },
        ],
        clarification_questions: [],
        conflicts: [],
        prioritized_decisions: [],
        project_brief: {
          summary: "Confirmed Shift Tracking.",
          confirmed_scope: ["Shift Tracking: Track operator shifts."],
          unresolved_decisions: [],
          superseded_scope: ["SMS Alerts: Removed from scope."],
          deliverables: [
            {
              id: "del-1",
              title: "Shift Tracking",
              description: "Deliver shift tracking module.",
              source_requirement_id: "req-shifts",
              completed: false,
            },
          ],
          rendered_markdown: "# Project Brief\n\n## Superseded or Removed from Scope\n- SMS Alerts: Removed from scope.",
        },
        warnings: [],
      },
      brief_draft: "# Custom User Brief Draft\n\nPreserved user text.",
      deliverable_checks_by_req_id: { "req-shifts": false },
    },
    change_summary: null,
    custom_tasks: [],
  };

  const md = formatWorkspaceExportMarkdown(settledRecord);
  const txt = formatWorkspaceExportText(settledRecord);

  // Both exports preserve custom brief_draft AND render Superseded section
  assert.match(md, /# Custom User Brief Draft/);
  assert.match(txt, /# Custom User Brief Draft/);
  assert.match(md, /## Superseded or Removed from Scope/);
  assert.match(md, /SMS Alerts\*\* — \[Superseded \/ Removed\]/);
  assert.match(txt, /Superseded or Removed from Scope:/);
  assert.match(txt, /SMS Alerts — \[Superseded \/ Removed\]/);

  // Neither Markdown nor TXT displays an unnecessary empty Clarification Questions section
  assert.doesNotMatch(md, /## Client Clarification Questions/);
  assert.doesNotMatch(txt, /No clarification questions are needed for this request\./);
});
