"use client";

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
import type { DeliverableItem, RequirementItem } from "@/types/brief";

interface DeliverablesChecklistPanelProps {
  deliverables: DeliverableItem[];
  requirementMap: Map<string, RequirementItem>;
  onToggleDeliverable: (deliverableId: string) => void;
  onSelectRequirement: (requirementId: string) => void;
}

export function DeliverablesChecklistPanel({
  deliverables,
  requirementMap,
  onToggleDeliverable,
  onSelectRequirement,
}: DeliverablesChecklistPanelProps) {
  const { feedback, showFeedback } = useTimedFeedback();
  const progress = calculateChecklistProgress(deliverables);
  const canExport = deliverables.length > 0;

  async function handleCopyDeliverables() {
    const text = formatDeliverablesText(deliverables, requirementMap);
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
    const text = formatDeliverablesText(deliverables, requirementMap);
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

      {deliverables.length > 0 ? (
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
    </section>
  );
}
