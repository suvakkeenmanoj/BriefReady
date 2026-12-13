import type {
  AnalysisResponse,
  ClarificationSummary,
  CustomChecklistItem,
  DeliverableItem,
  ProjectSnapshotState,
  StoredProjectRecord,
} from "@/types/brief";

export const PROJECT_STORAGE_SCHEMA_VERSION = 1;
export const PROJECT_STORAGE_DB_NAME = "briefready_workspace";
export const PROJECT_STORAGE_DISCLOSURE =
  "Stored locally in this browser (device-specific, unencrypted, not a cloud backup, and not a security boundary).";

const PROJECTS_STORE = "projects";
const META_STORE = "meta";
const ACTIVE_PROJECT_META_KEY = "active_project_id";

export type ProjectStorageErrorCode =
  | "storage_unavailable"
  | "quota_exceeded"
  | "transaction_failed"
  | "not_found"
  | "validation_error";

export class ProjectStorageError extends Error {
  readonly code: ProjectStorageErrorCode;

  constructor(code: ProjectStorageErrorCode, message: string) {
    super(message);
    this.name = "ProjectStorageError";
    this.code = code;
  }
}

export interface ProjectStorageDriver {
  listProjects(): Promise<StoredProjectRecord[]>;
  getProject(projectId: string): Promise<StoredProjectRecord | null>;
  getActiveProjectId(): Promise<string | null>;
  putProject(record: StoredProjectRecord, options?: { setActive?: boolean }): Promise<void>;
  setActiveProjectId(projectId: string | null): Promise<void>;
  deleteProject(projectId: string, nextActiveProjectId: string | null): Promise<void>;
}

function cloneValue<T>(value: T): T {
  return structuredClone(value);
}

function generateId(prefix: string): string {
  if (typeof globalThis.crypto !== "undefined" && typeof globalThis.crypto.randomUUID === "function") {
    return `${prefix}-${globalThis.crypto.randomUUID()}`;
  }
  const randomSuffix = Math.random().toString(36).slice(2, 10);
  return `${prefix}-${Date.now().toString(36)}-${randomSuffix}`;
}

function sanitizeStoredProject(record: StoredProjectRecord): StoredProjectRecord {
  const sanitized: StoredProjectRecord = {
    project_id: record.project_id,
    name: record.name,
    schema_version: record.schema_version,
    updated_at: record.updated_at,
    original_request: record.original_request,
    latest_clarification_response: record.latest_clarification_response,
    previous_project_snapshot: record.previous_project_snapshot
      ? cloneValue(record.previous_project_snapshot)
      : null,
    current_project_snapshot: record.current_project_snapshot
      ? cloneValue(record.current_project_snapshot)
      : null,
    change_summary: record.change_summary ? cloneValue(record.change_summary) : null,
    custom_tasks: record.custom_tasks.map((task) => ({
      id: task.id,
      title: task.title,
      description: task.description,
      completed: task.completed,
      created_at: task.created_at,
    })),
  };
  return sanitized;
}

export function applyDeliverableChecksToAnalysis(
  analysis: AnalysisResponse,
  checksByReqId: Readonly<Record<string, boolean>>
): {
  analysis: AnalysisResponse;
  deliverable_checks_by_req_id: Record<string, boolean>;
} {
  const nextChecks: Record<string, boolean> = {};
  const nextDeliverables: DeliverableItem[] = analysis.project_brief.deliverables.map((item) => {
    const preserved =
      Object.prototype.hasOwnProperty.call(checksByReqId, item.source_requirement_id)
        ? Boolean(checksByReqId[item.source_requirement_id])
        : Boolean(item.completed);
    nextChecks[item.source_requirement_id] = preserved;
    return {
      ...item,
      completed: preserved,
    };
  });

  return {
    analysis: {
      ...cloneValue(analysis),
      project_brief: {
        ...cloneValue(analysis.project_brief),
        deliverables: nextDeliverables,
      },
    },
    deliverable_checks_by_req_id: nextChecks,
  };
}

