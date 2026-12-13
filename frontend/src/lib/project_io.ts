import type {
  CustomChecklistItem,
  ExportedProjectEnvelope,
  ProjectSnapshotState,
  StoredProjectRecord,
} from "@/types/brief";
import {
  isAnalysisResponse,
  isClarificationSummary,
  isCustomChecklistItem,
} from "./api.ts";
import {
  PROJECT_STORAGE_DISCLOSURE,
  PROJECT_STORAGE_SCHEMA_VERSION,
} from "./storage.ts";

export const PROJECT_EXPORT_SCHEMA_VERSION = PROJECT_STORAGE_SCHEMA_VERSION;
export const MAX_PROJECT_IMPORT_BYTES = 1_048_576; // 1 MB hard pre-parse cap

const DANGEROUS_KEYS = new Set(["__proto__", "constructor", "prototype"]);

const ALLOWED_TOP_LEVEL_KEYS = new Set<string>([
  "project_id",
  "name",
  "schema_version",
  "updated_at",
  "original_request",
  "latest_clarification_response",
  "previous_project_snapshot",
  "current_project_snapshot",
  "change_summary",
  "custom_tasks",
  "exported_at",
  "storage_notice",
]);

const ALLOWED_SNAPSHOT_KEYS = new Set<string>([
  "analysis",
  "brief_draft",
  "deliverable_checks_by_req_id",
]);

const ALLOWED_CUSTOM_TASK_KEYS = new Set<string>([
  "id",
  "title",
  "description",
  "completed",
  "created_at",
]);

export class ProjectImportError extends Error {
  readonly code:
    | "payload_too_large"
    | "invalid_json"
    | "unsafe_payload"
    | "unsupported_version"
    | "invalid_schema";

  constructor(
    code:
      | "payload_too_large"
      | "invalid_json"
      | "unsafe_payload"
      | "unsupported_version"
      | "invalid_schema",
    message: string
  ) {
    super(message);
    this.name = "ProjectImportError";
    this.code = code;
  }
}

export interface ProjectCollisionInfo {
  hasCollision: boolean;
  collidingProject?: StoredProjectRecord;
  suggestedCopyId: string;
  suggestedCopyName: string;
}

function isPlainRecord(value: unknown): value is Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return false;
  }
  const proto = Object.getPrototypeOf(value);
  return proto === Object.prototype || proto === null;
}

function assertNoDangerousKeysDeep(node: unknown, depth: number = 0): void {
  if (depth > 40) {
    throw new ProjectImportError("invalid_schema", "Imported JSON nesting exceeds safe limits.");
  }
  if (Array.isArray(node)) {
    for (const item of node) {
      assertNoDangerousKeysDeep(item, depth + 1);
    }
    return;
  }
  if (typeof node === "object" && node !== null) {
    for (const key of Object.getOwnPropertyNames(node)) {
      if (DANGEROUS_KEYS.has(key)) {
        throw new ProjectImportError(
          "unsafe_payload",
          `Imported JSON contains forbidden property key '${key}'.`
        );
      }
      assertNoDangerousKeysDeep((node as Record<string, unknown>)[key], depth + 1);
    }
  }
}

function parseJsonSafely(rawJsonText: string): unknown {
  const byteLength = new TextEncoder().encode(rawJsonText).byteLength;
  if (byteLength > MAX_PROJECT_IMPORT_BYTES) {
    throw new ProjectImportError(
      "payload_too_large",
      `Imported file exceeds the ${MAX_PROJECT_IMPORT_BYTES.toLocaleString()} byte (1 MB) limit.`
    );
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(rawJsonText, (key, value) => {
      if (DANGEROUS_KEYS.has(key)) {
        throw new ProjectImportError(
          "unsafe_payload",
          `Imported JSON contains forbidden property key '${key}'.`
        );
      }
      return value;
    });
  } catch (error) {
    if (error instanceof ProjectImportError) {
      throw error;
    }
    throw new ProjectImportError(
      "invalid_json",
      "Imported file is not valid JSON."
    );
  }

  assertNoDangerousKeysDeep(parsed);
  return parsed;
}

