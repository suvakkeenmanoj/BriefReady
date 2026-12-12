import { formatEvidenceSourceLabel } from "@/lib/api";
import type {
  ConflictItem,
  ConflictRelationship,
  ConflictResolutionStatus,
  HighlightTarget,
  ImpactLevel,
  RequirementItem,
} from "@/types/brief";

interface ConflictsPanelProps {
  conflicts: ConflictItem[];
  requirementMap: Map<string, RequirementItem>;
  highlightedConflictId?: string | null;
  onHighlightEvidence: (target: HighlightTarget) => void;
  onSelectRequirement: (requirementId: string) => void;
  onSelectQuestion: (questionId: string) => void;
}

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

const RELATIONSHIP_BADGE_STYLES: Record<
  ConflictRelationship,
  { label: string; className: string; borderAccent: string }
> = {
  CONTRADICTION: {
    label: "Contradiction",
    className: "border-rose-200 bg-rose-50 text-rose-800",
    borderAccent: "border-l-rose-500",
  },
  CONDITIONAL_OVERLAP: {
    label: "Conditional overlap",
    className: "border-amber-200 bg-amber-50 text-amber-800",
    borderAccent: "border-l-amber-500",
  },
  POSSIBLE_CONFLICT: {
    label: "Possible conflict",
    className: "border-orange-200 bg-orange-50 text-orange-800",
    borderAccent: "border-l-orange-500",
  },
};

const RESOLUTION_BADGE_STYLES: Record<
  ConflictResolutionStatus,
  { label: string; className: string }
> = {
  UNRESOLVED: {
    label: "Unresolved",
    className: "border-rose-200 bg-white text-rose-700",
  },
  NEEDS_REVIEW: {
    label: "Needs review",
    className: "border-amber-200 bg-white text-amber-800",
  },
  RESOLVED: {
    label: "Resolved",
    className: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
};

export function ConflictsPanel({
  conflicts,
  requirementMap,
  highlightedConflictId = null,
  onHighlightEvidence,
  onSelectRequirement,
  onSelectQuestion,
}: ConflictsPanelProps) {
  return (
    <section
      id="conflicts-panel"
      aria-labelledby="conflicts-heading"
      className="scroll-mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-100 pb-3">
        <div>
          <h2
            id="conflicts-heading"
            className="flex items-center gap-2 text-base font-semibold text-slate-900"
          >
            <span
              className={`inline-block h-2.5 w-2.5 rounded-full ${
                conflicts.length > 0 ? "bg-rose-600" : "bg-slate-400"
              }`}
              aria-hidden="true"
            />
            Conflicts and rule overlaps
          </h2>
          <p className="mt-0.5 text-xs text-slate-600">
            Conflicting statements or conditional rules requiring review before becoming confirmed scope.
          </p>
        </div>
        <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium tabular-nums text-slate-700">
          {conflicts.length} {conflicts.length === 1 ? "conflict" : "conflicts"}
        </span>
      </div>

      {conflicts.length > 0 ? (
        <div className="space-y-4">
          {conflicts.map((conflict) => {
            const relationshipBadge =
              RELATIONSHIP_BADGE_STYLES[conflict.relationship];
            const resolutionBadge =
              RESOLUTION_BADGE_STYLES[conflict.resolution_status];
            const linkedQuestionId = conflict.linked_question_id;
            const impactBadge = conflict.impact_level
              ? IMPACT_BADGE_STYLES[conflict.impact_level]
              : null;

            return (
              <article
                key={conflict.conflict_id}
                id={`conflict-${conflict.conflict_id}`}
                tabIndex={-1}
                className={`scroll-mt-6 rounded-lg border border-l-4 ${relationshipBadge.borderAccent} p-4 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600 ${
                  highlightedConflictId === conflict.conflict_id
                    ? "border-indigo-400 bg-indigo-50/30 ring-2 ring-indigo-500/20"
                    : "border-slate-200 bg-white"
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-900">
                    {conflict.title}
                  </h3>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {impactBadge ? (
                      <span
                        className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${impactBadge.className}`}
                      >
                        {impactBadge.label}
                      </span>
                    ) : null}
                    <span
                      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${relationshipBadge.className}`}
                    >
                      {relationshipBadge.label}
                    </span>
                    <span
                      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${resolutionBadge.className}`}
                    >
                      {resolutionBadge.label}
                    </span>
                  </div>
                </div>

                <p className="mt-2 max-w-prose text-sm leading-relaxed text-slate-700">
                  {conflict.explanation}
                </p>

                <div className="mt-3 space-y-2">
                  <p className="text-xs font-medium text-slate-600">
                    Verified evidence passages ({conflict.evidence_items.length})
                  </p>
                  {conflict.evidence_items.map((ev, idx) => (
                    <div
                      key={`${conflict.conflict_id}-${ev.source_id}-${ev.start_offset ?? "na"}-${ev.end_offset ?? idx}-${idx}`}
                      className="rounded-md border border-slate-200 bg-slate-50/70 px-3 py-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-xs font-medium text-slate-600">
                            Passage {idx + 1}
                          </span>
                          <span className="rounded border border-slate-200 bg-white px-1.5 py-0.5 text-xs font-medium text-slate-600">
                            {formatEvidenceSourceLabel(ev.source_id)}
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            onHighlightEvidence({
                              source_id: ev.source_id,
                              quote: ev.quote,
                              start_offset: ev.start_offset,
                              end_offset: ev.end_offset,
                            })
                          }
                          className="text-xs font-medium text-indigo-700 hover:text-indigo-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                        >
                          Highlight in source
                        </button>
                      </div>
                      <blockquote className="mt-1.5 max-w-prose text-sm italic text-slate-800 whitespace-pre-wrap break-words">
                        &ldquo;{ev.quote}&rdquo;
                      </blockquote>
                    </div>
                  ))}
                </div>

                {conflict.involved_requirement_ids.length > 0 || linkedQuestionId ? (
                  <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
                    {conflict.involved_requirement_ids.length > 0 ? (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-xs font-medium text-slate-500">
                          Affected requirements:
                        </span>
                        {conflict.involved_requirement_ids.map((reqId) => {
                          const req = requirementMap.get(reqId);
                          return (
                            <button
                              key={reqId}
                              type="button"
                              onClick={() => onSelectRequirement(reqId)}
                              className="inline-flex max-w-full items-center rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-left text-xs font-medium break-words text-slate-700 transition-colors hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                            >
                              {req ? req.title : reqId}
                            </button>
                          );
                        })}
                      </div>
                    ) : null}

                    {linkedQuestionId ? (
                      <button
                        type="button"
                        onClick={() => onSelectQuestion(linkedQuestionId)}
                        className="inline-flex items-center rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-800 transition-colors hover:bg-indigo-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                      >
                        View clarification question
                      </button>
                    ) : null}
                  </div>
                ) : null}
              </article>
            );
          })}
        </div>
      ) : (
        <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 py-4 text-sm text-slate-600">
          No conflicting or overlapping conditional rules were detected in this request.
        </p>
      )}
    </section>
  );
}
