import type { EvidenceStatus, RequirementItem, RequirementStatus } from "@/types/brief";

interface RequirementCardProps {
  item: RequirementItem;
  isHighlighted: boolean;
  onHighlightQuote: (quote: string) => void;
}

const STATUS_BADGE_STYLES: Record<
  RequirementStatus,
  { label: string; className: string }
> = {
  CONFIRMED: {
    label: "Confirmed",
    className: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  UNCLEAR: {
    label: "Unclear",
    className: "border-amber-200 bg-amber-50 text-amber-800",
  },
  MISSING: {
    label: "Missing",
    className: "border-slate-200 bg-slate-100 text-slate-700",
  },
};

const EVIDENCE_BADGE_STYLES: Record<
  EvidenceStatus,
  { label: string; className: string }
> = {
  VERIFIED: {
    label: "Verified quote",
    className: "border-emerald-200 bg-white text-emerald-700",
  },
  UNSUPPORTED: {
    label: "Unsupported evidence",
    className: "border-red-200 bg-red-50 text-red-800",
  },
  NOT_APPLICABLE: {
    label: "Not in request",
    className: "border-slate-200 bg-white text-slate-600",
  },
};

export function RequirementCard({
  item,
  isHighlighted,
  onHighlightQuote,
}: RequirementCardProps) {
  const statusBadge = STATUS_BADGE_STYLES[item.status];
  const evidenceBadge = EVIDENCE_BADGE_STYLES[item.evidence_status];

  return (
    <article
      id={`req-${item.id}`}
      tabIndex={-1}
      className={`scroll-mt-6 rounded-lg border p-4 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600 ${
        isHighlighted
          ? "border-indigo-400 bg-indigo-50/40 ring-2 ring-indigo-500/20"
          : "border-slate-200 bg-white"
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">{item.title}</h3>
        <div className="flex flex-wrap items-center gap-1.5">
          <span
            className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${statusBadge.className}`}
          >
            {statusBadge.label}
          </span>
          <span
            className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${evidenceBadge.className}`}
          >
            {evidenceBadge.label}
          </span>
        </div>
      </div>

      <p className="mt-2 max-w-prose text-sm leading-relaxed text-slate-700">
        {item.description}
      </p>

      {item.evidence_quote ? (
        <div className="mt-3 rounded-md border-l-2 border-indigo-500 bg-slate-50 px-3 py-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-500">
              Source quotation
            </span>
            <button
              type="button"
              onClick={() => onHighlightQuote(item.evidence_quote!)}
              className="text-xs font-medium text-indigo-700 hover:text-indigo-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
            >
              Highlight in request
            </button>
          </div>
          <blockquote className="mt-1 text-sm italic text-slate-800 whitespace-pre-wrap break-words">
            &ldquo;{item.evidence_quote}&rdquo;
          </blockquote>
        </div>
      ) : null}

      {item.evidence_note ? (
        <p className="mt-3 rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900">
          {item.evidence_note}
        </p>
      ) : null}
    </article>
  );
}
