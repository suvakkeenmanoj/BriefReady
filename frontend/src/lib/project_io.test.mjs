import assert from "node:assert/strict";
import test from "node:test";
import {
  MAX_PROJECT_IMPORT_BYTES,
  PROJECT_EXPORT_SCHEMA_VERSION,
  ProjectImportError,
  buildProjectExportFilename,
  inspectProjectIdCollision,
  parseAndValidateProjectImport,
  serializeProjectJson,
} from "./project_io.ts";
import {
  MemoryProjectStorageDriver,
  createProjectRepository,
} from "./storage.ts";

function buildValidStoredProject(projectId = "proj-roundtrip") {
  const orig = "Build an online shop with online payments and 5-day delivery.";
  return {
    project_id: projectId,
    name: "Online Shop",
    schema_version: PROJECT_EXPORT_SCHEMA_VERSION,
    updated_at: "2026-12-12T12:30:00.000Z",
    original_request: orig,
    latest_clarification_response: "Online payments only.",
    previous_project_snapshot: null,
    current_project_snapshot: {
      analysis: {
        original_request: orig,
        requirements: [
          {
            id: "req-online",
            title: "Online Payments",
            description: "Accept UPI and cards.",
            status: "CONFIRMED",
            evidence_quote: "online payments",
            evidence_status: "VERIFIED",
            evidence_items: [
              {
                source_id: "original_request",
                quote: "online payments",
                start_offset: 29,
                end_offset: 44,
                verification_status: "VERIFIED",
              },
            ],
            evidence_note: null,
            change_status: "UNCHANGED",
          },
        ],
        clarification_questions: [],
        conflicts: [],
        prioritized_decisions: [],
        project_brief: {
          summary: "Confirmed online payments.",
          confirmed_scope: ["Online Payments: Accept UPI and cards."],
          unresolved_decisions: [],
          deliverables: [
            {
              id: "del-1",
              title: "Online Payments",
              description: "Accept UPI and cards.",
              source_requirement_id: "req-online",
              completed: true,
            },
          ],
          rendered_markdown: "# Project Brief\n\n## Confirmed Scope\n- Online Payments",
        },
        warnings: [],
        latest_clarification_response: "Online payments only.",
      },
      brief_draft: "# Edited Brief",
      deliverable_checks_by_req_id: { "req-online": true },
    },
    change_summary: null,
    custom_tasks: [
      {
        id: "task-1",
        title: "Verify UPI merchant VPA",
        description: "Test sandbox VPA before production.",
        completed: false,
        created_at: "2026-12-12T12:00:00.000Z",
      },
    ],
  };
}

test("JSON export/import round-trips cleanly into clean storage without leaking secrets", async () => {
  const sourceProject = buildValidStoredProject("proj-clean-export");
  assert.equal(buildProjectExportFilename(sourceProject.name), "briefready-project-online-shop.json");

  const serialized = serializeProjectJson(sourceProject);
  const parsedEnvelope = JSON.parse(serialized);
  assert.equal(parsedEnvelope.schema_version, 1);
  assert.match(parsedEnvelope.storage_notice, /not a security boundary/i);
  assert.equal("conversation_history" in parsedEnvelope, false);

  const imported = parseAndValidateProjectImport(serialized);
  assert.equal(imported.project_id, "proj-clean-export");
  assert.equal(imported.custom_tasks.length, 1);
  assert.equal(imported.current_project_snapshot?.brief_draft, "# Edited Brief");

  const repo = createProjectRepository({ driver: new MemoryProjectStorageDriver() });
  const saved = await repo.importProjectRecord(imported, "replace");
  const hydrated = await repo.hydrateWorkspace();
  assert.equal(hydrated.projects.length, 1);
  assert.equal(hydrated.activeProject?.project_id, saved.project_id);
});

