import { formatEvidenceSourceLabel } from "@/lib/api";
import type {
  EvidenceItem,
  EvidenceStatus,
  HighlightTarget,
  ImpactLevel,
  RequirementItem,
  RequirementStatus,
} from "@/types/brief";

const IMPACT_BADGE_STYLES: Record<
  ImpactLevel,
  { label: string; className: string }
> = {
  HIGH: {
    label: "High impact",
    className: "border-rose-200 bg-rose-50 text-rose-800",
  },
  MEDIUM: {
    label: "Medium impact",
    className: "border-amber-200 bg-amber-50 text-amber-800",
  },
  LOW: {
    label: "Low impact",
    className: "border-slate-200 bg-slate-100 text-slate-700",
  },
};

interface RequirementCardProps {
  item: RequirementItem;
  isHighlighted: boolean;
  onHighlightEvidence: (target: HighlightTarget) => void;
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
  onHighlightEvidence,
}: RequirementCardProps) {
  const statusBadge = STATUS_BADGE_STYLES[item.status];
  const evidenceBadge = EVIDENCE_BADGE_STYLES[item.evidence_status];
  const impactBadge =
    item.status !== "CONFIRMED" && item.impact_level
      ? IMPACT_BADGE_STYLES[item.impact_level]
      : null;
  const displayedPassages: EvidenceItem[] =
    item.evidence_items && item.evidence_items.length > 0
      ? item.evidence_items
      : item.evidence_quote
        ? [
            {
              source_id: "original_request",
              quote: item.evidence_quote,
              start_offset: null,
              end_offset: null,
              verification_status: item.evidence_status,
            },
          ]
        : [];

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
          {impactBadge ? (
            <span
              className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${impactBadge.className}`}
            >
              {impactBadge.label}
            </span>
          ) : null}
        </div>
      </div>

      <p className="mt-2 max-w-prose text-sm leading-relaxed text-slate-700">
        {item.description}
      </p>

      {displayedPassages.length > 0 ? (
        <div className="mt-3 space-y-2">
          {displayedPassages.map((passage, idx) => (
            <div
              key={`${passage.source_id}-${passage.start_offset ?? "na"}-${passage.end_offset ?? idx}-${idx}`}
              className="rounded-md border border-slate-200 border-l-2 border-l-indigo-500 bg-slate-50 px-3 py-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-xs font-medium text-slate-600">
                    {displayedPassages.length > 1
                      ? `Passage ${idx + 1}`
                      : "Source quotation"}
                  </span>
                  <span className="rounded border border-slate-200 bg-white px-1.5 py-0.5 text-xs font-medium text-slate-600">
                    {formatEvidenceSourceLabel(passage.source_id)}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    onHighlightEvidence({
                      source_id: passage.source_id,
                      quote: passage.quote,
                      start_offset: passage.start_offset,
                      end_offset: passage.end_offset,
                    })
                  }
                  className="text-xs font-medium text-indigo-700 hover:text-indigo-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                >
                  Highlight in request
                </button>
              </div>
              <blockquote className="mt-1.5 max-w-prose text-sm italic text-slate-800 whitespace-pre-wrap break-words">
                &ldquo;{passage.quote}&rdquo;
              </blockquote>
            </div>
          ))}
        </div>
      ) : null}

      {item.evidence_note ? (
        <p className="mt-3 rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900">
          {item.evidence_note}
        </p>
      ) : null}

      {item.status !== "CONFIRMED" && item.risk_if_unresolved ? (
        <p className="mt-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700">
          <span className="font-medium text-slate-900">Risk if unresolved: </span>
          {item.risk_if_unresolved}
        </p>
      ) : null}
    </article>
  );
}
