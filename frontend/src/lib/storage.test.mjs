import assert from "node:assert/strict";
import test from "node:test";
import {
  IndexedDbProjectDriver,
  MemoryProjectStorageDriver,
  PROJECT_STORAGE_DISCLOSURE,
  PROJECT_STORAGE_SCHEMA_VERSION,
  ProjectStorageError,
  createProjectRepository,
} from "./storage.ts";

function makeAnalysis(originalRequest, options = {}) {
  const deliverables = options.deliverables ?? [
    {
      id: "del-1",
      title: "Online Payments",
      description: "Accept UPI and cards.",
      source_requirement_id: "req-online",
      completed: false,
    },
    {
      id: "del-2",
      title: "Cash on Delivery",
      description: "Accept COD.",
      source_requirement_id: "req-cod",
      completed: false,
    },
  ];

  return {
    original_request: originalRequest,
    requirements: options.requirements ?? [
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
            start_offset: 10,
            end_offset: 25,
            verification_status: "VERIFIED",
          },
        ],
        evidence_note: null,
        change_status: options.changeStatus ?? "UNCHANGED",
      },
    ],
    clarification_questions: [],
    conflicts: [],
    prioritized_decisions: [],
    project_brief: {
      summary: "Confirmed brief summary.",
      confirmed_scope: ["Online Payments: Accept UPI and cards."],
      unresolved_decisions: [],
      deliverables,
      rendered_markdown: options.markdown ?? "# Project Brief\n\n## Confirmed Scope\n- Online Payments",
    },
    warnings: [],
    latest_clarification_response: options.latestClarification ?? null,
    clarification_summary: options.clarificationSummary ?? null,
  };
}

function createMockIndexedDbFactory(opts = {}) {
  const storesData = {
    projects: new Map(),
    meta: new Map(),
  };
  let failOnTxStores = null;
  let quotaErrorMode = false;

  const factory = {
    setFailNextTransaction(storeList, quota = false) {
      failOnTxStores = storeList;
      quotaErrorMode = quota;
    },
    dumpStores() {
      return {
        projects: new Map(storesData.projects),
        meta: new Map(storesData.meta),
      };
    },
    open() {
      const request = {
        result: null,
        error: null,
        onupgradeneeded: null,
        onsuccess: null,
        onerror: null,
      };
      queueMicrotask(() => {
        const db = {
          objectStoreNames: {
            contains(name) {
              return name === "projects" || name === "meta";
            },
          },
          createObjectStore() {
            return {};
          },
          close() {},
          transaction(storeNames) {
            const names = Array.isArray(storeNames) ? storeNames : [storeNames];
            const tx = {
              error: null,
              oncomplete: null,
              onabort: null,
              onerror: null,
              objectStore(storeName) {
                if (!names.includes(storeName)) {
                  throw new Error(`Store ${storeName} not in transaction`);
                }
                return {
                  getAll() {
                    const req = { result: null, error: null, onsuccess: null, onerror: null };
                    queueMicrotask(() => {
                      req.result = Array.from(storesData[storeName].values()).map((v) =>
                        structuredClone(v)
                      );
                      req.onsuccess?.();
                    });
                    return req;
                  },
                  get(key) {
                    const req = { result: null, error: null, onsuccess: null, onerror: null };
                    queueMicrotask(() => {
                      req.result = structuredClone(storesData[storeName].get(key));
                      req.onsuccess?.();
                    });
                    return req;
                  },
                  put(value, explicitKey) {
                    const key = storeName === "projects" ? value.project_id : explicitKey;
                    pendingOps.push(() => storesData[storeName].set(key, structuredClone(value)));
                  },
                  delete(key) {
                    pendingOps.push(() => storesData[storeName].delete(key));
                  },
                };
              },
            };
            const pendingOps = [];
            queueMicrotask(() => {
              if (
                failOnTxStores &&
                failOnTxStores.every((s) => names.includes(s))
              ) {
                failOnTxStores = null;
                tx.error = quotaErrorMode
                  ? Object.assign(new Error("Quota exceeded"), { name: "QuotaExceededError" })
                  : new Error("Simulated abort");
                quotaErrorMode = false;
                tx.onabort?.();
                return;
              }
              for (const op of pendingOps) {
                op();
              }
              tx.oncomplete?.();
            });
            return tx;
          },
        };
        if (opts.failOpen) {
          request.error = new Error("IDB open failed");
          request.onerror?.();
          return;
        }
        request.result = db;
        request.onupgradeneeded?.();
        request.onsuccess?.();
      });
      return request;
    },
  };

  return factory;
}