test("untrusted JSON import rejects oversized, malformed, prototype-polluted, unknown-key, wrong-version, and tampered payloads", async () => {
  const base = buildValidStoredProject();
  const repo = createProjectRepository({
    driver: new MemoryProjectStorageDriver({ projects: [base], activeProjectId: base.project_id }),
  });

  // 1. Over 1 MB payload rejected before JSON parse
  const oversized = JSON.stringify({ ...base, name: "A".repeat(MAX_PROJECT_IMPORT_BYTES + 100) });
  assert.throws(
    () => parseAndValidateProjectImport(oversized),
    (err) => err instanceof ProjectImportError && err.code === "payload_too_large"
  );

  // 2. Malformed JSON
  assert.throws(
    () => parseAndValidateProjectImport("{broken-json"),
    (err) => err instanceof ProjectImportError && err.code === "invalid_json"
  );

  // 3. Prototype pollution (__proto__, constructor, prototype)
  for (const dangerousPayload of [
    '{"__proto__":{"admin":true},"project_id":"x","name":"n","schema_version":1}',
    JSON.stringify({ ...base, current_project_snapshot: { ...base.current_project_snapshot, constructor: { evil: true } } }),
    JSON.stringify({ ...base, custom_tasks: [{ id: "t1", title: "x", description: "", completed: false, created_at: "t", prototype: {} }] }),
  ]) {
    assert.throws(
      () => parseAndValidateProjectImport(dangerousPayload),
      (err) => err instanceof ProjectImportError && err.code === "unsafe_payload"
    );
  }

  // 4. Unknown top-level key (e.g. injected chat archive)
  assert.throws(
    () =>
      parseAndValidateProjectImport(
        JSON.stringify({ ...base, conversation_history: [{ msg: "hi" }] })
      ),
    (err) => err instanceof ProjectImportError && err.code === "invalid_schema"
  );

  // 5. Unsupported schema_version
  assert.throws(
    () => parseAndValidateProjectImport(JSON.stringify({ ...base, schema_version: 2 })),
    (err) => err instanceof ProjectImportError && err.code === "unsupported_version"
  );

  // 6. Snapshot original_request mismatch
  const mismatchedBaseline = structuredClone(base);
  mismatchedBaseline.current_project_snapshot.analysis.original_request = "Different baseline!";
  assert.throws(
    () => parseAndValidateProjectImport(JSON.stringify(mismatchedBaseline)),
    (err) => err instanceof ProjectImportError && err.code === "invalid_schema"
  );

  // 7. Deliverable pointing to SUPERSEDED / missing requirement rejected
  const badDeliverable = structuredClone(base);
  badDeliverable.current_project_snapshot.analysis.requirements[0].change_status = "SUPERSEDED";
  assert.throws(
    () => parseAndValidateProjectImport(JSON.stringify(badDeliverable)),
    (err) => err instanceof ProjectImportError && err.code === "invalid_schema"
  );

  // Existing repository data remains 100% untouched after all rejected imports
  const preserved = await repo.listProjects();
  assert.equal(preserved.length, 1);
  assert.equal(preserved[0].project_id, base.project_id);
});

test("duplicate project_id collision detection supports safe copy import or explicit replacement", async () => {
  const existing = buildValidStoredProject("proj-dup");
  const repo = createProjectRepository({
    driver: new MemoryProjectStorageDriver({
      projects: [existing],
      activeProjectId: existing.project_id,
    }),
  });

  const incoming = buildValidStoredProject("proj-dup");
  incoming.name = "Online Shop";
  const incomingModified = {
    ...incoming,
    current_project_snapshot: {
      ...incoming.current_project_snapshot,
      brief_draft: "# Imported Edited Brief",
    },
  };

  const collision = inspectProjectIdCollision(incomingModified, await repo.listProjects());
  assert.equal(collision.hasCollision, true);
  assert.equal(collision.collidingProject?.project_id, "proj-dup");

  // Mode 1: Non-destructive import as copy leaves original intact
  const copied = await repo.importProjectRecord(incomingModified, "create_copy");
  assert.notEqual(copied.project_id, existing.project_id);
  assert.equal(copied.name, "Online Shop (Imported)");
  assert.equal((await repo.getProject(existing.project_id))?.current_project_snapshot?.brief_draft, "# Edited Brief");
  assert.equal((await repo.listProjects()).length, 2);

  // Mode 2: Explicit confirmed replacement overwrites matching ID
  const replaced = await repo.importProjectRecord(incomingModified, "replace");
  assert.equal(replaced.project_id, existing.project_id);
  assert.equal(replaced.current_project_snapshot?.brief_draft, "# Imported Edited Brief");
  assert.equal((await repo.listProjects()).length, 2);
});