function buildChecksMapFromDeliverables(
  deliverables: readonly DeliverableItem[]
): Record<string, boolean> {
  const map: Record<string, boolean> = {};
  for (const item of deliverables) {
    map[item.source_requirement_id] = Boolean(item.completed);
  }
  return map;
}

function sortProjectsByRecency(records: StoredProjectRecord[]): StoredProjectRecord[] {
  return [...records].sort((a, b) => b.updated_at.localeCompare(a.updated_at));
}

function isQuotaError(error: unknown): boolean {
  if (!error || typeof error !== "object") return false;
  const name = (error as { name?: unknown }).name;
  return name === "QuotaExceededError" || name === "NS_ERROR_DOM_QUOTA_REACHED";
}

function mapIndexedDbError(error: unknown, fallbackMessage: string): ProjectStorageError {
  if (error instanceof ProjectStorageError) {
    return error;
  }
  if (isQuotaError(error)) {
    return new ProjectStorageError(
      "quota_exceeded",
      "Browser storage quota was exceeded while saving your project workspace."
    );
  }
  return new ProjectStorageError("transaction_failed", fallbackMessage);
}

export class MemoryProjectStorageDriver implements ProjectStorageDriver {
  private readonly projects = new Map<string, StoredProjectRecord>();
  private activeProjectId: string | null = null;

  constructor(initialState?: {
    projects?: readonly StoredProjectRecord[];
    activeProjectId?: string | null;
  }) {
    if (initialState?.projects) {
      for (const project of initialState.projects) {
        const clean = sanitizeStoredProject(project);
        this.projects.set(clean.project_id, clean);
      }
    }
    this.activeProjectId = initialState?.activeProjectId ?? null;
  }

  async listProjects(): Promise<StoredProjectRecord[]> {
    return sortProjectsByRecency(Array.from(this.projects.values(), sanitizeStoredProject));
  }

  async getProject(projectId: string): Promise<StoredProjectRecord | null> {
    const found = this.projects.get(projectId);
    return found ? sanitizeStoredProject(found) : null;
  }

  async getActiveProjectId(): Promise<string | null> {
    return this.activeProjectId;
  }

  async putProject(record: StoredProjectRecord, options?: { setActive?: boolean }): Promise<void> {
    const clean = sanitizeStoredProject(record);
    this.projects.set(clean.project_id, clean);
    if (options?.setActive) {
      this.activeProjectId = clean.project_id;
    }
  }

  async setActiveProjectId(projectId: string | null): Promise<void> {
    this.activeProjectId = projectId;
  }

  async deleteProject(projectId: string, nextActiveProjectId: string | null): Promise<void> {
    this.projects.delete(projectId);
    this.activeProjectId = nextActiveProjectId;
  }
}

export class IndexedDbProjectDriver implements ProjectStorageDriver {
  private readonly factory: IDBFactory;
  private readonly dbName: string;

  constructor(factory?: IDBFactory, dbName: string = PROJECT_STORAGE_DB_NAME) {
    const resolvedFactory =
      factory ?? (typeof globalThis.indexedDB !== "undefined" ? globalThis.indexedDB : undefined);
    if (!resolvedFactory) {
      throw new ProjectStorageError(
        "storage_unavailable",
        "Browser IndexedDB storage is unavailable in this environment."
      );
    }
    this.factory = resolvedFactory;
    this.dbName = dbName;
  }

