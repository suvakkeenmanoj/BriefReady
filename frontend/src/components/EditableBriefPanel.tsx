"use client";

import { ActionFeedbackBanner } from "@/components/ActionFeedbackBanner";
import {
  BRIEF_EXPORT_FILENAME,
  BRIEF_EXPORT_MIME_TYPE,
  copyTextToClipboard,
  downloadTextFile,
  isBriefEdited,
  validateBriefDraft,
} from "@/lib/export";
import { useTimedFeedback } from "@/lib/useTimedFeedback";
import type {
  ClarificationQuestion,
  DeliverableItem,
  ProjectBrief,
  RequirementItem,
} from "@/types/brief";

interface EditableBriefPanelProps {
  brief: ProjectBrief;
  draftMarkdown: string;
  onChangeDraft: (nextMarkdown: string) => void;
  onResetDraft: () => void;
  analysisRequirements?: readonly RequirementItem[];
  analysisQuestions?: readonly ClarificationQuestion[];
  deliverables?: readonly DeliverableItem[];
}

function isDeferredRequirement(req: RequirementItem): boolean {
  return (
    req.is_future_phase === true &&
    req.status !== "CONFIRMED" &&
    req.change_status !== "SUPERSEDED" &&
    req.change_status !== "CONFLICTED"
  );
}

