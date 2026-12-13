"use client";

import { useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import type { StoredProjectRecord } from "@/types/brief";

export type WorkspaceStorageStatus =
  | "loading"
  | "ready"
  | "saving"
  | "saved"
  | "error";

export interface PendingImportCollision {
  importedProjectId: string;
  importedProjectName: string;
  existingProjectName: string;
}

interface ProjectSwitcherBarProps {
  projects: StoredProjectRecord[];
  activeProjectId: string | null;
  activeProjectName: string;
  storageStatus: WorkspaceStorageStatus;
  storageError: string | null;
  disclosureText: string;
  canExportProject: boolean;
  isBusy: boolean;
  onSelectProject: (projectId: string) => void;
  onCreateProject: (name: string) => Promise<void> | void;
  onRenameProject: (projectId: string, nextName: string) => Promise<void> | void;
  onDeleteProject: (projectId: string) => Promise<void> | void;
  onExportProjectJson: () => void;
  onImportJsonFile: (file: File) => Promise<void> | void;
  importError: string | null;
  onDismissImportError: () => void;
  pendingCollision: PendingImportCollision | null;
  onResolveImportCollision: (
    strategy: "create_copy" | "replace" | "cancel"
  ) => Promise<void> | void;
}

function getStorageStatusMeta(status: WorkspaceStorageStatus): {
  label: string;
  badgeClass: string;
  dotClass: string;
} {
  switch (status) {
    case "loading":
      return {
        label: "Loading storage…",
        badgeClass: "border-slate-200 bg-slate-100 text-slate-700",
        dotClass: "bg-slate-400",
      };
    case "saving":
      return {
        label: "Saving locally…",
        badgeClass: "border-indigo-200 bg-indigo-50 text-indigo-800",
        dotClass: "bg-indigo-500",
      };
    case "saved":
      return {
        label: "Saved in browser",
        badgeClass: "border-emerald-200 bg-emerald-50 text-emerald-800",
        dotClass: "bg-emerald-500",
      };
    case "error":
      return {
        label: "Storage error",
        badgeClass: "border-rose-200 bg-rose-50 text-rose-800",
        dotClass: "bg-rose-500",
      };
    case "ready":
    default:
      return {
        label: "Unsaved draft",
        badgeClass: "border-slate-200 bg-slate-50 text-slate-700",
        dotClass: "bg-slate-400",
      };
  }
}

export function ProjectSwitcherBar({
  projects,
  activeProjectId,
  activeProjectName,
  storageStatus,
  storageError,
  disclosureText,
  canExportProject,
  isBusy,
  onSelectProject,
  onCreateProject,
  onRenameProject,
  onDeleteProject,
  onExportProjectJson,
  onImportJsonFile,
  importError,
  onDismissImportError,
  pendingCollision,
  onResolveImportCollision,
}: ProjectSwitcherBarProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [activeMode, setActiveMode] = useState<
    "none" | "create" | "rename" | "confirm-delete"
  >("none");
  const [nameInput, setNameInput] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const statusMeta = getStorageStatusMeta(storageStatus);

  function openCreateMode() {
    setActiveMode("create");
    setNameInput("");
    setFormError(null);
  }

  function openRenameMode() {
    if (!activeProjectId) {
      return;
    }
    setActiveMode("rename");
    setNameInput(activeProjectName);
    setFormError(null);
  }

  function openDeleteConfirmation() {
    if (!activeProjectId) {
      return;
    }
    setActiveMode("confirm-delete");
    setFormError(null);
  }

  function cancelMode() {
    setActiveMode("none");
    setNameInput("");
    setFormError(null);
  }

  async function handleSubmitName(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = nameInput.trim();
    if (!trimmed) {
      setFormError("Enter a non-empty project name.");
      return;
    }

    if (activeMode === "create") {
      await onCreateProject(trimmed);
      cancelMode();
      return;
    }

    if (activeMode === "rename" && activeProjectId) {
      await onRenameProject(activeProjectId, trimmed);
      cancelMode();
    }
  }

  async function handleConfirmDelete() {
    if (!activeProjectId) {
      return;
    }
    await onDeleteProject(activeProjectId);
    cancelMode();
  }

  async function handleFileInputChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) {
      return;
    }
    await onImportJsonFile(file);
  }

  const controlsDisabled = isBusy || storageStatus === "loading";

  return (
    <section
      aria-label="Project workspace manager"
      className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
    >
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex min-w-0 flex-wrap items-center gap-3">
          <div className="flex min-w-0 items-center gap-2">
            <label
              htmlFor="active-project-selector"
              className="shrink-0 text-xs font-semibold uppercase tracking-wide text-slate-600"
            >
              Project
            </label>
            <select
              id="active-project-selector"
              aria-label="Select saved project"
              value={activeProjectId ?? "__draft__"}
              disabled={controlsDisabled}
              onChange={(event) => {
                const value = event.target.value;
                if (value !== "__draft__") {
                  cancelMode();
                  onSelectProject(value);
                }
              }}
              className="min-w-[200px] max-w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm font-medium text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
            >
              {activeProjectId === null ? (
                <option value="__draft__">
                  {activeProjectName || "New unsaved project draft"}
                </option>
              ) : null}
              {projects.map((project) => (
                <option key={project.project_id} value={project.project_id}>
                  {project.name}
                </option>
              ))}
            </select>
          </div>

          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${statusMeta.badgeClass}`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${statusMeta.dotClass}`}
              aria-hidden="true"
            />
            {statusMeta.label}
          </span>

          <span className="text-xs text-slate-500 tabular-nums">
            {projects.length} saved {projects.length === 1 ? "project" : "projects"}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={controlsDisabled}
            onClick={openCreateMode}
            className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-800 hover:bg-indigo-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            New project
          </button>

          <button
            type="button"
            disabled={controlsDisabled || activeProjectId === null}
            onClick={openRenameMode}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Rename
          </button>

          <button
            type="button"
            disabled={controlsDisabled || activeProjectId === null}
            onClick={openDeleteConfirmation}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-700 hover:border-rose-200 hover:bg-rose-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Delete
          </button>

          <span className="hidden h-4 w-px bg-slate-200 sm:inline-block" aria-hidden="true" />

          <button
            type="button"
            disabled={controlsDisabled || !canExportProject}
            onClick={onExportProjectJson}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Export JSON
          </button>

          <button
            type="button"
            disabled={controlsDisabled}
            onClick={() => fileInputRef.current?.click()}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Import JSON
          </button>

          <input
            ref={fileInputRef}
            type="file"
            accept=".json,application/json"
            aria-label="Import BriefReady project JSON file"
            onChange={handleFileInputChange}
            className="sr-only"
          />
        </div>
      </div>

      {activeMode === "create" || activeMode === "rename" ? (
        <form
          onSubmit={handleSubmitName}
          className="mt-3 flex flex-col gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:flex-row sm:items-center"
        >
          <label
            htmlFor="project-name-input"
            className="shrink-0 text-xs font-semibold text-slate-700"
          >
            {activeMode === "create" ? "New project name:" : "Rename project:"}
          </label>
          <input
            id="project-name-input"
            type="text"
            value={nameInput}
            maxLength={120}
            placeholder={
              activeMode === "create"
                ? "e.g., Retail Commerce Redesign"
                : "Enter project name"
            }
            onChange={(event) => {
              setNameInput(event.target.value);
              if (formError) setFormError(null);
            }}
            className="min-w-0 flex-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
          <div className="flex items-center gap-2">
            <button
              type="submit"
              className="rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
            >
              {activeMode === "create" ? "Create" : "Save name"}
            </button>
            <button
              type="button"
              onClick={cancelMode}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              Cancel
            </button>
          </div>
          {formError ? (
            <p role="alert" className="text-xs font-medium text-rose-700">
              {formError}
            </p>
          ) : null}
        </form>
      ) : null}

      {activeMode === "confirm-delete" && activeProjectId ? (
        <div
          role="alert"
          className="mt-3 flex flex-col gap-2.5 rounded-lg border border-rose-200 bg-rose-50/80 p-3 sm:flex-row sm:items-center sm:justify-between"
        >
          <p className="text-xs leading-relaxed text-rose-900">
            Delete <strong>{activeProjectName}</strong> from this browser? Local snapshots and
            custom checklist items will be permanently removed unless exported to JSON first.
          </p>
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={handleConfirmDelete}
              className="rounded-md bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-600"
            >
              Confirm delete
            </button>
            <button
              type="button"
              onClick={cancelMode}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      {pendingCollision ? (
        <div
          role="alert"
          className="mt-3 space-y-2.5 rounded-lg border border-amber-200 bg-amber-50/90 p-3.5 text-xs text-amber-950"
        >
          <div>
            <p className="font-semibold text-amber-950">
              Imported project ID matches an existing workspace project
            </p>
            <p className="mt-1 leading-relaxed text-amber-900">
              Imported file <strong>{pendingCollision.importedProjectName}</strong> shares project
              ID <code className="rounded bg-amber-100 px-1 py-0.5">{pendingCollision.importedProjectId}</code>{" "}
              with saved project <strong>{pendingCollision.existingProjectName}</strong>. Choose how
              to resolve this before modifying browser storage.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => onResolveImportCollision("create_copy")}
              className="rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
            >
              Import as separate copy
            </button>
            <button
              type="button"
              onClick={() => onResolveImportCollision("replace")}
              className="rounded-md border border-amber-300 bg-white px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100"
            >
              Replace existing project
            </button>
            <button
              type="button"
              onClick={() => onResolveImportCollision("cancel")}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      {importError ? (
        <div
          role="alert"
          className="mt-3 flex flex-col gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900 sm:flex-row sm:items-center sm:justify-between"
        >
          <p>
            <strong>Import rejected:</strong> {importError} Existing saved projects were preserved.
          </p>
          <button
            type="button"
            onClick={onDismissImportError}
            className="shrink-0 self-start rounded-md border border-rose-200 bg-white px-2.5 py-1 text-xs font-medium text-rose-800 hover:bg-rose-100 sm:self-auto"
          >
            Dismiss
          </button>
        </div>
      ) : null}

      {storageError ? (
        <p
          role="alert"
          className="mt-3 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900"
        >
          <strong>Local workspace storage notice:</strong> {storageError}
        </p>
      ) : null}

      <p className="mt-3 border-t border-slate-100 pt-2.5 text-[11px] leading-relaxed text-slate-500">
        {disclosureText}
      </p>
    </section>
  );
}
