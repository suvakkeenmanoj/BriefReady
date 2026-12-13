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
  assert.doesNotMatch(txt, /Which cache eviction policy should the backend use\?/);
  assert.doesNotMatch(txt, /\bScore\b/i);
  assert.doesNotMatch(txt, /\b\d\/3\b/);
});
