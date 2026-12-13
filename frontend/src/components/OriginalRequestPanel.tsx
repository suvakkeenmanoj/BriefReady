import type { ReactNode } from "react";
import {
  extractHighlightSegments,
  formatEvidenceSourceLabel,
} from "@/lib/api";
import type { HighlightTarget } from "@/types/brief";

interface OriginalRequestPanelProps {
  originalRequest: string;
  warnings: string[];
  highlightedEvidence: HighlightTarget | null;
  onClearHighlight: () => void;
}

function renderHighlightedText(
  text: string,
  highlightedEvidence: HighlightTarget | null
): ReactNode {
  if (!highlightedEvidence || highlightedEvidence.source_id !== "original_request") {
    return text;
  }

  const segments = extractHighlightSegments(text, highlightedEvidence);
  if (!segments) {
    return text;
  }

  return (
    <>
      {segments.before}
      <mark className="rounded bg-indigo-100 px-0.5 text-slate-950 ring-1 ring-indigo-300">
        {segments.match}
      </mark>
      {segments.after}
    </>
  );
}

export function OriginalRequestPanel({
  originalRequest,
  warnings,
  highlightedEvidence,
  onClearHighlight,
}: OriginalRequestPanelProps) {
  const isLatestClarificationSource =
    highlightedEvidence !== null &&
    highlightedEvidence.source_id === "latest_clarification_response";
  const isPreviousStageSource =
    highlightedEvidence !== null &&
    highlightedEvidence.source_id === "previous_accepted_stage";

  return (
    <aside
      id="original-request-panel"
      aria-labelledby="original-request-heading"
      className="scroll-mt-6 space-y-4 lg:sticky lg:top-6"
    >
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2
              id="original-request-heading"
              className="text-sm font-semibold text-slate-900"
            >
              Original request
            </h2>
            <p className="text-xs text-slate-500">
              Preserved verbatim as the source of evidence
            </p>
          </div>
          {highlightedEvidence ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-700">
                {formatEvidenceSourceLabel(highlightedEvidence.source_id)}
              </span>
              <button
                type="button"
                onClick={onClearHighlight}
                className="rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-800 hover:bg-indigo-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
              >
                Clear highlight
              </button>
            </div>
          ) : null}
        </div>

        {isLatestClarificationSource ? (
          <p className="mb-2.5 rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900">
            Selected evidence comes from the latest client clarification rather than the
            immutable baseline request. View the highlighted passage in the{" "}
            <a
              href="#clarification-response-panel"
              className="font-semibold underline hover:text-amber-950"
            >
              Latest clarification response
            </a>{" "}
            panel.
          </p>
        ) : null}

        {isPreviousStageSource ? (
          <p className="mb-2.5 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700">
            Selected evidence is retained as provenance from a previous accepted stage
            rather than the current verbatim baseline or latest clarification text.
          </p>
        ) : null}

        <div className="max-h-[420px] overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-sm leading-relaxed text-slate-800 whitespace-pre-wrap break-words">
          {renderHighlightedText(originalRequest, highlightedEvidence)}
        </div>
      </div>

      {warnings.length > 0 ? (
        <div
          role="status"
          aria-live="polite"
          className="rounded-xl border border-amber-200 bg-amber-50/80 p-4 text-sm text-amber-950"
        >
          <h3 className="text-xs font-semibold text-amber-900">
            Verification adjustments ({warnings.length})
          </h3>
          <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-amber-900">
            {warnings.map((warning, idx) => (
              <li key={`${warning}-${idx}`}>{warning}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </aside>
  );
}