test("multi-project CRUD, isolation, refresh survival, minimal snapshot, and atomic failure preservation", async () => {
  const sharedDriver = new MemoryProjectStorageDriver();
  const repo = createProjectRepository({ driver: sharedDriver });

  const projA = await repo.createProject("Storefront Alpha", "Build storefront Alpha with online payments and COD.");
  const projB = await repo.createProject("Clinic Beta", "Build clinic booking portal Beta.");

  assert.equal(projA.schema_version, PROJECT_STORAGE_SCHEMA_VERSION);
  assert.match(PROJECT_STORAGE_DISCLOSURE, /not a security boundary/i);

  const initAnalysisA = makeAnalysis(projA.original_request);
  await repo.commitAnalysisSnapshot(projA.project_id, initAnalysisA);
  // Check off Online Payments deliverable before clarification drops COD
  await repo.saveDraftEdits(projA.project_id, {
    briefDraft: "# Edited Brief Alpha",
    deliverableChecksByReqId: { "req-online": true, "req-cod": false },
  });

  const customTask = {
    id: "custom-1",
    title: "Confirm webhook secret",
    description: "Store in server env.",
    completed: true,
    created_at: "2026-12-12T10:00:00.000Z",
  };
  await repo.saveCustomTasks(projA.project_id, [customTask]);

  // Commit sequential clarifications C1 -> C2 -> C3 and verify minimal snapshot keys only
  for (const turnText of [
    "No COD; online only.",
    "Deploy on AWS Mumbai.",
    "Add order invoice CSV export.",
  ]) {
    const nextAnalysis = makeAnalysis(projA.original_request, {
      latestClarification: turnText,
      markdown: `# Brief updated: ${turnText}`,
      deliverables: [
        {
          id: "del-1",
          title: "Online Payments",
          description: "Online only.",
          source_requirement_id: "req-online",
          completed: false,
        },
      ],
      clarificationSummary: {
        answered_count: 1,
        partially_answered_count: 0,
        unanswered_count: 0,
        superseded_count: 1,
        new_requirements: [],
        changed_requirements: ["Online Payments"],
        superseded_requirements: ["Cash on Delivery"],
        question_resolutions: [],
        requirement_changes: [],
        concise_summary: `Applied: ${turnText}`,
      },
    });
    await repo.commitAnalysisSnapshot(projA.project_id, nextAnalysis);
  }

  // Project B has completely isolated state
  const initAnalysisB = makeAnalysis(projB.original_request, {
    markdown: "# Clinic Beta Brief",
    deliverables: [],
  });
  await repo.commitAnalysisSnapshot(projB.project_id, initAnalysisB);

  // Switch active back to A, then simulate browser refresh with a brand new repository instance
  await repo.switchActiveProject(projA.project_id);
  const refreshedRepo = createProjectRepository({ driver: sharedDriver });
  const { projects, activeProject } = await refreshedRepo.hydrateWorkspace();

  assert.equal(projects.length, 2);
  assert.ok(activeProject);
  assert.equal(activeProject.project_id, projA.project_id);
  assert.equal(activeProject.latest_clarification_response, "Add order invoice CSV export.");
  assert.equal(
    activeProject.previous_project_snapshot?.analysis.latest_clarification_response,
    "Deploy on AWS Mumbai."
  );
  assert.equal(activeProject.current_project_snapshot?.deliverable_checks_by_req_id["req-online"], true);
  assert.equal(activeProject.current_project_snapshot?.analysis.project_brief.deliverables[0].completed, true);
  assert.equal(activeProject.custom_tasks.length, 1);
  assert.equal(activeProject.custom_tasks[0].title, "Confirm webhook secret");

  // Enforce minimal keys only (no unbounded transcript or history archive)
  assert.deepEqual(Object.keys(activeProject).sort(), [
    "change_summary",
    "current_project_snapshot",
    "custom_tasks",
    "latest_clarification_response",
    "name",
    "original_request",
    "previous_project_snapshot",
    "project_id",
    "schema_version",
    "updated_at",
  ]);
  assert.equal("conversation_history" in activeProject, false);
  assert.equal("change_history" in activeProject, false);

  // Attempting to overwrite baseline original_request after initial analysis fails without mutating snapshot
  await assert.rejects(
    () =>
      refreshedRepo.commitAnalysisSnapshot(
        projA.project_id,
        makeAnalysis("Tampered baseline text!")
      ),
    (err) => err instanceof ProjectStorageError && err.code === "validation_error"
  );
  const afterFailure = await refreshedRepo.getProject(projA.project_id);
  assert.equal(afterFailure?.original_request, projA.original_request);

  // Rename & delete switching
  const renamed = await refreshedRepo.renameProject(projB.project_id, "Clinic Beta v2");
  assert.equal(renamed.name, "Clinic Beta v2");
  const nextActiveAfterDelete = await refreshedRepo.deleteProject(projA.project_id);
  assert.equal(nextActiveAfterDelete, projB.project_id);
  assert.equal((await refreshedRepo.listProjects()).length, 1);
});

