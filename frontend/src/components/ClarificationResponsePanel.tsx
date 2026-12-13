"use client";

import type { FormEvent, ReactNode } from "react";
import {
  extractHighlightSegments,
  MAX_CLIENT_REQUEST_CHARS,
  validateClarificationResponse,
} from "@/lib/api";
import type {
  ClarificationResolutionStatus,
  ClarificationSummary,
  HighlightTarget,
  QuestionResolutionRecord,
} from "@/types/brief";

interface ClarificationResponsePanelProps {
  hasAnalysis: boolean;
  value: string;
  onChange: (nextValue: string) => void;
  onSubmit: () => void;
  isSubmitting: boolean;
  errorMessage: string | null;
  errorDetails: string[];
  latestClarificationResponse: string | null;
  clarificationSummary: ClarificationSummary | null | undefined;
  highlightedEvidence: HighlightTarget | null;
  onClearHighlight: () => void;
  onHighlightEvidence?: (target: HighlightTarget) => void;
}

const RESOLUTION_BADGE_META: Record<
  ClarificationResolutionStatus,
  { label: string; className: string }
> = {
  ANSWERED: {
    label: "Answered",
    className: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  PARTIALLY_ANSWERED: {
    label: "Partially answered",
    className: "border-amber-200 bg-amber-50 text-amber-800",
  },
  UNANSWERED: {
    label: "Unanswered",
    className: "border-slate-200 bg-slate-100 text-slate-700",
  },
  SUPERSEDED: {
    label: "Superseded",
    className: "border-violet-200 bg-violet-50 text-violet-800",
  },
};

function renderHighlightedClarificationText(
  text: string,
  highlightedEvidence: HighlightTarget | null
): ReactNode {
  if (
    !highlightedEvidence ||
    highlightedEvidence.source_id !== "latest_clarification_response"
  ) {
    return text;
  }

  const segments = extractHighlightSegments(text, highlightedEvidence);
  if (!segments) {
    return text;
  }

  return (
    <>
      {segments.before}
      <mark className="rounded bg-amber-200/90 px-0.5 text-slate-950 ring-1 ring-amber-400">
        {segments.match}
      </mark>
      {segments.after}
    </>
  );
}

function QuestionResolutionItem({
  record,
  onHighlightEvidence,
}: {
  record: QuestionResolutionRecord;
  onHighlightEvidence?: (target: HighlightTarget) => void;
}) {
  const badge = RESOLUTION_BADGE_META[record.resolution_status];
  const firstVerifiedEvidence = record.evidence_items.find(
    (entry) =>
      entry.verification_status === "VERIFIED" &&
      entry.start_offset !== null &&
      entry.end_offset !== null
  );

  return (
    <li className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-semibold text-slate-900">{record.previous_question}</p>
        <span
          className={`inline-flex shrink-0 items-center rounded-md border px-2 py-0.5 text-[11px] font-medium ${badge.className}`}
        >
          {badge.label}
        </span>
      </div>
      <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{record.explanation}</p>
      {firstVerifiedEvidence ? (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5">
          <p className="min-w-0 text-xs text-slate-700">
            &ldquo;{firstVerifiedEvidence.quote}&rdquo;
          </p>
          {onHighlightEvidence &&
          firstVerifiedEvidence.source_id !== "previous_accepted_stage" &&
          firstVerifiedEvidence.start_offset !== null &&
          firstVerifiedEvidence.end_offset !== null ? (
            <button
              type="button"
              onClick={() =>
                onHighlightEvidence({
                  source_id: firstVerifiedEvidence.source_id,
                  quote: firstVerifiedEvidence.quote,
                  start_offset: firstVerifiedEvidence.start_offset,
                  end_offset: firstVerifiedEvidence.end_offset,
                })
              }
              className="shrink-0 rounded border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-800 hover:bg-indigo-100"
            >
              Highlight in source
            </button>
          ) : null}
        </div>
      ) : null}
    </li>
  );
}

export function ClarificationResponsePanel({
  hasAnalysis,
  value,
  onChange,
  onSubmit,
  isSubmitting,
  errorMessage,
  errorDetails,
  latestClarificationResponse,
  clarificationSummary,
  highlightedEvidence,
  onClearHighlight,
  onHighlightEvidence,
}: ClarificationResponsePanelProps) {
  if (!hasAnalysis && latestClarificationResponse === null) {
    return null;
  }

  const trimmedLength = value.trim().length;
  const validationMessage =
    value.length > 0 ? validateClarificationResponse(value) : null;
  const isClarificationHighlighted =
    highlightedEvidence !== null &&
    highlightedEvidence.source_id === "latest_clarification_response";

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!isSubmitting) {
      onSubmit();
    }
  }

  return (
    <section
      id="clarification-response-panel"
      aria-labelledby="clarification-response-heading"
      className="scroll-mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <div className="mb-4 flex flex-col gap-2 border-b border-slate-100 pb-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2
              id="clarification-response-heading"
              className="text-base font-semibold text-slate-900"
            >
              Latest clarification response
            </h2>
            <span className="inline-flex items-center rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-800">
              Latest-stage reconciliation
            </span>
          </div>
          <p className="mt-1 text-xs leading-relaxed text-slate-600">
            Your initial client request remains locked as the immutable baseline. Paste the
            client&apos;s latest reply below to reconcile questions, requirements, conflicts, and
            deliverables against the accepted snapshot.
          </p>
        </div>

        {isClarificationHighlighted ? (
          <button
            type="button"
            onClick={onClearHighlight}
            className="shrink-0 self-start rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-900 hover:bg-amber-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-600"
          >
            Clear highlight
          </button>
        ) : null}
      </div>

      <form onSubmit={handleSubmit} className="space-y-3" noValidate>
        <div>
          <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
            <label
              htmlFor="clarification-response-input"
              className="text-xs font-semibold text-slate-700"
            >
              Latest client clarification reply
            </label>
            <span className="text-[11px] text-slate-500 tabular-nums">
              {value.length.toLocaleString()} / {MAX_CLIENT_REQUEST_CHARS.toLocaleString()} chars
            </span>
          </div>
          <textarea
            id="clarification-response-input"
            rows={4}
            value={value}
            disabled={isSubmitting || !hasAnalysis}
            onChange={(event) => onChange(event.target.value)}
            placeholder="Paste the client's latest answer (for example: 'Use Razorpay only, no COD, deploy on our AWS VPC, launch in 6 weeks')."
            className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm leading-relaxed text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:cursor-not-allowed disabled:bg-slate-50 disabled:text-slate-500"
          />
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
            <span>
              Supports concise replies such as &ldquo;No COD&rdquo; or &ldquo;AWS&rdquo; without
              storing full conversation history.
            </span>
            {validationMessage && trimmedLength > 0 ? (
              <span className="font-medium text-amber-700">{validationMessage}</span>
            ) : null}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <button
            type="submit"
            disabled={isSubmitting || !hasAnalysis}
            className="inline-flex items-center justify-center rounded-lg bg-indigo-700 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSubmitting ? "Reconciling clarification…" : "Reconcile clarification"}
          </button>

          {value.trim().length > 0 ? (
            <button
              type="button"
              disabled={isSubmitting}
              onClick={() => onChange("")}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Clear reply draft
            </button>
          ) : null}
        </div>
      </form>

      {errorMessage ? (
        <div
          role="alert"
          className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-900"
        >
          <p className="font-semibold text-rose-950">{errorMessage}</p>
          <p className="mt-1 text-rose-800">
            Your previous accepted project brief and clarification snapshot remain intact.
          </p>
          {errorDetails.length > 0 ? (
            <ul className="mt-2 list-disc space-y-1 pl-4 text-rose-800">
              {errorDetails.map((detail, idx) => (
                <li key={`${detail}-${idx}`}>{detail}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      {latestClarificationResponse ? (
        <div className="mt-5 space-y-4 border-t border-slate-100 pt-4">
          <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                Accepted clarification text (evidence source)
              </h3>
              {isClarificationHighlighted ? (
                <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-900">
                  Showing highlighted passage
                </span>
              ) : null}
            </div>
            <div className="max-h-56 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-sm leading-relaxed text-slate-800 whitespace-pre-wrap break-words">
              {renderHighlightedClarificationText(
                latestClarificationResponse,
                highlightedEvidence
              )}
            </div>
          </div>

          {clarificationSummary ? (
            <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50/60 p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                    Reconciliation diff summary
                  </h3>
                  <p className="mt-1 text-xs leading-relaxed text-slate-700">
                    {clarificationSummary.concise_summary}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-medium text-emerald-800 tabular-nums">
                  Answered: {clarificationSummary.answered_count}
                </span>
                <span className="rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 font-medium text-amber-800 tabular-nums">
                  Partially answered: {clarificationSummary.partially_answered_count}
                </span>
                <span className="rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 tabular-nums">
                  Unanswered: {clarificationSummary.unanswered_count}
                </span>
                <span className="rounded-md border border-violet-200 bg-violet-50 px-2.5 py-1 font-medium text-violet-800 tabular-nums">
                  Superseded: {clarificationSummary.superseded_count}
                </span>
              </div>

              {clarificationSummary.new_requirements.length > 0 ||
              clarificationSummary.changed_requirements.length > 0 ||
              clarificationSummary.superseded_requirements.length > 0 ? (
                <div className="flex flex-wrap gap-2 text-xs">
                  {clarificationSummary.new_requirements.map((title, idx) => (
                    <span
                      key={`new-${idx}`}
                      className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-emerald-900"
                    >
                      New: {title}
                    </span>
                  ))}
                  {clarificationSummary.changed_requirements.map((title, idx) => (
                    <span
                      key={`chg-${idx}`}
                      className="rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-indigo-900"
                    >
                      Changed: {title}
                    </span>
                  ))}
                  {clarificationSummary.superseded_requirements.map((title, idx) => (
                    <span
                      key={`sup-${idx}`}
                      className="rounded-md border border-slate-300 bg-slate-100 px-2 py-0.5 text-slate-700"
                    >
                      Superseded: {title}
                    </span>
                  ))}
                </div>
              ) : null}

              {clarificationSummary.question_resolutions.length > 0 ? (
                <div className="space-y-2">
                  <h4 className="text-xs font-semibold text-slate-700">
                    Question resolution log ({clarificationSummary.question_resolutions.length})
                  </h4>
                  <ul className="space-y-2">
                    {clarificationSummary.question_resolutions.map((record) => (
                      <QuestionResolutionItem
                        key={record.question_id}
                        record={record}
                        onHighlightEvidence={onHighlightEvidence}
                      />
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
