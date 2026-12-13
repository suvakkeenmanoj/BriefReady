"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActionFeedbackBanner } from "@/components/ActionFeedbackBanner";
import { ClarificationQuestionsPanel } from "@/components/ClarificationQuestionsPanel";
import { ClarificationResponsePanel } from "@/components/ClarificationResponsePanel";
import { ConflictsPanel } from "@/components/ConflictsPanel";
import { DecisionPrioritiesPanel } from "@/components/DecisionPrioritiesPanel";
import { DeliverablesChecklistPanel } from "@/components/DeliverablesChecklistPanel";
import { EditableBriefPanel } from "@/components/EditableBriefPanel";
import { Header } from "@/components/Header";
import { OriginalRequestPanel } from "@/components/OriginalRequestPanel";
import {
  ProjectSwitcherBar,
  type PendingImportCollision,
  type WorkspaceStorageStatus,
} from "@/components/ProjectSwitcherBar";
import { RequestInputForm } from "@/components/RequestInputForm";
import { RequirementsBoard } from "@/components/RequirementsBoard";
import {
  ApiClientError,
  analyzeClientRequest,
  clarifyClientProject,
  reclassifyRequirement,
} from "@/lib/api";
import {
  WORKSPACE_EXPORT_MD_FILENAME,
  WORKSPACE_EXPORT_TXT_FILENAME,
  downloadTextFile,
  formatWorkspaceExportMarkdown,
  formatWorkspaceExportText,
  isBriefEdited,
  toggleDeliverableById,
} from "@/lib/export";
import {
  MAX_PROJECT_IMPORT_BYTES,
  ProjectImportError,
  buildProjectExportFilename,
  inspectProjectIdCollision,
  parseAndValidateProjectImport,
  serializeProjectJson,
} from "@/lib/project_io";
import {
  MemoryProjectStorageDriver,
  PROJECT_STORAGE_DISCLOSURE,
  PROJECT_STORAGE_SCHEMA_VERSION,
  ProjectStorageError,
  createProjectRepository,
  type ProjectRepository,
} from "@/lib/storage";
import { useTimedFeedback } from "@/lib/useTimedFeedback";
import type {
  AnalysisResponse,
  ClarificationSummary,
  CustomChecklistItem,
  DeliverableItem,
  HighlightTarget,
  ProjectSnapshotState,
  RequirementItem,
  RequirementStatus,
  StoredProjectRecord,
} from "@/types/brief";

function scrollToTargetElement(elementId: string, shouldFocus: boolean) {
  if (typeof document === "undefined" || typeof window === "undefined") {
    return;
  }

  const target = document.getElementById(elementId);
  if (!target) {
    return;
  }

  const prefersReducedMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  ).matches;
  target.scrollIntoView({
    behavior: prefersReducedMotion ? "auto" : "smooth",
    block: "start",
  });

  if (shouldFocus && target instanceof HTMLElement) {
    target.focus({ preventScroll: true });
  }
}

function deriveDefaultProjectName(clientRequest: string): string {
  const words = clientRequest
    .trim()
    .replace(/\s+/g, " ")
    .split(" ")
    .filter(Boolean)
    .slice(0, 5);
  const candidate = words.join(" ").slice(0, 48).trim();
  if (candidate.length >= 3) {
    return candidate;
  }
  return "Untitled Project";
}

function createCustomTaskItem(title: string, description: string): CustomChecklistItem {
  const suffix = Math.random().toString(36).slice(2, 8);
  return {
    id: `custom-${Date.now().toString(36)}-${suffix}`,
    title,
    description,
    completed: false,
    created_at: new Date().toISOString(),
  };
}

function buildDeliverableChecksMap(
  items: readonly DeliverableItem[]
): Record<string, boolean> {
  const checks: Record<string, boolean> = {};
  for (const item of items) {
    checks[item.source_requirement_id] = Boolean(item.completed);
  }
  return checks;
}

