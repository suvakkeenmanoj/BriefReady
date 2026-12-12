"use client";

import { useState } from "react";
import type {
  ImpactLevel,
  PrioritizedDecision,
  RequirementItem,
} from "@/types/brief";

type PriorityFilter = "ALL" | ImpactLevel;

interface DecisionPrioritiesPanelProps {
  decisions: PrioritizedDecision[];
  requirementMap: Map<string, RequirementItem>;
  onSelectRequirement: (requirementId: string) => void;
  onSelectConflict: (conflictId: string) => void;
  onSelectQuestion: (questionId: string) => void;
}

const PRIORITY_BADGE_STYLES: Record<
  ImpactLevel,
  { label: string; badgeClass: string; borderAccent: string }
> = {
  HIGH: {
    label: "High impact",
    badgeClass: "border-rose-200 bg-rose-50 text-rose-800",
    borderAccent: "border-l-rose-500",
  },
  MEDIUM: {
    label: "Medium impact",
    badgeClass: "border-amber-200 bg-amber-50 text-amber-800",
    borderAccent: "border-l-amber-500",
  },
  LOW: {
    label: "Low impact",
    badgeClass: "border-slate-200 bg-slate-100 text-slate-700",
    borderAccent: "border-l-slate-400",
  },
};

const FILTER_OPTIONS: readonly { key: PriorityFilter; label: string }[] = [
  { key: "ALL", label: "All" },
  { key: "HIGH", label: "High" },
  { key: "MEDIUM", label: "Medium" },
  { key: "LOW", label: "Low" },
];

function formatTargetStatusLabel(decision: PrioritizedDecision): string {
  if (decision.target_type === "CONFLICT") {
    return decision.target_status === "NEEDS_REVIEW"
      ? "Conflict review"
      : "Unresolved conflict";
  }
  return decision.target_status === "UNCLEAR" ? "Unclear requirement" : "Missing decision";
}

