import type { ReactNode } from "react";

interface OriginalRequestPanelProps {
  originalRequest: string;
  warnings: string[];
  highlightedQuote: string | null;
  onClearHighlight: () => void;
}

function renderHighlightedText(text: string, quote: string | null): ReactNode {
  if (!quote) {
    return text;
  }

  const index = text.indexOf(quote);
  if (index === -1) {
    return text;
  }

  const before = text.slice(0, index);
  const match = text.slice(index, index + quote.length);
  const after = text.slice(index + quote.length);

  return (
    <>
      {before}
      <mark className="rounded bg-indigo-100 px-0.5 text-slate-950 ring-1 ring-indigo-300">
        {match}
      </mark>
      {after}
    </>
  );
}

export function OriginalRequestPanel({
  originalRequest,
  warnings,
  highlightedQuote,
  onClearHighlight,
}: OriginalRequestPanelProps) {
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
          {highlightedQuote ? (
            <button
              type="button"
              onClick={onClearHighlight}
              className="rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-800 hover:bg-indigo-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
            >
              Clear highlight
            </button>
          ) : null}
        </div>

        <div className="max-h-[420px] overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-sm leading-relaxed text-slate-800 whitespace-pre-wrap break-words">
          {renderHighlightedText(originalRequest, highlightedQuote)}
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
