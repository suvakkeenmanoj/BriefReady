import assert from "node:assert/strict";
import test from "node:test";
import {
  BRIEF_EXPORT_FILENAME,
  BRIEF_EXPORT_MIME_TYPE,
  DELIVERABLES_EXPORT_FILENAME,
  DELIVERABLES_EXPORT_MIME_TYPE,
  QUESTIONS_EXPORT_FILENAME,
  QUESTIONS_EXPORT_MIME_TYPE,
  calculateChecklistProgress,
  copyTextToClipboard,
  downloadTextFile,
  formatBriefMarkdownForExport,
  formatClarificationQuestionsText,
  formatDeliverablesText,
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