function validateSnapshotState(
  rawSnapshot: unknown,
  fieldName: string,
  expectedOriginalRequest: string
): ProjectSnapshotState | null {
  if (rawSnapshot === null) {
    return null;
  }
  if (!isPlainRecord(rawSnapshot)) {
    throw new ProjectImportError("invalid_schema", `'${fieldName}' must be an object or null.`);
  }
  for (const key of Object.keys(rawSnapshot)) {
    if (!ALLOWED_SNAPSHOT_KEYS.has(key)) {
      throw new ProjectImportError(
        "invalid_schema",
        `'${fieldName}' contains unrecognized key '${key}'.`
      );
    }
  }
  if (typeof rawSnapshot.brief_draft !== "string") {
    throw new ProjectImportError("invalid_schema", `'${fieldName}.brief_draft' must be a string.`);
  }
  if (!isPlainRecord(rawSnapshot.deliverable_checks_by_req_id)) {
    throw new ProjectImportError(
      "invalid_schema",
      `'${fieldName}.deliverable_checks_by_req_id' must be a boolean map.`
    );
  }
  const cleanChecks: Record<string, boolean> = {};
  for (const [reqId, checked] of Object.entries(rawSnapshot.deliverable_checks_by_req_id)) {
    if (typeof checked !== "boolean") {
      throw new ProjectImportError(
        "invalid_schema",
        `'${fieldName}.deliverable_checks_by_req_id.${reqId}' must be a boolean.`
      );
    }
    cleanChecks[reqId] = checked;
  }

  if (!isAnalysisResponse(rawSnapshot.analysis)) {
    throw new ProjectImportError(
      "invalid_schema",
      `'${fieldName}.analysis' failed BriefReady response integrity validation.`
    );
  }

  if (rawSnapshot.analysis.original_request !== expectedOriginalRequest) {
    throw new ProjectImportError(
      "invalid_schema",
      `'${fieldName}.analysis.original_request' does not match the project's baseline original_request.`
    );
  }

  const confirmedReqIds = new Set(
    rawSnapshot.analysis.requirements
      .filter((req) => req.status === "CONFIRMED" && req.change_status !== "SUPERSEDED")
      .map((req) => req.id)
  );
  for (const deliverable of rawSnapshot.analysis.project_brief.deliverables) {
    if (!confirmedReqIds.has(deliverable.source_requirement_id)) {
      throw new ProjectImportError(
        "invalid_schema",
        `'${fieldName}' deliverable '${deliverable.id}' references non-confirmed or missing requirement '${deliverable.source_requirement_id}'.`
      );
    }
  }

  return {
    analysis: structuredClone(rawSnapshot.analysis),
    brief_draft: rawSnapshot.brief_draft,
    deliverable_checks_by_req_id: cleanChecks,
  };
}

export function buildProjectExportFilename(projectName: string): string {
  const slug = projectName
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);
  return `briefready-project-${slug || "workspace"}.json`;
}

export function serializeProjectJson(project: StoredProjectRecord): string {
  const envelope: ExportedProjectEnvelope = {
    project_id: project.project_id,
    name: project.name,
    schema_version: PROJECT_EXPORT_SCHEMA_VERSION,
    updated_at: project.updated_at,
    original_request: project.original_request,
    latest_clarification_response: project.latest_clarification_response,
    previous_project_snapshot: project.previous_project_snapshot
      ? structuredClone(project.previous_project_snapshot)
      : null,
    current_project_snapshot: project.current_project_snapshot
      ? structuredClone(project.current_project_snapshot)
      : null,
    change_summary: project.change_summary ? structuredClone(project.change_summary) : null,
    custom_tasks: project.custom_tasks.map((task) => ({
      id: task.id,
      title: task.title,
      description: task.description,
      completed: Boolean(task.completed),
      created_at: task.created_at,
    })),
    exported_at: new Date().toISOString(),
    storage_notice: PROJECT_STORAGE_DISCLOSURE,
  };
  return JSON.stringify(envelope, null, 2);
}