  private openDatabase(): Promise<IDBDatabase> {
    return new Promise((resolve, reject) => {
      let request: IDBOpenDBRequest;
      try {
        request = this.factory.open(this.dbName, PROJECT_STORAGE_SCHEMA_VERSION);
      } catch (error) {
        reject(
          new ProjectStorageError(
            "storage_unavailable",
            error instanceof Error ? error.message : "Unable to open IndexedDB workspace."
          )
        );
        return;
      }

      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains(PROJECTS_STORE)) {
          db.createObjectStore(PROJECTS_STORE, { keyPath: "project_id" });
        }
        if (!db.objectStoreNames.contains(META_STORE)) {
          db.createObjectStore(META_STORE);
        }
      };

      request.onsuccess = () => resolve(request.result);
      request.onerror = () =>
        reject(
          mapIndexedDbError(
            request.error,
            "Failed to open browser IndexedDB workspace."
          )
        );
    });
  }

  private async withDb<T>(fn: (db: IDBDatabase) => Promise<T>): Promise<T> {
    const db = await this.openDatabase();
    try {
      return await fn(db);
    } finally {
      db.close();
    }
  }

  private requestToPromise<T>(request: IDBRequest<T>, errorMessage: string): Promise<T> {
    return new Promise((resolve, reject) => {
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(mapIndexedDbError(request.error, errorMessage));
    });
  }

  private transactionToPromise(tx: IDBTransaction, errorMessage: string): Promise<void> {
    return new Promise((resolve, reject) => {
      tx.oncomplete = () => resolve();
      tx.onabort = () => reject(mapIndexedDbError(tx.error, errorMessage));
      tx.onerror = () => reject(mapIndexedDbError(tx.error, errorMessage));
    });
  }

  async listProjects(): Promise<StoredProjectRecord[]> {
    return this.withDb(async (db) => {
      const tx = db.transaction([PROJECTS_STORE], "readonly");
      const store = tx.objectStore(PROJECTS_STORE);
      const raw = await this.requestToPromise<StoredProjectRecord[]>(
        store.getAll(),
        "Failed to list saved projects."
      );
      return sortProjectsByRecency(raw.map(sanitizeStoredProject));
    });
  }

  async getProject(projectId: string): Promise<StoredProjectRecord | null> {
    return this.withDb(async (db) => {
      const tx = db.transaction([PROJECTS_STORE], "readonly");
      const store = tx.objectStore(PROJECTS_STORE);
      const found = await this.requestToPromise<StoredProjectRecord | undefined>(
        store.get(projectId),
        "Failed to read project record."
      );
      return found ? sanitizeStoredProject(found) : null;
    });
  }

  async getActiveProjectId(): Promise<string | null> {
    return this.withDb(async (db) => {
      const tx = db.transaction([META_STORE], "readonly");
      const meta = tx.objectStore(META_STORE);
      const val = await this.requestToPromise<unknown>(
        meta.get(ACTIVE_PROJECT_META_KEY),
        "Failed to read active workspace selection."
      );
      return typeof val === "string" && val.trim() ? val : null;
    });
  }

  async putProject(record: StoredProjectRecord, options?: { setActive?: boolean }): Promise<void> {
    const clean = sanitizeStoredProject(record);
    await this.withDb(async (db) => {
      const storeNames = options?.setActive
        ? [PROJECTS_STORE, META_STORE]
        : [PROJECTS_STORE];
      const tx = db.transaction(storeNames, "readwrite");
      const done = this.transactionToPromise(tx, "Failed to persist project snapshot.");
      tx.objectStore(PROJECTS_STORE).put(clean);
      if (options?.setActive) {
        tx.objectStore(META_STORE).put(clean.project_id, ACTIVE_PROJECT_META_KEY);
      }
      await done;
    });
  }

  async setActiveProjectId(projectId: string | null): Promise<void> {
    await this.withDb(async (db) => {
      const tx = db.transaction([META_STORE], "readwrite");
      const done = this.transactionToPromise(tx, "Failed to update active workspace.");
      const meta = tx.objectStore(META_STORE);
      if (projectId === null) {
        meta.delete(ACTIVE_PROJECT_META_KEY);
      } else {
        meta.put(projectId, ACTIVE_PROJECT_META_KEY);
      }
      await done;
    });
  }

  async deleteProject(projectId: string, nextActiveProjectId: string | null): Promise<void> {
    await this.withDb(async (db) => {
      const tx = db.transaction([PROJECTS_STORE, META_STORE], "readwrite");
      const done = this.transactionToPromise(tx, "Failed to delete project from workspace.");
      tx.objectStore(PROJECTS_STORE).delete(projectId);
      const meta = tx.objectStore(META_STORE);
      if (nextActiveProjectId === null) {
        meta.delete(ACTIVE_PROJECT_META_KEY);
      } else {
        meta.put(nextActiveProjectId, ACTIVE_PROJECT_META_KEY);
      }
      await done;
    });
  }
}

