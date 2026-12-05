"use client";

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
  const completedCount = deliverables.reduce(
    (count, item) => (item.completed ? count + 1 : count),
    0
  );

  return (
    <section
      id="deliverables-checklist"
      aria-labelledby="deliverables-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-100 pb-3">
        <div>
          <h2
            id="deliverables-heading"
            className="text-base font-semibold text-slate-900"
          >
            Deliverables checklist
          </h2>
          <p className="mt-0.5 text-xs text-slate-600">
            Actionable deliverables generated strictly from verified confirmed requirements.
          </p>
        </div>
        <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium tabular-nums text-slate-700">
          {completedCount} / {deliverables.length} checked
        </span>
      </div>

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
                  className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-700 focus:ring-2 focus:ring-indigo-600/30"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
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
                    <a
                      href={`#req-${item.source_requirement_id}`}
                      onClick={() => onSelectRequirement(item.source_requirement_id)}
                      className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800 hover:bg-emerald-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                    >
                      Source: {sourceReq ? sourceReq.title : item.source_requirement_id}
                    </a>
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
