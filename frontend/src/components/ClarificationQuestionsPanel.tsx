"use client";

import { ActionFeedbackBanner } from "@/components/ActionFeedbackBanner";
import {
  QUESTIONS_EXPORT_FILENAME,
  QUESTIONS_EXPORT_MIME_TYPE,
  copyTextToClipboard,
  downloadTextFile,
  formatClarificationQuestionsText,
} from "@/lib/export";
import { useTimedFeedback } from "@/lib/useTimedFeedback";
import type {
  ClarificationQuestion,
  ImpactLevel,
  RequirementItem,
} from "@/types/brief";

const PRIORITY_BADGE_STYLES: Record<
  ImpactLevel,
  { label: string; className: string }
> = {
  HIGH: {
    label: "High severity",
    className: "border-rose-200 bg-rose-50 text-rose-800",
  },
  MEDIUM: {
    label: "Medium severity",
    className: "border-amber-200 bg-amber-50 text-amber-800",
  },
  LOW: {
    label: "Low severity",
    className: "border-slate-200 bg-slate-100 text-slate-700",
  },
};

interface ClarificationQuestionsPanelProps {
  questions: ClarificationQuestion[];
  requirementMap: Map<string, RequirementItem>;
  highlightedQuestionId?: string | null;
  onSelectRequirement: (requirementId: string) => void;
}

export function ClarificationQuestionsPanel({
  questions,
  requirementMap,
  highlightedQuestionId = null,
  onSelectRequirement,
}: ClarificationQuestionsPanelProps) {
  const { feedback, showFeedback } = useTimedFeedback();
  const clientQuestions = questions.filter(
    (question) =>
      requirementMap.get(question.target_item_id)?.decision_owner !== "DEVELOPER" &&
      requirementMap.get(question.target_item_id)?.is_future_phase !== true
  );
  const canExport = clientQuestions.length > 0;

  async function handleCopyQuestions() {
    const text = formatClarificationQuestionsText(clientQuestions, requirementMap);
    const result = await copyTextToClipboard(text);
    if (result.ok) {
      showFeedback({
        kind: "success",
        message: "Copied clarification questions to clipboard.",
      });
    } else {
      showFeedback({ kind: "error", message: result.error });
    }
  }

  function handleDownloadQuestions() {
    const text = formatClarificationQuestionsText(clientQuestions, requirementMap);
    const result = downloadTextFile(
      text,
      QUESTIONS_EXPORT_FILENAME,
      QUESTIONS_EXPORT_MIME_TYPE
    );
    if (result.ok) {
      showFeedback({
        kind: "success",
        message: `Downloaded ${QUESTIONS_EXPORT_FILENAME}.`,
      });
    } else {
      showFeedback({ kind: "error", message: result.error });
    }
  }

  return (
    <section
      id="clarification-questions"
      aria-labelledby="clarification-questions-heading"
      className="scroll-mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <div className="mb-4 flex flex-col gap-3 border-b border-slate-100 pb-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2
              id="clarification-questions-heading"
              className="text-base font-semibold text-slate-900"
            >
              Clarification questions
            </h2>
            <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium tabular-nums text-slate-700">
              {clientQuestions.length} {clientQuestions.length === 1 ? "question" : "questions"}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-600">
            Client-facing questions linked to unclear requirements or missing client decisions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleCopyQuestions}
            disabled={!canExport}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Copy questions
          </button>
          <button
            type="button"
            onClick={handleDownloadQuestions}
            disabled={!canExport}
            className="rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1.5 text-xs font-medium text-indigo-800 transition-colors hover:bg-indigo-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Download .txt
          </button>
        </div>
      </div>

      {feedback ? (
        <div className="mb-4">
          <ActionFeedbackBanner feedback={feedback} />
        </div>
      ) : null}

      {clientQuestions.length > 0 ? (
        <ol className="space-y-3">
          {clientQuestions.map((question, index) => {
            const target = requirementMap.get(question.target_item_id);
            const statusLabel =
              question.target_status === "UNCLEAR" ? "Unclear" : "Missing";
            const statusClasses =
              question.target_status === "UNCLEAR"
                ? "border-amber-200 bg-amber-50 text-amber-800"
                : "border-slate-200 bg-slate-100 text-slate-700";

            const priorityBadge = question.impact_level
              ? PRIORITY_BADGE_STYLES[question.impact_level]
              : null;

            return (
              <li
                key={question.id}
                id={`question-${question.id}`}
                tabIndex={-1}
                className={`scroll-mt-6 rounded-lg border p-4 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600 ${
                  highlightedQuestionId === question.id
                    ? "border-indigo-400 bg-indigo-50/40 ring-2 ring-indigo-500/20"
                    : "border-slate-200 bg-slate-50/50"
                }`}
              >
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <span className="text-xs font-medium tabular-nums text-slate-500">
                    Question {index + 1}
                  </span>
                  <div className="flex flex-wrap items-center gap-2">
                    {priorityBadge ? (
                      <span
                        className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${priorityBadge.className}`}
                      >
                        {priorityBadge.label}
                      </span>
                    ) : null}
                    {question.linked_conflict_id ? (
                      <span className="inline-flex items-center rounded-md border border-rose-200 bg-rose-50 px-2 py-0.5 text-xs font-medium text-rose-800">
                        Conflict review
                      </span>
                    ) : null}
                    <span
                      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${statusClasses}`}
                    >
                      {statusLabel}
                    </span>
                    <button
                      type="button"
                      onClick={() => onSelectRequirement(question.target_item_id)}
                      className="inline-flex max-w-full items-center rounded-md border border-indigo-200 bg-white px-2.5 py-1 text-left text-xs font-medium break-words text-indigo-700 transition-colors hover:bg-indigo-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                    >
                      View requirement: {target ? target.title : question.target_item_id}
                    </button>
                  </div>
                </div>

                <p className="mt-2 max-w-prose text-sm font-medium leading-relaxed text-slate-900">
                  {question.question}
                </p>

                {question.rationale || question.impact_reason ? (
                  <p className="mt-1.5 max-w-prose text-xs leading-relaxed text-slate-600">
                    {question.rationale ?? question.impact_reason}
                  </p>
                ) : null}

                {question.risk_if_unresolved ? (
                  <p className="mt-1.5 max-w-prose text-xs leading-relaxed text-slate-700">
                    <span className="font-medium text-slate-900">Risk if unresolved: </span>
                    {question.risk_if_unresolved}
                  </p>
                ) : null}
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 py-4 text-sm text-slate-600">
          No clarification questions are needed for this request.
        </p>
      )}
    </section>
  );
}