export interface ProjectRepository {
  listProjects(): Promise<StoredProjectRecord[]>;
  getProject(projectId: string): Promise<StoredProjectRecord | null>;
  hydrateWorkspace(): Promise<{
    projects: StoredProjectRecord[];
    activeProject: StoredProjectRecord | null;
  }>;
  createProject(name: string, initialOriginalRequest?: string): Promise<StoredProjectRecord>;
  renameProject(projectId: string, nextName: string): Promise<StoredProjectRecord>;
  deleteProject(projectId: string): Promise<string | null>;
  switchActiveProject(projectId: string): Promise<StoredProjectRecord>;
  getActiveProject(): Promise<StoredProjectRecord | null>;
  commitAnalysisSnapshot(
    projectId: string,
    nextAnalysis: AnalysisResponse,
    options?: {
      latestClarificationResponse?: string | null;
      briefDraft?: string;
      changeSummary?: ClarificationSummary | null;
      customTasks?: readonly CustomChecklistItem[];
    }
  ): Promise<StoredProjectRecord>;
  saveDraftEdits(
    projectId: string,
    updates: {
      briefDraft?: string;
      deliverableChecksByReqId?: Readonly<Record<string, boolean>>;
    }
  ): Promise<StoredProjectRecord>;
  saveCustomTasks(
    projectId: string,
    customTasks: readonly CustomChecklistItem[]
  ): Promise<StoredProjectRecord>;
  importProjectRecord(
    record: StoredProjectRecord,
    mode: "create_copy" | "replace"
  ): Promise<StoredProjectRecord>;
}

function buildCopyIdAndName(
  imported: StoredProjectRecord,
  existingIds: ReadonlySet<string>,
  existingNames: ReadonlySet<string>
): { projectId: string; name: string } {
  let nextId = imported.project_id;
  if (existingIds.has(nextId)) {
    nextId = generateId("proj");
  }

  let candidateName = `${imported.name} (Imported)`;
  let counter = 2;
  while (existingNames.has(candidateName.toLowerCase())) {
    candidateName = `${imported.name} (Imported ${counter})`;
    counter += 1;
  }

  return { projectId: nextId, name: candidateName };
}

