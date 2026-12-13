"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { ActionFeedbackBanner } from "@/components/ActionFeedbackBanner";
import {
  DELIVERABLES_EXPORT_FILENAME,
  DELIVERABLES_EXPORT_MIME_TYPE,
  calculateChecklistProgress,
  copyTextToClipboard,
  downloadTextFile,
  formatDeliverablesText,
} from "@/lib/export";
import { useTimedFeedback } from "@/lib/useTimedFeedback";
import type {
  CustomChecklistItem,
  DeliverableItem,
  RequirementItem,
} from "@/types/brief";

interface DeliverablesChecklistPanelProps {
  deliverables: DeliverableItem[];
  customTasks?: CustomChecklistItem[];
  requirementMap: Map<string, RequirementItem>;
  onToggleDeliverable: (deliverableId: string) => void;
  onSelectRequirement: (requirementId: string) => void;
  onAddCustomTask?: (title: string, description: string) => void;
  onEditCustomTask?: (taskId: string, title: string, description: string) => void;
  onToggleCustomTask?: (taskId: string) => void;
  onRemoveCustomTask?: (taskId: string) => void;
}

export function DeliverablesChecklistPanel({
  deliverables,
  customTasks = [],
  requirementMap,
  onToggleDeliverable,
  onSelectRequirement,
  onAddCustomTask,
  onEditCustomTask,
  onToggleCustomTask,
  onRemoveCustomTask,
}: DeliverablesChecklistPanelProps) {
  const { feedback, showFeedback } = useTimedFeedback();
  const [newTaskTitle, setNewTaskTitle] = useState("");
  const [newTaskDescription, setNewTaskDescription] = useState("");
  const [newTaskError, setNewTaskError] = useState<string | null>(null);
  const [editingTaskId, setEditingTaskId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editError, setEditError] = useState<string | null>(null);

  const progress = calculateChecklistProgress(deliverables, customTasks);
  const canExport = deliverables.length > 0 || customTasks.length > 0;

  async function handleCopyDeliverables() {
    const text = formatDeliverablesText(deliverables, requirementMap, customTasks);
    const result = await copyTextToClipboard(text);
    if (result.ok) {
      showFeedback({
        kind: "success",
        message: "Copied confirmed deliverables checklist to clipboard.",
      });
    } else {
      showFeedback({ kind: "error", message: result.error });
    }
  }

  function handleDownloadDeliverables() {
    const text = formatDeliverablesText(deliverables, requirementMap, customTasks);
    const result = downloadTextFile(
      text,
      DELIVERABLES_EXPORT_FILENAME,
      DELIVERABLES_EXPORT_MIME_TYPE
    );
    if (result.ok) {
      showFeedback({
        kind: "success",
        message: `Downloaded ${DELIVERABLES_EXPORT_FILENAME}.`,
      });
    } else {
      showFeedback({ kind: "error", message: result.error });
    }
  }

  function handleAddTaskSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!onAddCustomTask) return;
    const trimmedTitle = newTaskTitle.trim();
    if (!trimmedTitle) {
      setNewTaskError("Enter a title for the custom checklist task.");
      return;
    }
    onAddCustomTask(trimmedTitle, newTaskDescription.trim());
    setNewTaskTitle("");
    setNewTaskDescription("");
    setNewTaskError(null);
  }

  function startEditingTask(task: CustomChecklistItem) {
    setEditingTaskId(task.id);
    setEditTitle(task.title);
    setEditDescription(task.description);
    setEditError(null);
  }

  function handleSaveEditTask(event: FormEvent<HTMLFormElement>, taskId: string) {
    event.preventDefault();
    if (!onEditCustomTask) return;
    const trimmedTitle = editTitle.trim();
    if (!trimmedTitle) {
      setEditError("Custom task title cannot be empty.");
      return;
    }
    onEditCustomTask(taskId, trimmedTitle, editDescription.trim());
    setEditingTaskId(null);
    setEditTitle("");
    setEditDescription("");
    setEditError(null);
  }

  return (
    <section
      id="deliverables-checklist"
      aria-labelledby="deliverables-heading"
      className="scroll-mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <div className="mb-4 flex flex-col gap-3 border-b border-slate-100 pb-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2
              id="deliverables-heading"
              className="text-base font-semibold text-slate-900"
            >
              Deliverables checklist
            </h2>
            <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium tabular-nums text-slate-700">
              {progress.completed} / {progress.total} checked ({progress.percent}%)
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-600">
            Actionable deliverables generated strictly from verified confirmed requirements.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleCopyDeliverables}
            disabled={!canExport}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Copy checklist
          </button>
          <button
            type="button"
            onClick={handleDownloadDeliverables}
            disabled={!canExport}
            className="rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1.5 text-xs font-medium text-indigo-800 transition-colors hover:bg-indigo-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Download .txt
          </button>
        </div>
      </div>

      {canExport ? (
        <div className="mb-4 space-y-1.5">
          <div
            role="progressbar"
            aria-label="Deliverables completion progress"
            aria-valuenow={progress.completed}
            aria-valuemin={0}
            aria-valuemax={progress.total}
            className="h-2 w-full overflow-hidden rounded-full bg-slate-100"
          >
            <div
              className="h-full rounded-full bg-indigo-700 transition-[width] duration-200 motion-reduce:transition-none"
              style={{ width: `${progress.percent}%` }}
            />
          </div>
          <p className="text-xs text-slate-500">
            Completion tracks your workspace progress only and does not verify client delivery.
          </p>
        </div>
      ) : null}

      {feedback ? (
        <div className="mb-4">
          <ActionFeedbackBanner feedback={feedback} />
        </div>
      ) : null}

      {deliverables.length > 0 ? (
        <ul className="space-y-2.5">
          {deliverables.map((item) => {
            const sourceReq = requirementMap.get(item.source_requirement_id);
            const checkboxId = `deliverable-${item.id}`;

            return (
              <li
                key={item.id}
                className="flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50/50 p-3.5"
              >
                <input
                  id={checkboxId}
                  type="checkbox"
                  checked={item.completed}
                  onChange={() => onToggleDeliverable(item.id)}
                  className="mt-1 h-4 w-4 shrink-0 rounded border-slate-300 text-indigo-700 focus:ring-2 focus:ring-indigo-600/30"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <label
                      htmlFor={checkboxId}
                      className={`cursor-pointer text-sm font-medium ${
                        item.completed
                          ? "text-slate-500 line-through"
                          : "text-slate-900"
                      }`}
                    >
                      {item.title}
                    </label>
                    <button
                      type="button"
                      onClick={() => onSelectRequirement(item.source_requirement_id)}
                      className="self-start rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800 transition-colors hover:bg-emerald-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 sm:self-auto"
                    >
                      Source: {sourceReq ? sourceReq.title : item.source_requirement_id}
                    </button>
                  </div>
                  <p className="mt-1 max-w-prose text-xs leading-relaxed text-slate-600">
                    {item.description}
                  </p>
                </div>
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 py-4 text-sm text-slate-600">
          No committed deliverables yet. Deliverables are generated only from confirmed requirements with verified evidence.
        </p>
      )}

      {onAddCustomTask || customTasks.length > 0 ? (
        <div className="mt-5 space-y-3 border-t border-slate-100 pt-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                Custom workspace tasks ({customTasks.length})
              </h3>
              <p className="text-xs text-slate-500">
                Developer notes saved locally with this project — never treated as verified client requirements.
              </p>
            </div>
          </div>

          {customTasks.length > 0 ? (
            <ul className="space-y-2">
              {customTasks.map((task) => {
                const checkboxId = `custom-task-${task.id}`;
                const isEditing = editingTaskId === task.id;

                return (
                  <li
                    key={task.id}
                    className="rounded-lg border border-slate-200 bg-white p-3"
                  >
                    {isEditing ? (
                      <form
                        onSubmit={(event) => handleSaveEditTask(event, task.id)}
                        className="space-y-2"
                      >
                        <input
                          type="text"
                          aria-label="Edit custom task title"
                          value={editTitle}
                          maxLength={140}
                          onChange={(event) => {
                            setEditTitle(event.target.value);
                            if (editError) setEditError(null);
                          }}
                          className="w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                        />
                        <input
                          type="text"
                          aria-label="Edit custom task description"
                          value={editDescription}
                          maxLength={300}
                          placeholder="Optional implementation note"
                          onChange={(event) => setEditDescription(event.target.value)}
                          className="w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs text-slate-700 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                        />
                        {editError ? (
                          <p role="alert" className="text-xs text-rose-700">
                            {editError}
                          </p>
                        ) : null}
                        <div className="flex items-center gap-2">
                          <button
                            type="submit"
                            className="rounded-md bg-indigo-700 px-2.5 py-1 text-xs font-semibold text-white hover:bg-indigo-800"
                          >
                            Save task
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setEditingTaskId(null);
                              setEditError(null);
                            }}
                            className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            Cancel
                          </button>
                        </div>
                      </form>
                    ) : (
                      <div className="flex items-start gap-3">
                        <input
                          id={checkboxId}
                          type="checkbox"
                          checked={task.completed}
                          onChange={() => onToggleCustomTask?.(task.id)}
                          className="mt-0.5 h-4 w-4 shrink-0 rounded border-slate-300 text-indigo-700 focus:ring-2 focus:ring-indigo-600/30"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <label
                                htmlFor={checkboxId}
                                className={`cursor-pointer text-sm font-medium ${
                                  task.completed
                                    ? "text-slate-500 line-through"
                                    : "text-slate-900"
                                }`}
                              >
                                {task.title}
                              </label>
                              <span className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
                                Custom task
                              </span>
                            </div>
                            <div className="flex items-center gap-1.5">
                              {onEditCustomTask ? (
                                <button
                                  type="button"
                                  onClick={() => startEditingTask(task)}
                                  className="rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                                >
                                  Edit
                                </button>
                              ) : null}
                              {onRemoveCustomTask ? (
                                <button
                                  type="button"
                                  onClick={() => onRemoveCustomTask(task.id)}
                                  className="rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-medium text-rose-700 hover:border-rose-200 hover:bg-rose-50"
                                >
                                  Remove
                                </button>
                              ) : null}
                            </div>
                          </div>
                          {task.description ? (
                            <p className="mt-1 text-xs leading-relaxed text-slate-600">
                              {task.description}
                            </p>
                          ) : null}
                        </div>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          ) : null}

          {onAddCustomTask ? (
            <form
              onSubmit={handleAddTaskSubmit}
              className="grid gap-2 rounded-lg border border-slate-200 bg-slate-50/70 p-3 sm:grid-cols-[1fr_1fr_auto] sm:items-center"
            >
              <input
                type="text"
                aria-label="Custom checklist task title"
                placeholder="Add custom task (e.g., Prepare DNS handoff doc)"
                value={newTaskTitle}
                maxLength={140}
                onChange={(event) => {
                  setNewTaskTitle(event.target.value);
                  if (newTaskError) setNewTaskError(null);
                }}
                className="min-w-0 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              />
              <input
                type="text"
                aria-label="Custom checklist task notes"
                placeholder="Optional developer note"
                value={newTaskDescription}
                maxLength={300}
                onChange={(event) => setNewTaskDescription(event.target.value)}
                className="min-w-0 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              />
              <button
                type="submit"
                className="rounded-md bg-slate-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
              >
                Add task
              </button>
              {newTaskError ? (
                <p role="alert" className="text-xs font-medium text-rose-700 sm:col-span-3">
                  {newTaskError}
                </p>
              ) : null}
            </form>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
