import { RequirementCard } from "@/components/RequirementCard";
import type {
  HighlightTarget,
  RequirementItem,
  RequirementStatus,
} from "@/types/brief";

interface RequirementsBoardProps {
  confirmed: RequirementItem[];
  unclear: RequirementItem[];
  missing: RequirementItem[];
  deferred?: RequirementItem[];
  highlightedRequirementId: string | null;
  onHighlightEvidence: (target: HighlightTarget) => void;
  onReclassifyRequirement?: (requirementId: string, targetStatus: RequirementStatus) => void;
  reclassifyingRequirementId?: string | null;
}

interface RequirementGroupProps {
  title: string;
  subtitle: string;
  items: RequirementItem[];
  titleById: Map<string, string>;
  emptyMessage: string;
  accentClassName: string;
  highlightedRequirementId: string | null;
  onHighlightEvidence: (target: HighlightTarget) => void;
  onReclassifyRequirement?: (requirementId: string, targetStatus: RequirementStatus) => void;
  reclassifyingRequirementId?: string | null;
}

function RequirementGroup({
  title,
  subtitle,
  items,
  titleById,
  emptyMessage,
  accentClassName,
  highlightedRequirementId,
  onHighlightEvidence,
  onReclassifyRequirement,
  reclassifyingRequirementId,
}: RequirementGroupProps) {
  const clientItems = items.filter((item) => item.decision_owner !== "DEVELOPER");
  const developerItems = items.filter((item) => item.decision_owner === "DEVELOPER");

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-100 pb-3">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <span
              className={`inline-block h-2.5 w-2.5 rounded-full ${accentClassName}`}
              aria-hidden="true"
            />
            {title}
          </h2>
          <p className="mt-0.5 text-xs text-slate-600">{subtitle}</p>
        </div>
        <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium tabular-nums text-slate-700">
          {items.length} {items.length === 1 ? "item" : "items"}
        </span>
      </div>

      {items.length > 0 ? (
        <div className="space-y-4">
          {clientItems.length > 0 ? (
            <div className="space-y-3">
              {clientItems.map((item) => (
                <RequirementCard
                  key={item.id}
                  item={item}
                  parentTitle={
                    item.parent_requirement_id
                      ? titleById.get(item.parent_requirement_id)
                      : undefined
                  }
                  isHighlighted={highlightedRequirementId === item.id}
                  onHighlightEvidence={onHighlightEvidence}
                  onReclassify={onReclassifyRequirement}
                  isReclassifying={reclassifyingRequirementId === item.id}
                />
              ))}
            </div>
          ) : null}

          {developerItems.length > 0 ? (
            <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                  Developer responsibilities ({developerItems.length})
                </h3>
                <p className="mt-0.5 text-xs text-slate-600">
                  Implementation and technical choices tracked for the engineering team rather than asked as client clarification questions.
                </p>
              </div>
              <div className="space-y-3">
                {developerItems.map((item) => (
                  <RequirementCard
                    key={item.id}
                    item={item}
                    parentTitle={
                      item.parent_requirement_id
                        ? titleById.get(item.parent_requirement_id)
                        : undefined
                    }
                    isHighlighted={highlightedRequirementId === item.id}
                    onHighlightEvidence={onHighlightEvidence}
                    onReclassify={onReclassifyRequirement}
                    isReclassifying={reclassifyingRequirementId === item.id}
                  />
                ))}
              </div>
            </div>
          ) : null}
        </div>
      ) : (
        <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 py-4 text-sm text-slate-600">
          {emptyMessage}
        </p>
      )}
    </section>
  );
}

export function RequirementsBoard({
  confirmed,
  unclear,
  missing,
  deferred = [],
  highlightedRequirementId,
  onHighlightEvidence,
  onReclassifyRequirement,
  reclassifyingRequirementId = null,
}: RequirementsBoardProps) {
  const titleById = new Map<string, string>();
  for (const item of [...confirmed, ...unclear, ...missing, ...deferred]) {
    titleById.set(item.id, item.title);
  }

  return (
    <div id="requirements-board" className="space-y-5">
      <RequirementGroup
        title="Confirmed requirements"
        subtitle="Explicitly stated in the request with verified verbatim quotations."
        items={confirmed}
        titleById={titleById}
        emptyMessage="No requirements had verified verbatim evidence in this request."
        accentClassName="bg-emerald-600"
        highlightedRequirementId={highlightedRequirementId}
        onHighlightEvidence={onHighlightEvidence}
        onReclassifyRequirement={onReclassifyRequirement}
        reclassifyingRequirementId={reclassifyingRequirementId}
      />

      <RequirementGroup
        title="Unclear requirements"
        subtitle="Ambiguous, subjective, or lacking verified evidence; requires client clarification."
        items={unclear}
        titleById={titleById}
        emptyMessage="No unclear or downgraded requirements were identified."
        accentClassName="bg-amber-500"
        highlightedRequirementId={highlightedRequirementId}
        onHighlightEvidence={onHighlightEvidence}
        onReclassifyRequirement={onReclassifyRequirement}
        reclassifyingRequirementId={reclassifyingRequirementId}
      />

      <RequirementGroup
        title="Missing decisions"
        subtitle="Important project decisions absent from the client request."
        items={missing}
        titleById={titleById}
        emptyMessage="No missing project decisions were flagged."
        accentClassName="bg-slate-400"
        highlightedRequirementId={highlightedRequirementId}
        onHighlightEvidence={onHighlightEvidence}
        onReclassifyRequirement={onReclassifyRequirement}
        reclassifyingRequirementId={reclassifyingRequirementId}
      />

      {deferred.length > 0 ? (
        <RequirementGroup
          title="Future-phase scope notes"
          subtitle="Explicitly deferred to a future phase; excluded from active decisions, deliverables, and client questions while preserving evidence."
          items={deferred}
          titleById={titleById}
          emptyMessage="No deferred future-phase notes were recorded."
          accentClassName="bg-sky-500"
          highlightedRequirementId={highlightedRequirementId}
          onHighlightEvidence={onHighlightEvidence}
          onReclassifyRequirement={onReclassifyRequirement}
          reclassifyingRequirementId={reclassifyingRequirementId}
        />
      ) : null}
    </div>
  );
}
