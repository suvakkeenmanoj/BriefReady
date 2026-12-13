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