test("IndexedDbProjectDriver commits across ['projects', 'meta'] atomically and maps quota/abort safely", async () => {
  const mockIdb = createMockIndexedDbFactory();
  const driver = new IndexedDbProjectDriver(mockIdb);
  const repo = createProjectRepository({ driver });

  const p1 = await repo.createProject("IDB Project One", "Build portal one with PostgreSQL.");
  const p2 = await repo.createProject("IDB Project Two", "Build portal two with SQLite.");

  const hydrated = await repo.hydrateWorkspace();
  assert.equal(hydrated.projects.length, 2);
  assert.equal(hydrated.activeProject?.project_id, p2.project_id);

  // Simulate atomic quota failure on multi-store transaction: active_project_id and projects stay intact
  await repo.switchActiveProject(p1.project_id);
  mockIdb.setFailNextTransaction(["projects", "meta"], true);
  await assert.rejects(
    () => repo.commitAnalysisSnapshot(p1.project_id, makeAnalysis(p1.original_request)),
    (err) => err instanceof ProjectStorageError && err.code === "quota_exceeded"
  );
  const afterQuotaErr = await repo.getProject(p1.project_id);
  assert.equal(afterQuotaErr?.current_project_snapshot, null);
  assert.equal((await repo.getActiveProject())?.project_id, p1.project_id);

  // Multi-store delete removes p1 and updates meta active_project_id to p2 atomically
  await repo.deleteProject(p1.project_id);
  const finalStores = mockIdb.dumpStores();
  assert.equal(finalStores.projects.has(p1.project_id), false);
  assert.equal(finalStores.meta.get("active_project_id"), p2.project_id);
});

test("commitAnalysisSnapshot preserves user-edited briefDraft when provided and refreshes unedited draft otherwise", async () => {
  const repo = createProjectRepository({ driver: new MemoryProjectStorageDriver() });
  const proj = await repo.createProject("FactoryFlow", "Build an internal plant portal.");
  await repo.commitAnalysisSnapshot(proj.project_id, makeAnalysis(proj.original_request, { markdown: "# Generated v1" }));

  // 1) User has custom edited draft -> explicit briefDraft preserves edits across clarification
  const withCustom = await repo.commitAnalysisSnapshot(
    proj.project_id,
    makeAnalysis(proj.original_request, { markdown: "# Generated v2", latestClarification: "Use office PCs." }),
    { briefDraft: "# My Custom Edited Brief" }
  );
  assert.equal(withCustom.current_project_snapshot?.brief_draft, "# My Custom Edited Brief");

  // 2) No custom briefDraft passed -> auto-updates brief_draft to latest generated Markdown
  const refreshed = await repo.commitAnalysisSnapshot(
    proj.project_id,
    makeAnalysis(proj.original_request, { markdown: "# Generated v3", latestClarification: "Add audit log." })
  );
  assert.equal(refreshed.current_project_snapshot?.brief_draft, "# Generated v3");
});