export function BriefReadyWorkspace() {
  const [projects, setProjects] = useState<StoredProjectRecord[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  const [activeProjectName, setActiveProjectName] = useState("New project draft");
  const [storageStatus, setStorageStatus] = useState<WorkspaceStorageStatus>("loading");
  const [storageError, setStorageError] = useState<string | null>(null);

  const [requestText, setRequestText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [errorDetails, setErrorDetails] = useState<string[]>([]);

  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [previousSnapshot, setPreviousSnapshot] =
    useState<ProjectSnapshotState | null>(null);
  const [briefDraft, setBriefDraft] = useState("");
  const [deliverables, setDeliverables] = useState<DeliverableItem[]>([]);
  const [customTasks, setCustomTasks] = useState<CustomChecklistItem[]>([]);

  const [clarificationDraft, setClarificationDraft] = useState("");
  const [latestClarificationResponse, setLatestClarificationResponse] = useState<
    string | null
  >(null);
  const [clarificationSummary, setClarificationSummary] =
    useState<ClarificationSummary | null>(null);
  const [isClarifying, setIsClarifying] = useState(false);
  const [clarifyErrorMessage, setClarifyErrorMessage] = useState<string | null>(null);
  const [clarifyErrorDetails, setClarifyErrorDetails] = useState<string[]>([]);

  const [reclassifyingRequirementId, setReclassifyingRequirementId] = useState<
    string | null
  >(null);
  const [reclassifyErrorMessage, setReclassifyErrorMessage] = useState<string | null>(
    null
  );

  const [importError, setImportError] = useState<string | null>(null);
  const [pendingCollision, setPendingCollision] =
    useState<PendingImportCollision | null>(null);

  const [highlightedEvidence, setHighlightedEvidence] =
    useState<HighlightTarget | null>(null);
  const [highlightedRequirementId, setHighlightedRequirementId] = useState<
    string | null
  >(null);
  const [highlightedQuestionId, setHighlightedQuestionId] = useState<string | null>(
    null
  );
  const [highlightedConflictId, setHighlightedConflictId] = useState<string | null>(
    null
  );

  const { feedback: workspaceFeedback, showFeedback: showWorkspaceFeedback } =
    useTimedFeedback();

  const repoRef = useRef<ProjectRepository | null>(null);
  const activeRequestController = useRef<AbortController | null>(null);
  const workspaceEpochRef = useRef(0);
  const draftSaveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingImportRecordRef = useRef<StoredProjectRecord | null>(null);

  const cancelPendingDraftSave = useCallback(() => {
    if (draftSaveTimerRef.current) {
      clearTimeout(draftSaveTimerRef.current);
      draftSaveTimerRef.current = null;
    }
  }, []);

  const clearSelectionHighlights = useCallback(() => {
    setHighlightedEvidence(null);
    setHighlightedRequirementId(null);
    setHighlightedQuestionId(null);
    setHighlightedConflictId(null);
  }, []);

  const applyStoredProjectToState = useCallback(
    (project: StoredProjectRecord | null) => {
      cancelPendingDraftSave();
      clearSelectionHighlights();
      setErrorMessage(null);
      setErrorDetails([]);
      setClarifyErrorMessage(null);
      setClarifyErrorDetails([]);
      setReclassifyErrorMessage(null);
      setClarificationDraft("");

      if (!project) {
        setActiveProjectId(null);
        setActiveProjectName("New project draft");
        setRequestText("");
        setAnalysis(null);
        setPreviousSnapshot(null);
        setBriefDraft("");
        setDeliverables([]);
        setCustomTasks([]);
        setLatestClarificationResponse(null);
        setClarificationSummary(null);
        setStorageStatus("ready");
        return;
      }

      const snapshot = project.current_project_snapshot;
      setActiveProjectId(project.project_id);
      setActiveProjectName(project.name);
      setRequestText(project.original_request);
      setPreviousSnapshot(project.previous_project_snapshot);
      setCustomTasks(project.custom_tasks);
      setLatestClarificationResponse(project.latest_clarification_response);
      setClarificationSummary(
        project.change_summary ?? snapshot?.analysis.clarification_summary ?? null
      );

      if (snapshot) {
        setAnalysis(snapshot.analysis);
        setBriefDraft(snapshot.brief_draft);
        setDeliverables(snapshot.analysis.project_brief.deliverables);
      } else {
        setAnalysis(null);
        setBriefDraft("");
        setDeliverables([]);
      }
      setStorageStatus("saved");
    },
    [cancelPendingDraftSave, clearSelectionHighlights]
  );

  const ensureRepository = useCallback((): ProjectRepository => {
    if (repoRef.current) {
      return repoRef.current;
    }

    try {
      const idbRepo = createProjectRepository();
      repoRef.current = idbRepo;
      return idbRepo;
    } catch (error) {
      setStorageStatus("error");
      setStorageError(
        error instanceof Error
          ? `${error.message} Falling back to temporary in-memory session state.`
          : "Browser IndexedDB storage is unavailable; falling back to temporary session state."
      );
      const fallback = createProjectRepository({
        driver: new MemoryProjectStorageDriver(),
      });
      repoRef.current = fallback;
      return fallback;
    }
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function hydrate() {
      const repo = ensureRepository();
      try {
        const result = await repo.hydrateWorkspace();
        if (cancelled) return;
        setProjects(result.projects);
        applyStoredProjectToState(result.activeProject);
      } catch (error) {
        if (cancelled) return;
        setStorageStatus("error");
        setStorageError(
          error instanceof ProjectStorageError
            ? error.message
            : "Could not restore saved projects from browser storage."
        );
      }
    }

    void hydrate();

    return () => {
      cancelled = true;
      cancelPendingDraftSave();
      activeRequestController.current?.abort();
    };
  }, [applyStoredProjectToState, cancelPendingDraftSave, ensureRepository]);

  const groupedRequirements = useMemo(() => {
    const confirmed: RequirementItem[] = [];
    const unclear: RequirementItem[] = [];
    const missing: RequirementItem[] = [];
    const deferred: RequirementItem[] = [];

    if (!analysis) {
      return { confirmed, unclear, missing, deferred };
    }

    for (const item of analysis.requirements) {
      if (item.status === "CONFIRMED") {
        confirmed.push(item);
      } else if (
        item.is_future_phase === true &&
        item.change_status !== "SUPERSEDED" &&
        item.change_status !== "CONFLICTED"
      ) {
        deferred.push(item);
      } else if (item.status === "UNCLEAR") {
        unclear.push(item);
      } else {
        missing.push(item);
      }
    }

    return { confirmed, unclear, missing, deferred };
  }, [analysis]);

  const requirementMap = useMemo(() => {
    const map = new Map<string, RequirementItem>();
    if (!analysis) {
      return map;
    }
    for (const item of analysis.requirements) {
      map.set(item.id, item);
    }
    return map;
  }, [analysis]);

  const clientClarificationQuestions = useMemo(() => {
    if (!analysis) {
      return [];
    }
    return analysis.clarification_questions.filter(
      (question) =>
        requirementMap.get(question.target_item_id)?.decision_owner !== "DEVELOPER" &&
        requirementMap.get(question.target_item_id)?.is_future_phase !== true
    );
  }, [analysis, requirementMap]);

  const conflicts = analysis?.conflicts ?? [];
  const prioritizedDecisions = analysis?.prioritized_decisions ?? [];
  const isBaselineLocked = analysis !== null;
  const isNetworkBusy =
    isLoading || isClarifying || reclassifyingRequirementId !== null;

  function buildCurrentProjectRecord(): StoredProjectRecord {
    const activeRecord = projects.find((proj) => proj.project_id === activeProjectId);
    const snapshot: ProjectSnapshotState | null = analysis
      ? {
          analysis: {
            ...analysis,
            project_brief: {
              ...analysis.project_brief,
              deliverables,
            },
          },
          brief_draft: briefDraft || analysis.project_brief.rendered_markdown,
          deliverable_checks_by_req_id: buildDeliverableChecksMap(deliverables),
        }
      : null;

    return {
      project_id: activeProjectId ?? "draft-workspace",
      name: activeProjectName || "BriefReady Workspace",
      schema_version: PROJECT_STORAGE_SCHEMA_VERSION,
      updated_at: activeRecord?.updated_at ?? new Date().toISOString(),
      original_request: analysis ? analysis.original_request : requestText,
      latest_clarification_response: latestClarificationResponse,
      previous_project_snapshot: previousSnapshot,
      current_project_snapshot: snapshot,
      change_summary: clarificationSummary,
      custom_tasks: customTasks,
    };
  }

  function interruptPendingOperations() {
    cancelPendingDraftSave();
    activeRequestController.current?.abort();
    activeRequestController.current = null;
    workspaceEpochRef.current += 1;
    setIsLoading(false);
    setIsClarifying(false);
    setReclassifyingRequirementId(null);
  }

  async function handleAnalyze() {
    if (isBaselineLocked || activeRequestController.current !== null) {
      return;
    }

    const controller = new AbortController();
    const epoch = workspaceEpochRef.current;
    const projectIdAtStart = activeProjectId;
    activeRequestController.current = controller;

    setIsLoading(true);
    setErrorMessage(null);
    setErrorDetails([]);

    try {
      const result = await analyzeClientRequest(requestText, controller.signal);
      if (workspaceEpochRef.current !== epoch || controller.signal.aborted) {
        return;
      }

      const repo = ensureRepository();
      setStorageStatus("saving");

      let targetProjectId = projectIdAtStart;
      if (!targetProjectId) {
        const created = await repo.createProject(
          deriveDefaultProjectName(requestText),
          result.original_request
        );
        if (workspaceEpochRef.current !== epoch) return;
        targetProjectId = created.project_id;
      }

      const committed = await repo.commitAnalysisSnapshot(targetProjectId, result, {
        customTasks,
      });
      if (workspaceEpochRef.current !== epoch) return;

      const updatedProjects = await repo.listProjects();
      if (workspaceEpochRef.current !== epoch) return;

      setProjects(updatedProjects);
      applyStoredProjectToState(committed);
      setStorageError(null);
    } catch (error) {
      if (workspaceEpochRef.current !== epoch || controller.signal.aborted) {
        return;
      }

      if (error instanceof ApiClientError) {
        setErrorMessage(error.message);
        setErrorDetails(error.details);
      } else if (error instanceof ProjectStorageError) {
        setStorageStatus("error");
        setStorageError(error.message);
      } else {
        setErrorMessage("An unexpected error occurred while analyzing the request.");
        setErrorDetails([]);
      }
    } finally {
      if (activeRequestController.current === controller) {
        activeRequestController.current = null;
        setIsLoading(false);
      }
    }
  }

  async function handleClarify() {
    if (!analysis || !activeProjectId || activeRequestController.current !== null) {
      return;
    }

    const controller = new AbortController();
    const epoch = workspaceEpochRef.current;
    const targetProjectId = activeProjectId;
    const baselineRequest = analysis.original_request;
    const submittedClarification = clarificationDraft;
    activeRequestController.current = controller;

    setIsClarifying(true);
    setClarifyErrorMessage(null);
    setClarifyErrorDetails([]);

    try {
      const reconciled = await clarifyClientProject(
        {
          original_request: baselineRequest,
          latest_clarification_response: submittedClarification,
          previous_analysis: {
            ...analysis,
            project_brief: {
              ...analysis.project_brief,
              deliverables,
            },
          },
        },
        controller.signal
      );
      if (workspaceEpochRef.current !== epoch || controller.signal.aborted) {
        return;
      }

      const hasCustomDraft = Boolean(
        analysis && isBriefEdited(briefDraft, analysis.project_brief.rendered_markdown)
      );
      const repo = ensureRepository();
      setStorageStatus("saving");
      const committed = await repo.commitAnalysisSnapshot(targetProjectId, reconciled, {
        latestClarificationResponse: submittedClarification,
        customTasks,
        briefDraft: hasCustomDraft ? briefDraft : undefined,
      });
      if (workspaceEpochRef.current !== epoch) return;

      const updatedProjects = await repo.listProjects();
      if (workspaceEpochRef.current !== epoch) return;

      setProjects(updatedProjects);
      applyStoredProjectToState(committed);
      setStorageError(null);
      showWorkspaceFeedback({
        kind: "success",
        message: "Reconciled latest clarification response into project snapshot.",
      });
    } catch (error) {
      if (workspaceEpochRef.current !== epoch || controller.signal.aborted) {
        return;
      }

      if (error instanceof ApiClientError) {
        setClarifyErrorMessage(error.message);
        setClarifyErrorDetails(error.details);
      } else if (error instanceof ProjectStorageError) {
        setStorageStatus("error");
        setStorageError(error.message);
      } else {
        setClarifyErrorMessage(
          "An unexpected error occurred while reconciling the clarification."
        );
        setClarifyErrorDetails([]);
      }
    } finally {
      if (activeRequestController.current === controller) {
        activeRequestController.current = null;
        setIsClarifying(false);
      }
    }
  }

  async function handleReclassifyRequirement(
    requirementId: string,
    targetStatus: RequirementStatus
  ) {
    if (!analysis || !activeProjectId || activeRequestController.current !== null) {
      return;
    }

    const controller = new AbortController();
    const epoch = workspaceEpochRef.current;
    const targetProjectId = activeProjectId;
    activeRequestController.current = controller;

    setReclassifyingRequirementId(requirementId);
    setReclassifyErrorMessage(null);

    try {
      const updatedAnalysis = await reclassifyRequirement(
        {
          original_request: analysis.original_request,
          latest_clarification_response: latestClarificationResponse,
          current_analysis: {
            ...analysis,
            project_brief: {
              ...analysis.project_brief,
              deliverables,
            },
          },
          requirement_id: requirementId,
          target_status: targetStatus,
        },
        controller.signal
      );
      if (workspaceEpochRef.current !== epoch || controller.signal.aborted) {
        return;
      }

      const hasCustomDraft = Boolean(
        analysis && isBriefEdited(briefDraft, analysis.project_brief.rendered_markdown)
      );
      const repo = ensureRepository();
      setStorageStatus("saving");
      const committed = await repo.commitAnalysisSnapshot(
        targetProjectId,
        updatedAnalysis,
        {
          latestClarificationResponse:
            updatedAnalysis.latest_clarification_response ??
            latestClarificationResponse,
          customTasks,
          briefDraft: hasCustomDraft ? briefDraft : undefined,
        }
      );
      if (workspaceEpochRef.current !== epoch) return;

      const updatedProjects = await repo.listProjects();
      if (workspaceEpochRef.current !== epoch) return;

      setProjects(updatedProjects);
      applyStoredProjectToState(committed);
      setHighlightedRequirementId(requirementId);
      setStorageError(null);
      showWorkspaceFeedback({
        kind: "success",
        message: "Updated requirement status and synchronized questions and deliverables.",
      });
    } catch (error) {
      if (workspaceEpochRef.current !== epoch || controller.signal.aborted) {
        return;
      }

      if (error instanceof ApiClientError) {
        setReclassifyErrorMessage(error.message);
      } else if (error instanceof ProjectStorageError) {
        setStorageStatus("error");
        setStorageError(error.message);
      } else {
        setReclassifyErrorMessage(
          "Could not reclassify requirement cleanly. Previous snapshot preserved."
        );
      }
    } finally {
      if (activeRequestController.current === controller) {
        activeRequestController.current = null;
        setReclassifyingRequirementId(null);
      }
    }
  }

  function handleClearInput() {
    if (isBaselineLocked) {
      return;
    }
    setRequestText("");
    setErrorMessage(null);
    setErrorDetails([]);
  }

  function handleStartNewDraft() {
    interruptPendingOperations();
    setPendingCollision(null);
    pendingImportRecordRef.current = null;
    setImportError(null);
    applyStoredProjectToState(null);

    if (typeof window !== "undefined") {
      window.requestAnimationFrame(() => {
        scrollToTargetElement("request-input", false);
        const textarea = document.getElementById("client-request-textarea");
        if (textarea instanceof HTMLElement) {
          textarea.focus({ preventScroll: true });
        }
      });
    }
  }

  async function handleSelectProject(projectId: string) {
    interruptPendingOperations();
    setPendingCollision(null);
    pendingImportRecordRef.current = null;
    setImportError(null);
    const epoch = workspaceEpochRef.current;

    const repo = ensureRepository();
    try {
      const switched = await repo.switchActiveProject(projectId);
      if (workspaceEpochRef.current !== epoch) return;
      const updatedProjects = await repo.listProjects();
      if (workspaceEpochRef.current !== epoch) return;
      setProjects(updatedProjects);
      applyStoredProjectToState(switched);
      setStorageError(null);
    } catch (error) {
      setStorageStatus("error");
      setStorageError(
        error instanceof ProjectStorageError
          ? error.message
          : "Unable to switch to the selected project."
      );
    }
  }

  async function handleCreateProject(name: string) {
    interruptPendingOperations();
    setPendingCollision(null);
    pendingImportRecordRef.current = null;
    setImportError(null);
    const epoch = workspaceEpochRef.current;

    const repo = ensureRepository();
    try {
      setStorageStatus("saving");
      const created = await repo.createProject(name);
      if (workspaceEpochRef.current !== epoch) return;
      const updatedProjects = await repo.listProjects();
      if (workspaceEpochRef.current !== epoch) return;
      setProjects(updatedProjects);
      applyStoredProjectToState(created);
      setStorageError(null);
      showWorkspaceFeedback({
        kind: "success",
        message: `Created local project "${created.name}".`,
      });
    } catch (error) {
      setStorageStatus("error");
      setStorageError(
        error instanceof ProjectStorageError
          ? error.message
          : "Unable to create project in local browser storage."
      );
    }
  }

  async function handleRenameProject(projectId: string, nextName: string) {
    const repo = ensureRepository();
    const epoch = workspaceEpochRef.current;
    try {
      setStorageStatus("saving");
      const renamed = await repo.renameProject(projectId, nextName);
      if (workspaceEpochRef.current !== epoch) return;
      const updatedProjects = await repo.listProjects();
      if (workspaceEpochRef.current !== epoch) return;
      setProjects(updatedProjects);
      if (activeProjectId === renamed.project_id) {
        setActiveProjectName(renamed.name);
      }
      setStorageStatus("saved");
      setStorageError(null);
      showWorkspaceFeedback({
        kind: "success",
        message: `Renamed project to "${renamed.name}".`,
      });
    } catch (error) {
      setStorageStatus("error");
      setStorageError(
        error instanceof ProjectStorageError
          ? error.message
          : "Unable to rename project."
      );
    }
  }

  async function handleDeleteProject(projectId: string) {
    interruptPendingOperations();
    setPendingCollision(null);
    pendingImportRecordRef.current = null;
    const epoch = workspaceEpochRef.current;

    const repo = ensureRepository();
    try {
      setStorageStatus("saving");
      const nextActiveId = await repo.deleteProject(projectId);
      if (workspaceEpochRef.current !== epoch) return;
      const updatedProjects = await repo.listProjects();
      if (workspaceEpochRef.current !== epoch) return;
      setProjects(updatedProjects);
      const nextProject = nextActiveId
        ? updatedProjects.find((p) => p.project_id === nextActiveId) ?? null
        : null;
      applyStoredProjectToState(nextProject);
      setStorageError(null);
      showWorkspaceFeedback({
        kind: "success",
        message: "Deleted project from browser storage.",
      });
    } catch (error) {
      setStorageStatus("error");
      setStorageError(
        error instanceof ProjectStorageError
          ? error.message
          : "Unable to delete project from browser storage."
      );
    }
  }

  function handleExportProjectJson() {
    const snapshotRecord = buildCurrentProjectRecord();
    const jsonText = serializeProjectJson(snapshotRecord);
    const filename = buildProjectExportFilename(snapshotRecord.name);
    const result = downloadTextFile(jsonText, filename, "application/json;charset=utf-8");
    if (result.ok) {
      showWorkspaceFeedback({ kind: "success", message: `Exported ${filename}.` });
    } else {
      showWorkspaceFeedback({ kind: "error", message: result.error });
    }
  }

  async function handleImportJsonFile(file: File) {
    setImportError(null);
    setPendingCollision(null);
    pendingImportRecordRef.current = null;

    if (file.size > MAX_PROJECT_IMPORT_BYTES) {
      setImportError(
        `Project import exceeds the maximum allowed size of ${MAX_PROJECT_IMPORT_BYTES.toLocaleString()} bytes (1 MB).`
      );
      return;
    }

    try {
      const rawText = await file.text();
      const validated = parseAndValidateProjectImport(rawText);
      const collision = inspectProjectIdCollision(validated, projects);

      if (collision.hasCollision && collision.collidingProject) {
        pendingImportRecordRef.current = validated;
        setPendingCollision({
          importedProjectId: validated.project_id,
          importedProjectName: validated.name,
          existingProjectName: collision.collidingProject.name,
        });
        return;
      }

      interruptPendingOperations();
      const epoch = workspaceEpochRef.current;
      const repo = ensureRepository();
      setStorageStatus("saving");
      const imported = await repo.importProjectRecord(validated, "replace");
      if (workspaceEpochRef.current !== epoch) return;
      const updatedProjects = await repo.listProjects();
      if (workspaceEpochRef.current !== epoch) return;

      setProjects(updatedProjects);
      applyStoredProjectToState(imported);
      setStorageError(null);
      showWorkspaceFeedback({
        kind: "success",
        message: `Imported project "${imported.name}".`,
      });
    } catch (error) {
      if (error instanceof ProjectImportError) {
        setImportError(error.message);
      } else {
        setImportError(
          error instanceof Error
            ? error.message
            : "The selected JSON file could not be validated as a BriefReady project."
        );
      }
    }
  }

  async function handleResolveImportCollision(
    strategy: "create_copy" | "replace" | "cancel"
  ) {
    const pending = pendingImportRecordRef.current;
    setPendingCollision(null);
    pendingImportRecordRef.current = null;

    if (strategy === "cancel" || !pending) {
      return;
    }

    interruptPendingOperations();
    const epoch = workspaceEpochRef.current;
    const repo = ensureRepository();

    try {
      setStorageStatus("saving");
      const saved = await repo.importProjectRecord(pending, strategy);
      if (workspaceEpochRef.current !== epoch) return;
      const updatedProjects = await repo.listProjects();
      if (workspaceEpochRef.current !== epoch) return;
      setProjects(updatedProjects);
      applyStoredProjectToState(saved);
      setImportError(null);
      setStorageError(null);
      showWorkspaceFeedback({
        kind: "success",
        message:
          strategy === "create_copy"
            ? `Imported separate project copy "${saved.name}".`
            : `Replaced existing project with "${saved.name}".`,
      });
    } catch (error) {
      setImportError(
        error instanceof Error
          ? error.message
          : "Failed to save the imported project into browser storage."
      );
      setStorageStatus(activeProjectId ? "saved" : "ready");
    }
  }

  function handleChangeBriefDraft(nextMarkdown: string) {
    setBriefDraft(nextMarkdown);
    if (!activeProjectId || !analysis) {
      return;
    }
    const targetProjectId = activeProjectId;
    const checksMap = buildDeliverableChecksMap(deliverables);
    const epoch = workspaceEpochRef.current;

    cancelPendingDraftSave();
    setStorageStatus("saving");
    draftSaveTimerRef.current = setTimeout(async () => {
      draftSaveTimerRef.current = null;
      const repo = ensureRepository();
      try {
        await repo.saveDraftEdits(targetProjectId, {
          briefDraft: nextMarkdown,
          deliverableChecksByReqId: checksMap,
        });
        if (workspaceEpochRef.current !== epoch) return;
        const updatedProjects = await repo.listProjects();
        if (workspaceEpochRef.current !== epoch) return;
        setProjects(updatedProjects);
        setStorageStatus("saved");
      } catch (error) {
        if (workspaceEpochRef.current !== epoch) return;
        setStorageStatus("error");
        setStorageError(
          error instanceof ProjectStorageError
            ? error.message
            : "Could not save brief edits to local storage."
        );
      }
    }, 350);
  }

  async function handleToggleDeliverable(deliverableId: string) {
    const nextDeliverables = toggleDeliverableById(deliverables, deliverableId);
    setDeliverables(nextDeliverables);

    if (!activeProjectId || !analysis) {
      return;
    }
    const targetProjectId = activeProjectId;
    const epoch = workspaceEpochRef.current;
    const repo = ensureRepository();

    cancelPendingDraftSave();
    try {
      setStorageStatus("saving");
      await repo.saveDraftEdits(targetProjectId, {
        briefDraft,
        deliverableChecksByReqId: buildDeliverableChecksMap(nextDeliverables),
      });
      if (workspaceEpochRef.current !== epoch) return;
      const updatedProjects = await repo.listProjects();
      if (workspaceEpochRef.current !== epoch) return;
      setProjects(updatedProjects);
      setStorageStatus("saved");
    } catch (error) {
      if (workspaceEpochRef.current !== epoch) return;
      setStorageStatus("error");
      setStorageError(
        error instanceof ProjectStorageError
          ? error.message
          : "Could not save deliverable completion state."
      );
    }
  }

  async function persistCustomTasks(nextTasks: CustomChecklistItem[]) {
    setCustomTasks(nextTasks);
    if (!activeProjectId) {
      return;
    }
    const targetProjectId = activeProjectId;
    const epoch = workspaceEpochRef.current;
    const repo = ensureRepository();
    try {
      setStorageStatus("saving");
      await repo.saveCustomTasks(targetProjectId, nextTasks);
      if (workspaceEpochRef.current !== epoch) return;
      const updatedProjects = await repo.listProjects();
      if (workspaceEpochRef.current !== epoch) return;
      setProjects(updatedProjects);
      setStorageStatus("saved");
    } catch (error) {
      if (workspaceEpochRef.current !== epoch) return;
      setStorageStatus("error");
      setStorageError(
        error instanceof ProjectStorageError
          ? error.message
          : "Could not persist custom checklist tasks."
      );
    }
  }

  function handleAddCustomTask(title: string, description: string) {
    const nextTasks = [...customTasks, createCustomTaskItem(title, description)];
    void persistCustomTasks(nextTasks);
  }

  function handleEditCustomTask(taskId: string, title: string, description: string) {
    const nextTasks = customTasks.map((task) =>
      task.id === taskId ? { ...task, title, description } : task
    );
    void persistCustomTasks(nextTasks);
  }

  function handleToggleCustomTask(taskId: string) {
    const nextTasks = customTasks.map((task) =>
      task.id === taskId ? { ...task, completed: !task.completed } : task
    );
    void persistCustomTasks(nextTasks);
  }

  function handleRemoveCustomTask(taskId: string) {
    const nextTasks = customTasks.filter((task) => task.id !== taskId);
    void persistCustomTasks(nextTasks);
  }

  function handleExportWorkspaceSummary(format: "markdown" | "text") {
    const snapshotRecord = buildCurrentProjectRecord();
    if (format === "markdown") {
      const content = formatWorkspaceExportMarkdown(snapshotRecord);
      const result = downloadTextFile(
        content,
        WORKSPACE_EXPORT_MD_FILENAME,
        "text/markdown;charset=utf-8"
      );
      showWorkspaceFeedback(
        result.ok
          ? { kind: "success", message: `Downloaded ${WORKSPACE_EXPORT_MD_FILENAME}.` }
          : { kind: "error", message: result.error }
      );
      return;
    }

    const content = formatWorkspaceExportText(snapshotRecord);
    const result = downloadTextFile(
      content,
      WORKSPACE_EXPORT_TXT_FILENAME,
      "text/plain;charset=utf-8"
    );
    showWorkspaceFeedback(
      result.ok
        ? { kind: "success", message: `Downloaded ${WORKSPACE_EXPORT_TXT_FILENAME}.` }
        : { kind: "error", message: result.error }
    );
  }

  function handleSelectRequirement(requirementId: string) {
    setHighlightedRequirementId(requirementId);
    scrollToTargetElement(`req-${requirementId}`, true);
  }

  function handleSelectQuestion(questionId: string) {
    setHighlightedQuestionId(questionId);
    scrollToTargetElement(`question-${questionId}`, true);
  }

  function handleSelectConflict(conflictId: string) {
    setHighlightedConflictId(conflictId);
    scrollToTargetElement(`conflict-${conflictId}`, true);
  }

  function handleHighlightEvidence(target: HighlightTarget) {
    setHighlightedEvidence(target);
    if (target.source_id === "latest_clarification_response") {
      scrollToTargetElement("clarification-response-panel", false);
      return;
    }
    if (
      target.source_id === "original_request" &&
      typeof window !== "undefined" &&
      window.matchMedia("(max-width: 1023px)").matches
    ) {
      scrollToTargetElement("original-request-panel", false);
    }
  }

  const canExportProject =
    activeProjectId !== null || analysis !== null || requestText.trim().length > 0;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Header
        hasAnalysis={analysis !== null}
        onResetWorkspace={handleStartNewDraft}
        activeProjectName={activeProjectName}
        isSavedProject={activeProjectId !== null}
      />

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        <ProjectSwitcherBar
          projects={projects}
          activeProjectId={activeProjectId}
          activeProjectName={activeProjectName}
          storageStatus={storageStatus}
          storageError={storageError}
          disclosureText={PROJECT_STORAGE_DISCLOSURE}
          canExportProject={canExportProject}
          isBusy={isNetworkBusy}
          onSelectProject={(projectId) => {
            void handleSelectProject(projectId);
          }}
          onCreateProject={handleCreateProject}
          onRenameProject={handleRenameProject}
          onDeleteProject={handleDeleteProject}
          onExportProjectJson={handleExportProjectJson}
          onImportJsonFile={handleImportJsonFile}
          importError={importError}
          onDismissImportError={() => setImportError(null)}
          pendingCollision={pendingCollision}
          onResolveImportCollision={handleResolveImportCollision}
        />

        {workspaceFeedback ? <ActionFeedbackBanner feedback={workspaceFeedback} /> : null}

        <div className={analysis ? "" : "mx-auto max-w-4xl"}>
          <RequestInputForm
            value={requestText}
            onChange={setRequestText}
            onSubmit={() => {
              void handleAnalyze();
            }}
            onClear={isBaselineLocked ? handleStartNewDraft : handleClearInput}
            isLoading={isLoading}
            errorMessage={errorMessage}
            errorDetails={errorDetails}
            hasAnalysis={analysis !== null}
            isBaselineLocked={isBaselineLocked}
          />
        </div>

        {analysis ? (
          <div className="space-y-5">
            <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-xs lg:flex-row lg:items-center lg:justify-between">
              <nav
                aria-label="Analysis sections"
                className="flex flex-wrap items-center gap-2 text-xs font-medium text-slate-700"
              >
                <span className="mr-1 text-slate-500">Jump to:</span>
                <a
                  href="#clarification-response-panel"
                  className="rounded-md bg-indigo-50 px-2.5 py-1 text-indigo-800 hover:bg-indigo-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                >
                  Latest clarification
                </a>
                <a
                  href="#decision-priorities"
                  className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                >
                  Priority queue ({prioritizedDecisions.length})
                </a>
                <a
                  href="#conflicts-panel"
                  className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                >
                  Conflicts ({conflicts.length})
                </a>
                <a
                  href="#requirements-board"
                  className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                >
                  Requirements ({analysis.requirements.length})
                </a>
                <a
                  href="#clarification-questions"
                  className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                >
                  Clarification questions ({clientClarificationQuestions.length})
                </a>
                <a
                  href="#project-brief"
                  className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                >
                  Project brief
                </a>
                <a
                  href="#deliverables-checklist"
                  className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                >
                  Deliverables ({deliverables.length + customTasks.length})
                </a>
              </nav>

              <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-2.5 lg:border-t-0 lg:pt-0">
                <button
                  type="button"
                  onClick={() => handleExportWorkspaceSummary("markdown")}
                  className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                >
                  Export summary (.md)
                </button>
                <button
                  type="button"
                  onClick={() => handleExportWorkspaceSummary("text")}
                  className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                >
                  Export summary (.txt)
                </button>
              </div>
            </div>

            {reclassifyErrorMessage ? (
              <div
                role="alert"
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900"
              >
                <p>
                  <strong>Reclassification failed:</strong> {reclassifyErrorMessage}
                </p>
                <button
                  type="button"
                  onClick={() => setReclassifyErrorMessage(null)}
                  className="rounded border border-rose-200 bg-white px-2.5 py-1 font-medium text-rose-800 hover:bg-rose-100"
                >
                  Dismiss
                </button>
              </div>
            ) : null}

            <div className="grid gap-6 lg:grid-cols-12">
              <div className="lg:col-span-4">
                <OriginalRequestPanel
                  originalRequest={analysis.original_request}
                  warnings={analysis.warnings}
                  highlightedEvidence={highlightedEvidence}
                  onClearHighlight={() => setHighlightedEvidence(null)}
                />
              </div>

              <div className="space-y-6 lg:col-span-8">
                <ClarificationResponsePanel
                  hasAnalysis={analysis !== null}
                  value={clarificationDraft}
                  onChange={setClarificationDraft}
                  onSubmit={() => {
                    void handleClarify();
                  }}
                  isSubmitting={isClarifying}
                  errorMessage={clarifyErrorMessage}
                  errorDetails={clarifyErrorDetails}
                  latestClarificationResponse={latestClarificationResponse}
                  clarificationSummary={clarificationSummary}
                  highlightedEvidence={highlightedEvidence}
                  onClearHighlight={() => setHighlightedEvidence(null)}
                  onHighlightEvidence={handleHighlightEvidence}
                />

                <DecisionPrioritiesPanel
                  decisions={prioritizedDecisions}
                  requirementMap={requirementMap}
                  onSelectRequirement={handleSelectRequirement}
                  onSelectConflict={handleSelectConflict}
                  onSelectQuestion={handleSelectQuestion}
                />

                <ConflictsPanel
                  conflicts={conflicts}
                  requirementMap={requirementMap}
                  highlightedConflictId={highlightedConflictId}
                  onHighlightEvidence={handleHighlightEvidence}
                  onSelectRequirement={handleSelectRequirement}
                  onSelectQuestion={handleSelectQuestion}
                />

                <RequirementsBoard
                  confirmed={groupedRequirements.confirmed}
                  unclear={groupedRequirements.unclear}
                  missing={groupedRequirements.missing}
                  deferred={groupedRequirements.deferred}
                  highlightedRequirementId={highlightedRequirementId}
                  onHighlightEvidence={handleHighlightEvidence}
                  onReclassifyRequirement={(reqId, nextStatus) => {
                    void handleReclassifyRequirement(reqId, nextStatus);
                  }}
                  reclassifyingRequirementId={reclassifyingRequirementId}
                />

                <ClarificationQuestionsPanel
                  questions={clientClarificationQuestions}
                  requirementMap={requirementMap}
                  highlightedQuestionId={highlightedQuestionId}
                  onSelectRequirement={handleSelectRequirement}
                />

                <EditableBriefPanel
                  brief={analysis.project_brief}
                  draftMarkdown={briefDraft}
                  onChangeDraft={handleChangeBriefDraft}
                  onResetDraft={() =>
                    handleChangeBriefDraft(analysis.project_brief.rendered_markdown)
                  }
                  analysisRequirements={analysis.requirements}
                  analysisQuestions={analysis.clarification_questions}
                  deliverables={deliverables}
                />

                <DeliverablesChecklistPanel
                  deliverables={deliverables}
                  customTasks={customTasks}
                  requirementMap={requirementMap}
                  onToggleDeliverable={(deliverableId) => {
                    void handleToggleDeliverable(deliverableId);
                  }}
                  onSelectRequirement={handleSelectRequirement}
                  onAddCustomTask={handleAddCustomTask}
                  onEditCustomTask={handleEditCustomTask}
                  onToggleCustomTask={handleToggleCustomTask}
                  onRemoveCustomTask={handleRemoveCustomTask}
                />
              </div>
            </div>
          </div>
        ) : (
          <section
            aria-label="Workflow overview"
            className="mx-auto max-w-4xl rounded-xl border border-slate-200 bg-white p-6 shadow-xs"
          >
            <h2 className="text-sm font-semibold text-slate-900">
              How BriefReady verifies your brief
            </h2>
            <div className="mt-4 grid gap-4 sm:grid-cols-3">
              <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
                <h3 className="text-xs font-semibold text-slate-900">
                  Three-state classification
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">
                  Separates explicitly confirmed requirements from unclear wording and missing project decisions.
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
                <h3 className="text-xs font-semibold text-slate-900">
                  Deterministic quote check
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">
                  Every supporting quotation is verified against your original text; unsupported claims are downgraded.
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
                <h3 className="text-xs font-semibold text-slate-900">
                  Confirmed-only scope
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">
                  Deliverables come only from verified requirements while open decisions stay marked [To be confirmed].
                </p>
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