export function EditableBriefPanel({
  brief,
  draftMarkdown,
  onChangeDraft,
  onResetDraft,
  analysisRequirements = [],
  analysisQuestions = [],
  deliverables,
}: EditableBriefPanelProps) {
  const { feedback, showFeedback } = useTimedFeedback();

  const edited = isBriefEdited(draftMarkdown, brief.rendered_markdown);
  const draftValidationError = validateBriefDraft(draftMarkdown);
  const canExport = draftValidationError === null;

  const activeDeliverables = deliverables ?? brief.deliverables;

  const futurePhaseNotes =
    brief.future_phase_scope !== undefined
      ? brief.future_phase_scope
      : analysisRequirements
          .filter(isDeferredRequirement)
          .map((req) => `${req.title}: ${req.description}`);

  const supersededNotes =
    brief.superseded_scope !== undefined
      ? brief.superseded_scope
      : analysisRequirements
          .filter((req) => req.change_status === "SUPERSEDED")
          .map((req) => `${req.title}: ${req.description}`);

  const developerNotes =
    brief.developer_notes !== undefined
      ? brief.developer_notes
      : analysisRequirements
          .filter(
            (req) =>
              req.status !== "CONFIRMED" &&
              req.change_status !== "SUPERSEDED" &&
              !isDeferredRequirement(req) &&
              req.decision_owner === "DEVELOPER"
          )
          .map(
            (req) =>
              `${req.impact_level ? `[${req.impact_level}] ` : ""}${req.title}: ${req.description}`
          );

  const clientClarificationQuestions =
    brief.client_clarification_questions !== undefined
      ? brief.client_clarification_questions
      : (() => {
          const reqMap = new Map(analysisRequirements.map((req) => [req.id, req]));
          return analysisQuestions
            .filter((question) => {
              const target = reqMap.get(question.target_item_id);
              if (!target) {
                return true;
              }
              return (
                target.decision_owner !== "DEVELOPER" &&
                target.status !== "CONFIRMED" &&
                target.change_status !== "SUPERSEDED" &&
                !isDeferredRequirement(target)
              );
            })
            .map((question) => {
              const target = reqMap.get(question.target_item_id);
              const title = target ? target.title : question.target_item_id;
              const levelPrefix = question.impact_level
                ? `${question.impact_level} — `
                : "";
              return `[${levelPrefix}${title}] ${question.question}`;
            });
        })();

  async function handleCopyMarkdown() {
    const result = await copyTextToClipboard(draftMarkdown);
    if (result.ok) {
      showFeedback({ kind: "success", message: "Copied Markdown brief to clipboard." });
    } else {
      showFeedback({ kind: "error", message: result.error });
    }
  }

  function handleDownloadMarkdown() {
    const result = downloadTextFile(
      draftMarkdown,
      BRIEF_EXPORT_FILENAME,
      BRIEF_EXPORT_MIME_TYPE
    );
    if (result.ok) {
      showFeedback({ kind: "success", message: `Downloaded ${BRIEF_EXPORT_FILENAME}.` });
    } else {
      showFeedback({ kind: "error", message: result.error });
    }
  }

  function handleReset() {
    onResetDraft();
    showFeedback({ kind: "success", message: "Restored generated project brief." });
  }

  return (
    <section
      id="project-brief"
      aria-labelledby="project-brief-heading"
      className="scroll-mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <div className="mb-4 flex flex-col gap-3 border-b border-slate-100 pb-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2
              id="project-brief-heading"
              className="text-base font-semibold text-slate-900"
            >
              Project brief
            </h2>
            <span
              className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${
                edited
                  ? "border-amber-200 bg-amber-50 text-amber-800"
                  : "border-slate-200 bg-slate-100 text-slate-700"
              }`}
            >
              {edited ? "Custom draft (edits preserved)" : "Generated version"}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-600">
            Built exclusively from verified confirmed requirements; unresolved items stay marked{" "}
            <code className="rounded bg-slate-100 px-1 py-0.5 text-[11px] text-slate-800">
              [To be confirmed]
            </code>
            .
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleCopyMarkdown}
            disabled={!canExport}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Copy markdown
          </button>
          <button
            type="button"
            onClick={handleDownloadMarkdown}
            disabled={!canExport}
            className="rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1.5 text-xs font-medium text-indigo-800 transition-colors hover:bg-indigo-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Download .md
          </button>
          {edited ? (
            <button
              type="button"
              onClick={handleReset}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
            >
              Restore generated brief
            </button>
          ) : null}
        </div>
      </div>

      {feedback ? (
        <div className="mb-4">
          <ActionFeedbackBanner feedback={feedback} />
        </div>
      ) : null}

      <div className="space-y-4">
        <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
          <h3 className="text-xs font-semibold text-slate-700">Verified summary</h3>
          <p className="mt-1 max-w-prose text-sm leading-relaxed text-slate-800">
            {brief.summary}
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-lg border border-emerald-200/80 bg-emerald-50/30 p-3.5">
            <h3 className="text-xs font-semibold text-emerald-900">
              Confirmed scope ({brief.confirmed_scope.length})
            </h3>
            {brief.confirmed_scope.length > 0 ? (
              <ul className="mt-2 list-disc space-y-1.5 pl-4 text-sm text-slate-800">
                {brief.confirmed_scope.map((entry, idx) => (
                  <li key={`${entry}-${idx}`}>{entry}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-xs text-slate-600">
                [To be confirmed] No verified requirements have been confirmed yet.
              </p>
            )}
          </div>

          <div className="rounded-lg border border-amber-200/80 bg-amber-50/30 p-3.5">
            <h3 className="text-xs font-semibold text-amber-900">
              Unresolved decisions ({brief.unresolved_decisions.length})
            </h3>
            {brief.unresolved_decisions.length > 0 ? (
              <ul className="mt-2 list-disc space-y-1.5 pl-4 text-sm text-slate-800">
                {brief.unresolved_decisions.map((entry, idx) => (
                  <li key={`${entry}-${idx}`}>{entry}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-xs text-slate-600">
                All extracted decisions are confirmed.
              </p>
            )}
          </div>
        </div>

        {futurePhaseNotes.length > 0 ? (
          <div className="rounded-lg border border-sky-200/80 bg-sky-50/30 p-3.5">
            <h3 className="text-xs font-semibold text-sky-900">
              Future-phase scope notes ({futurePhaseNotes.length})
            </h3>
            <ul className="mt-2 list-disc space-y-1.5 pl-4 text-sm text-slate-800">
              {futurePhaseNotes.map((entry, idx) => (
                <li key={`${entry}-${idx}`}>{entry}</li>
              ))}
            </ul>
          </div>
        ) : null}

        {supersededNotes.length > 0 ? (
          <div className="rounded-lg border border-rose-200/80 bg-rose-50/30 p-3.5">
            <h3 className="text-xs font-semibold text-rose-900">
              Superseded or removed from scope ({supersededNotes.length})
            </h3>
            <ul className="mt-2 list-disc space-y-1.5 pl-4 text-sm text-slate-800">
              {supersededNotes.map((entry, idx) => (
                <li key={`${entry}-${idx}`}>{entry}</li>
              ))}
            </ul>
          </div>
        ) : null}

        {clientClarificationQuestions.length > 0 ? (
          <div className="rounded-lg border border-indigo-200/80 bg-indigo-50/30 p-3.5">
            <h3 className="text-xs font-semibold text-indigo-900">
              Client clarification questions ({clientClarificationQuestions.length})
            </h3>
            <ol className="mt-2 list-decimal space-y-1.5 pl-5 text-sm text-slate-800">
              {clientClarificationQuestions.map((entry, idx) => (
                <li key={`${entry}-${idx}`}>{entry}</li>
              ))}
            </ol>
          </div>
        ) : null}

        {developerNotes.length > 0 ? (
          <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
            <h3 className="text-xs font-semibold text-slate-800">
              Developer implementation notes ({developerNotes.length})
            </h3>
            <ul className="mt-2 list-disc space-y-1.5 pl-4 text-sm text-slate-700">
              {developerNotes.map((entry, idx) => (
                <li key={`${entry}-${idx}`}>{entry}</li>
              ))}
            </ul>
          </div>
        ) : null}

        <div className="rounded-lg border border-slate-200 bg-slate-50/60 p-3.5">
          <h3 className="text-xs font-semibold text-slate-800">
            Deliverables checklist ({activeDeliverables.length})
          </h3>
          {activeDeliverables.length > 0 ? (
            <ul className="mt-2 space-y-1.5 text-sm text-slate-800">
              {activeDeliverables.map((item) => (
                <li key={item.id} className="flex items-start gap-2">
                  <span
                    className={`mt-0.5 inline-block shrink-0 rounded px-1.5 py-0.5 font-mono text-[11px] font-medium ${
                      item.completed
                        ? "bg-emerald-100 text-emerald-900"
                        : "bg-slate-200/80 text-slate-700"
                    }`}
                  >
                    {item.completed ? "[x]" : "[ ]"}
                  </span>
                  <span>
                    <span className="font-medium text-slate-900">{item.title}</span>
                    {item.description ? `: ${item.description}` : ""}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-xs text-slate-600">
              No committed deliverables yet. Deliverables require confirmed requirements.
            </p>
          )}
        </div>

        <div>
          <div className="mb-1.5 flex items-center justify-between gap-2">
            <label
              htmlFor="editable-brief-markdown"
              className="text-xs font-semibold text-slate-700"
            >
              Editable brief draft (Markdown)
            </label>
            <span className="text-xs text-slate-500">
              {edited ? "Edited locally" : "Matches generated brief"}
            </span>
          </div>
          <textarea
            id="editable-brief-markdown"
            rows={10}
            value={draftMarkdown}
            onChange={(event) => onChangeDraft(event.target.value)}
            aria-invalid={draftValidationError !== null}
            aria-describedby="editable-brief-help"
            className={`block w-full resize-y rounded-lg border bg-white px-3.5 py-3 font-mono text-xs leading-relaxed text-slate-900 focus:outline-none focus:ring-2 ${
              draftValidationError
                ? "border-amber-400 focus:border-amber-600 focus:ring-amber-500/20"
                : "border-slate-300 focus:border-indigo-600 focus:ring-indigo-600/20"
            }`}
          />
          {draftValidationError ? (
            <p
              id="editable-brief-help"
              role="alert"
              className="mt-1.5 text-xs font-medium text-amber-800"
            >
              {draftValidationError}
            </p>
          ) : (
            <p id="editable-brief-help" className="mt-1.5 text-xs text-slate-500">
              Editing this draft never alters the preserved original client request or verified requirement records.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