export function parseAndValidateProjectImport(rawJsonText: string): StoredProjectRecord {
  const parsed = parseJsonSafely(rawJsonText);
  if (!isPlainRecord(parsed)) {
    throw new ProjectImportError(
      "invalid_schema",
      "Imported JSON root must be a plain object."
    );
  }

  for (const key of Object.keys(parsed)) {
    if (!ALLOWED_TOP_LEVEL_KEYS.has(key)) {
      throw new ProjectImportError(
        "invalid_schema",
        `Imported JSON contains unexpected top-level property '${key}'.`
      );
    }
  }

  if (parsed.schema_version !== PROJECT_EXPORT_SCHEMA_VERSION) {
    throw new ProjectImportError(
      "unsupported_version",
      `Unsupported project schema_version '${String(parsed.schema_version)}'. Expected version ${PROJECT_EXPORT_SCHEMA_VERSION}.`
    );
  }

  if (typeof parsed.project_id !== "string" || !parsed.project_id.trim()) {
    throw new ProjectImportError("invalid_schema", "'project_id' must be a non-empty string.");
  }
  if (typeof parsed.name !== "string" || !parsed.name.trim()) {
    throw new ProjectImportError("invalid_schema", "'name' must be a non-empty string.");
  }
  if (typeof parsed.updated_at !== "string" || !parsed.updated_at.trim()) {
    throw new ProjectImportError("invalid_schema", "'updated_at' must be a non-empty timestamp string.");
  }
  if (typeof parsed.original_request !== "string" || parsed.original_request.includes("\u0000")) {
    throw new ProjectImportError("invalid_schema", "'original_request' must be a valid string.");
  }
  if (
    parsed.latest_clarification_response !== null &&
    (typeof parsed.latest_clarification_response !== "string" ||
      parsed.latest_clarification_response.includes("\u0000"))
  ) {
    throw new ProjectImportError(
      "invalid_schema",
      "'latest_clarification_response' must be a valid string or null."
    );
  }

  if (parsed.change_summary !== null && !isClarificationSummary(parsed.change_summary)) {
    throw new ProjectImportError(
      "invalid_schema",
      "'change_summary' failed ClarificationSummary validation."
    );
  }

  if (!Array.isArray(parsed.custom_tasks)) {
    throw new ProjectImportError("invalid_schema", "'custom_tasks' must be an array.");
  }
  const cleanCustomTasks: CustomChecklistItem[] = [];
  const seenTaskIds = new Set<string>();
  for (const task of parsed.custom_tasks) {
    if (!isPlainRecord(task)) {
      throw new ProjectImportError("invalid_schema", "Each item in 'custom_tasks' must be an object.");
    }
    for (const key of Object.keys(task)) {
      if (!ALLOWED_CUSTOM_TASK_KEYS.has(key)) {
        throw new ProjectImportError(
          "invalid_schema",
          `Custom task contains unexpected property '${key}'.`
        );
      }
    }
    if (!isCustomChecklistItem(task)) {
      throw new ProjectImportError("invalid_schema", "Invalid custom checklist item fields.");
    }
    if (seenTaskIds.has(task.id)) {
      throw new ProjectImportError("invalid_schema", `Duplicate custom task id '${task.id}'.`);
    }
    seenTaskIds.add(task.id);
    cleanCustomTasks.push({
      id: task.id,
      title: task.title,
      description: task.description,
      completed: task.completed,
      created_at: task.created_at,
    });
  }

  const prevSnap = validateSnapshotState(
    parsed.previous_project_snapshot,
    "previous_project_snapshot",
    parsed.original_request
  );
  const currSnap = validateSnapshotState(
    parsed.current_project_snapshot,
    "current_project_snapshot",
    parsed.original_request
  );

  return {
    project_id: parsed.project_id.trim(),
    name: parsed.name.trim(),
    schema_version: PROJECT_EXPORT_SCHEMA_VERSION,
    updated_at: parsed.updated_at.trim(),
    original_request: parsed.original_request,
    latest_clarification_response: parsed.latest_clarification_response,
    previous_project_snapshot: prevSnap,
    current_project_snapshot: currSnap,
    change_summary: parsed.change_summary ? structuredClone(parsed.change_summary) : null,
    custom_tasks: cleanCustomTasks,
  };
}

export function inspectProjectIdCollision(
  imported: StoredProjectRecord,
  existingProjects: readonly StoredProjectRecord[]
): ProjectCollisionInfo {
  const collidingProject = existingProjects.find(
    (proj) => proj.project_id === imported.project_id
  );
  const existingIds = new Set(existingProjects.map((p) => p.project_id));
  const existingNames = new Set(existingProjects.map((p) => p.name.toLowerCase()));

  let suggestedCopyId = `${imported.project_id}-copy`;
  let idCounter = 2;
  while (existingIds.has(suggestedCopyId)) {
    suggestedCopyId = `${imported.project_id}-copy-${idCounter}`;
    idCounter += 1;
  }

  let suggestedCopyName = `${imported.name} (Imported)`;
  let nameCounter = 2;
  while (existingNames.has(suggestedCopyName.toLowerCase())) {
    suggestedCopyName = `${imported.name} (Imported ${nameCounter})`;
    nameCounter += 1;
  }

  return {
    hasCollision: collidingProject !== undefined,
    collidingProject,
    suggestedCopyId,
    suggestedCopyName,
  };
}