test("JSON export/import preserves Wave 3 ownership and subfacet fields while accepting legacy M1-M3 imports", () => {
  // Legacy M1-M3 snapshot without decision_owner, parent_requirement_id, or subfacet_key
  const legacyRecord = buildValidStoredProject("proj-legacy-m3");
  const legacyParsed = parseAndValidateProjectImport(serializeProjectJson(legacyRecord));
  assert.equal(legacyParsed.project_id, "proj-legacy-m3");
  assert.equal(legacyParsed.current_project_snapshot?.analysis.requirements[0].decision_owner, undefined);

  // Wave 3 snapshot with parent_requirement_id, subfacet_key, and decision_owner on requirements and decisions
  const wave3Record = buildValidStoredProject("proj-wave3");
  wave3Record.current_project_snapshot.analysis.requirements.push({
    id: "req-sub-1",
    title: "Simple design",
    description: "Clarify desired visual simplicity.",
    status: "UNCLEAR",
    evidence_quote: "5-day delivery",
    evidence_status: "VERIFIED",
    evidence_note: null,
    evidence_items: [
      {
        source_id: "original_request",
        quote: "5-day delivery",
        start_offset: 46,
        end_offset: 60,
        verification_status: "VERIFIED",
      },
    ],
    parent_requirement_id: "req-1",
    subfacet_key: "design_simplicity",
    decision_owner: "CLIENT",
    impact_level: "LOW",
    is_future_phase: true,
  });
  wave3Record.current_project_snapshot.analysis.project_brief.future_phase_scope = [
    "Simple design — [Deferred to future phase]: Deferred item.",
  ];
  wave3Record.current_project_snapshot.analysis.prioritized_decisions = [
    {
      decision_id: "dec-1",
      target_type: "REQUIREMENT",
      target_id: "req-sub-1",
      title: "Simple design",
      target_status: "UNCLEAR",
      priority: "LOW",
      score: 2,
      factor_scores: {
        scope: 1,
        budget_cost: 0,
        timeline: 0,
        architecture: 0,
        operational_risk: 1,
        total_score: 2,
      },
      reason: "Aesthetic choice can be tuned during review.",
      risk_if_unresolved: "Can be decided during implementation.",
      dependency_notes: [],
      related_requirement_id: "req-sub-1",
      related_conflict_id: null,
      linked_question_id: null,
      dimension_id: null,
      rank: 1,
      decision_owner: "CLIENT",
    },
  ];

  const serialized = serializeProjectJson(wave3Record);
  const reimported = parseAndValidateProjectImport(serialized);
  const importedSubfacet = reimported.current_project_snapshot?.analysis.requirements[1];
  assert.equal(importedSubfacet?.parent_requirement_id, "req-1");
  assert.equal(importedSubfacet?.subfacet_key, "design_simplicity");
  assert.equal(importedSubfacet?.decision_owner, "CLIENT");
  assert.equal(importedSubfacet?.is_future_phase, true);
  assert.deepEqual(
    reimported.current_project_snapshot?.analysis.project_brief.future_phase_scope,
    ["Simple design — [Deferred to future phase]: Deferred item."]
  );
  assert.equal(
    reimported.current_project_snapshot?.analysis.prioritized_decisions?.[0]?.decision_owner,
    "CLIENT"
  );

  // Preserve canonical optional brief sections across JSON export/import
  wave3Record.current_project_snapshot.analysis.project_brief.superseded_scope = [
    "Cash on Delivery: Removed per client clarification.",
  ];
  wave3Record.current_project_snapshot.analysis.project_brief.developer_notes = [
    "[LOW] Session storage: Internal engineering choice.",
  ];
  wave3Record.current_project_snapshot.analysis.project_brief.client_clarification_questions = [
    "[HIGH — Target launch window] When does the bakery plan to launch?",
  ];
  const reimportedCanonical = parseAndValidateProjectImport(serializeProjectJson(wave3Record));
  assert.deepEqual(
    reimportedCanonical.current_project_snapshot?.analysis.project_brief.superseded_scope,
    ["Cash on Delivery: Removed per client clarification."]
  );
  assert.deepEqual(
    reimportedCanonical.current_project_snapshot?.analysis.project_brief.developer_notes,
    ["[LOW] Session storage: Internal engineering choice."]
  );
  assert.deepEqual(
    reimportedCanonical.current_project_snapshot?.analysis.project_brief.client_clarification_questions,
    ["[HIGH — Target launch window] When does the bakery plan to launch?"]
  );
});