export function DecisionPrioritiesPanel({
  decisions,
  requirementMap,
  onSelectRequirement,
  onSelectConflict,
  onSelectQuestion,
}: DecisionPrioritiesPanelProps) {
  const [activeFilter, setActiveFilter] = useState<PriorityFilter>("ALL");

  const counts = {
    ALL: decisions.length,
    HIGH: 0,
    MEDIUM: 0,
    LOW: 0,
  };
  for (const decision of decisions) {
    counts[decision.priority] += 1;
  }

  const visibleDecisions =
    activeFilter === "ALL"
      ? decisions
      : decisions.filter((decision) => decision.priority === activeFilter);

  return (
    <section
      id="decision-priorities"
      aria-labelledby="decision-priorities-heading"
      className="scroll-mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <div className="mb-4 flex flex-col gap-3 border-b border-slate-100 pb-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2
              id="decision-priorities-heading"
              className="text-base font-semibold text-slate-900"
            >
              Decision priority queue
            </h2>
            <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium tabular-nums text-slate-700">
              {decisions.length} {decisions.length === 1 ? "decision" : "decisions"}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-600">
            Unresolved decisions ranked deterministically by scope, budget, timeline, architecture, and delivery risk; confirmed items are excluded.
          </p>
        </div>

        {decisions.length > 0 ? (
          <div
            role="group"
            aria-label="Filter decisions by impact level"
            className="flex flex-wrap items-center gap-1.5"
          >
            {FILTER_OPTIONS.map((option) => {
              const isSelected = activeFilter === option.key;
              return (
                <button
                  key={option.key}
                  type="button"
                  aria-pressed={isSelected}
                  onClick={() => setActiveFilter(option.key)}
                  className={`rounded-md border px-2.5 py-1 text-xs font-medium tabular-nums transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 ${
                    isSelected
                      ? "border-indigo-300 bg-indigo-50 text-indigo-800"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {option.label} ({counts[option.key]})
                </button>
              );
            })}
          </div>
        ) : null}
      </div>

      {decisions.length === 0 ? (
        <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 py-4 text-sm text-slate-600">
          No unresolved decisions or active conflicts require prioritisation.
        </p>
      ) : visibleDecisions.length === 0 ? (
        <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 py-4 text-sm text-slate-600">
          No {activeFilter.toLowerCase()} impact decisions were identified in this request.
        </p>
      ) : (
        <ol className="space-y-3">
          {visibleDecisions.map((decision) => {
            const style = PRIORITY_BADGE_STYLES[decision.priority];
            const relatedReq = decision.related_requirement_id
              ? requirementMap.get(decision.related_requirement_id)
              : undefined;

            return (
              <li
                key={decision.decision_id}
                id={`decision-${decision.decision_id}`}
                tabIndex={-1}
                className={`scroll-mt-6 rounded-lg border border-slate-200 border-l-4 ${style.borderAccent} bg-white p-4 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600`}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-md bg-slate-100 px-1.5 text-xs font-semibold tabular-nums text-slate-700">
                      #{decision.rank}
                    </span>
                    <h3 className="text-sm font-semibold text-slate-900">
                      {decision.title}
                    </h3>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="inline-flex items-center rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-700">
                      {formatTargetStatusLabel(decision)}
                    </span>
                    <span
                      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${style.badgeClass}`}
                    >
                      {style.label}
                    </span>
                    <span className="inline-flex items-center rounded-md border border-slate-200 bg-white px-2 py-0.5 text-xs font-medium tabular-nums text-slate-600">
                      Score {decision.score}
                    </span>
                  </div>
                </div>

                <p className="mt-2 max-w-prose text-sm leading-relaxed text-slate-700">
                  {decision.reason}
                </p>

                <p className="mt-2 max-w-prose rounded-md border border-slate-200 bg-slate-50/80 px-3 py-2 text-xs leading-relaxed text-slate-800">
                  <span className="font-semibold text-slate-900">Risk if unresolved: </span>
                  {decision.risk_if_unresolved}
                </p>

                <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-xs text-slate-600">
                  <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 tabular-nums">
                    Scope {decision.factor_scores.scope}/3
                  </span>
                  <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 tabular-nums">
                    Budget {decision.factor_scores.budget_cost}/3
                  </span>
                  <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 tabular-nums">
                    Timeline {decision.factor_scores.timeline}/3
                  </span>
                  <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 tabular-nums">
                    Architecture {decision.factor_scores.architecture}/3
                  </span>
                  <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 tabular-nums">
                    Delivery risk {decision.factor_scores.operational_risk}/3
                  </span>
                </div>

                {decision.dependency_notes.length > 0 ? (
                  <ul className="mt-2 space-y-1 text-xs text-slate-600">
                    {decision.dependency_notes.map((note, idx) => (
                      <li key={`${decision.decision_id}-dep-${idx}`}>
                        <span className="font-medium text-slate-700">Dependency: </span>
                        {note}
                      </li>
                    ))}
                  </ul>
                ) : null}

                {decision.related_conflict_id ||
                decision.related_requirement_id ||
                decision.linked_question_id ? (
                  <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-2.5">
                    {decision.related_conflict_id ? (
                      <button
                        type="button"
                        onClick={() => onSelectConflict(decision.related_conflict_id!)}
                        className="inline-flex items-center rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-800 transition-colors hover:bg-rose-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                      >
                        View conflict
                      </button>
                    ) : null}

                    {decision.related_requirement_id ? (
                      <button
                        type="button"
                        onClick={() => onSelectRequirement(decision.related_requirement_id!)}
                        className="inline-flex max-w-full items-center rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-left text-xs font-medium break-words text-slate-700 transition-colors hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                      >
                        View requirement:{" "}
                        {relatedReq ? relatedReq.title : decision.related_requirement_id}
                      </button>
                    ) : null}

                    {decision.linked_question_id ? (
                      <button
                        type="button"
                        onClick={() => onSelectQuestion(decision.linked_question_id!)}
                        className="inline-flex items-center rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-800 transition-colors hover:bg-indigo-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                      >
                        View clarification question
                      </button>
                    ) : null}
                  </div>
                ) : null}
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