export function createProjectRepository(options?: {
  driver?: ProjectStorageDriver;
  indexedDbFactory?: IDBFactory;
  dbName?: string;
}): ProjectRepository {
  const driver =
    options?.driver ?? new IndexedDbProjectDriver(options?.indexedDbFactory, options?.dbName);

  async function requireProject(projectId: string): Promise<StoredProjectRecord> {
    const found = await driver.getProject(projectId);
    if (!found) {
      throw new ProjectStorageError(
        "not_found",
        `Project '${projectId}' was not found in local workspace storage.`
      );
    }
    return found;
  }

  return {
    async listProjects(): Promise<StoredProjectRecord[]> {
      return driver.listProjects();
    },

    async getProject(projectId: string): Promise<StoredProjectRecord | null> {
      return driver.getProject(projectId);
    },

    async hydrateWorkspace(): Promise<{
      projects: StoredProjectRecord[];
      activeProject: StoredProjectRecord | null;
    }> {
      const [projects, activeId] = await Promise.all([
        driver.listProjects(),
        driver.getActiveProjectId(),
      ]);
      const matched = activeId
        ? projects.find((proj) => proj.project_id === activeId) ?? projects[0] ?? null
        : projects[0] ?? null;
      return { projects, activeProject: matched };
    },

    async createProject(
      name: string,
      initialOriginalRequest: string = ""
    ): Promise<StoredProjectRecord> {
      const trimmedName = name.trim();
      if (!trimmedName) {
        throw new ProjectStorageError("validation_error", "Project name cannot be empty.");
      }

      const now = new Date().toISOString();
      const record: StoredProjectRecord = {
        project_id: generateId("proj"),
        name: trimmedName,
        schema_version: PROJECT_STORAGE_SCHEMA_VERSION,
        updated_at: now,
        original_request: initialOriginalRequest,
        latest_clarification_response: null,
        previous_project_snapshot: null,
        current_project_snapshot: null,
        change_summary: null,
        custom_tasks: [],
      };
      await driver.putProject(record, { setActive: true });
      return sanitizeStoredProject(record);
    },

    async renameProject(projectId: string, nextName: string): Promise<StoredProjectRecord> {
      const trimmedName = nextName.trim();
      if (!trimmedName) {
        throw new ProjectStorageError("validation_error", "Project name cannot be empty.");
      }
      const existing = await requireProject(projectId);
      const updated: StoredProjectRecord = {
        ...existing,
        name: trimmedName,
        updated_at: new Date().toISOString(),
      };
      await driver.putProject(updated);
      return sanitizeStoredProject(updated);
    },

    async deleteProject(projectId: string): Promise<string | null> {
      const existing = await requireProject(projectId);
      const [allProjects, activeId] = await Promise.all([
        driver.listProjects(),
        driver.getActiveProjectId(),
      ]);
      const remaining = allProjects.filter((p) => p.project_id !== existing.project_id);
      const nextActiveId =
        activeId === existing.project_id
          ? remaining[0]?.project_id ?? null
          : activeId;
      await driver.deleteProject(existing.project_id, nextActiveId);
      return nextActiveId;
    },

    async switchActiveProject(projectId: string): Promise<StoredProjectRecord> {
      const found = await requireProject(projectId);
      await driver.setActiveProjectId(found.project_id);
      return found;
    },

    async getActiveProject(): Promise<StoredProjectRecord | null> {
      const projects = await driver.listProjects();
      if (projects.length === 0) return null;
      const activeId = await driver.getActiveProjectId();
      if (activeId) {
        const matched = projects.find((proj) => proj.project_id === activeId);
        if (matched) return matched;
      }
      return projects[0];
    },

    async commitAnalysisSnapshot(
      projectId: string,
      nextAnalysis: AnalysisResponse,
      commitOptions?: {
        latestClarificationResponse?: string | null;
        briefDraft?: string;
        changeSummary?: ClarificationSummary | null;
        customTasks?: readonly CustomChecklistItem[];
      }
    ): Promise<StoredProjectRecord> {
      const existing = await requireProject(projectId);

      // Baseline original_request becomes immutable once initial analysis exists
      const hasInitialAnalysis = existing.current_project_snapshot !== null;
      if (
        hasInitialAnalysis &&
        existing.original_request &&
        nextAnalysis.original_request !== existing.original_request
      ) {
        throw new ProjectStorageError(
          "validation_error",
          "Cannot overwrite baseline original_request after initial analysis is established."
        );
      }

      const priorSnapshot = existing.current_project_snapshot
        ? cloneValue(existing.current_project_snapshot)
        : null;
      const priorChecks = priorSnapshot
        ? priorSnapshot.deliverable_checks_by_req_id
        : {};

      const { analysis: syncedAnalysis, deliverable_checks_by_req_id } =
        applyDeliverableChecksToAnalysis(nextAnalysis, priorChecks);

      const nextSnapshot: ProjectSnapshotState = {
        analysis: syncedAnalysis,
        brief_draft: commitOptions?.briefDraft ?? syncedAnalysis.project_brief.rendered_markdown,
        deliverable_checks_by_req_id,
      };

      const nextClarification =
        commitOptions?.latestClarificationResponse !== undefined
          ? commitOptions.latestClarificationResponse
          : syncedAnalysis.latest_clarification_response !== undefined
            ? syncedAnalysis.latest_clarification_response
            : existing.latest_clarification_response;

      const nextSummary =
        commitOptions?.changeSummary !== undefined
          ? commitOptions.changeSummary
          : syncedAnalysis.clarification_summary ?? null;

      const updated: StoredProjectRecord = {
        ...existing,
        updated_at: new Date().toISOString(),
        original_request: hasInitialAnalysis
          ? existing.original_request
          : syncedAnalysis.original_request,
        latest_clarification_response: nextClarification ?? null,
        previous_project_snapshot: priorSnapshot,
        current_project_snapshot: nextSnapshot,
        change_summary: nextSummary ? cloneValue(nextSummary) : null,
        custom_tasks: commitOptions?.customTasks
          ? commitOptions.customTasks.map((t) => ({ ...t }))
          : existing.custom_tasks.map((t) => ({ ...t })),
      };

      await driver.putProject(updated, { setActive: true });
      return sanitizeStoredProject(updated);
    },

    async saveDraftEdits(
      projectId: string,
      updates: {
        briefDraft?: string;
        deliverableChecksByReqId?: Readonly<Record<string, boolean>>;
      }
    ): Promise<StoredProjectRecord> {
      const existing = await requireProject(projectId);
      if (!existing.current_project_snapshot) {
        throw new ProjectStorageError(
          "validation_error",
          "Cannot save brief or deliverable edits before an initial analysis exists."
        );
      }

      const snap = cloneValue(existing.current_project_snapshot);
      if (updates.briefDraft !== undefined) {
        snap.brief_draft = updates.briefDraft;
      }
      if (updates.deliverableChecksByReqId !== undefined) {
        const synced = applyDeliverableChecksToAnalysis(
          snap.analysis,
          updates.deliverableChecksByReqId
        );
        snap.analysis = synced.analysis;
        snap.deliverable_checks_by_req_id = synced.deliverable_checks_by_req_id;
      } else {
        snap.deliverable_checks_by_req_id = buildChecksMapFromDeliverables(
          snap.analysis.project_brief.deliverables
        );
      }

      const updated: StoredProjectRecord = {
        ...existing,
        updated_at: new Date().toISOString(),
        current_project_snapshot: snap,
      };
      await driver.putProject(updated);
      return sanitizeStoredProject(updated);
    },

    async saveCustomTasks(
      projectId: string,
      customTasks: readonly CustomChecklistItem[]
    ): Promise<StoredProjectRecord> {
      const existing = await requireProject(projectId);
      const updated: StoredProjectRecord = {
        ...existing,
        updated_at: new Date().toISOString(),
        custom_tasks: customTasks.map((t) => ({
          id: t.id,
          title: t.title,
          description: t.description,
          completed: Boolean(t.completed),
          created_at: t.created_at,
        })),
      };
      await driver.putProject(updated);
      return sanitizeStoredProject(updated);
    },

    async importProjectRecord(
      record: StoredProjectRecord,
      mode: "create_copy" | "replace"
    ): Promise<StoredProjectRecord> {
      const existingProjects = await driver.listProjects();
      let prepared = sanitizeStoredProject(record);
      if (mode === "create_copy") {
        const existingIds = new Set(existingProjects.map((p) => p.project_id));
        const existingNames = new Set(existingProjects.map((p) => p.name.toLowerCase()));
        const { projectId, name } = buildCopyIdAndName(prepared, existingIds, existingNames);
        prepared = {
          ...prepared,
          project_id: projectId,
          name,
          updated_at: new Date().toISOString(),
        };
      }
      await driver.putProject(prepared, { setActive: true });
      return sanitizeStoredProject(prepared);
    },
  };
}
