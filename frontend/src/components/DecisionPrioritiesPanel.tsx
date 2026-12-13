"use client";

import { useState } from "react";
import type {
  DecisionOwner,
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
    label: "High severity",
    badgeClass: "border-rose-200 bg-rose-50 text-rose-800",
    borderAccent: "border-l-rose-500",
  },
  MEDIUM: {
    label: "Medium severity",
    badgeClass: "border-amber-200 bg-amber-50 text-amber-800",
    borderAccent: "border-l-amber-500",
  },
  LOW: {
    label: "Low severity",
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

function resolveDecisionOwner(
  decision: PrioritizedDecision,
  relatedReq: RequirementItem | undefined
): DecisionOwner {
  return relatedReq?.decision_owner ?? decision.decision_owner ?? "CLIENT";
}

interface DecisionPriorityCardProps {
  decision: PrioritizedDecision;
  owner: DecisionOwner;
  relatedReq: RequirementItem | undefined;
  onSelectRequirement: (requirementId: string) => void;
  onSelectConflict: (conflictId: string) => void;
  onSelectQuestion: (questionId: string) => void;
}

function DecisionPriorityCard({
  decision,
  owner,
  relatedReq,
  onSelectRequirement,
  onSelectConflict,
  onSelectQuestion,
}: DecisionPriorityCardProps) {
  const style = PRIORITY_BADGE_STYLES[decision.priority];
  const isDeveloperOwned = owner === "DEVELOPER";
  const showQuestionLink = !isDeveloperOwned && Boolean(decision.linked_question_id);

  return (
    <li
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
          {isDeveloperOwned ? (
            <span className="inline-flex items-center rounded-md border border-sky-200 bg-sky-50 px-2 py-0.5 text-xs font-medium text-sky-800">
              Developer responsibility
            </span>
          ) : null}
          <span className="inline-flex items-center rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-700">
            {formatTargetStatusLabel(decision)}
          </span>
          <span
            className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${style.badgeClass}`}
          >
            {style.label}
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
      showQuestionLink ? (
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

          {showQuestionLink ? (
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

  const clientDecisions: {
    decision: PrioritizedDecision;
    owner: DecisionOwner;
    relatedReq: RequirementItem | undefined;
  }[] = [];
  const developerDecisions: {
    decision: PrioritizedDecision;
    owner: DecisionOwner;
    relatedReq: RequirementItem | undefined;
  }[] = [];

  for (const decision of visibleDecisions) {
    const relatedReq = decision.related_requirement_id
      ? requirementMap.get(decision.related_requirement_id)
      : undefined;
    const owner = resolveDecisionOwner(decision, relatedReq);
    if (owner === "DEVELOPER") {
      developerDecisions.push({ decision, owner, relatedReq });
    } else {
      clientDecisions.push({ decision, owner, relatedReq });
    }
  }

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
            Unresolved decisions ranked by project severity and downstream consequence; confirmed items are excluded.
          </p>
        </div>

        {decisions.length > 0 ? (
          <div
            role="group"
            aria-label="Filter decisions by severity level"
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
          No {activeFilter.toLowerCase()} severity decisions were identified in this request.
        </p>
      ) : (
        <div className="space-y-5">
          {clientDecisions.length > 0 ? (
            <div className="space-y-2.5">
              {developerDecisions.length > 0 ? (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                    Client decisions needed ({clientDecisions.length})
                  </h3>
                </div>
              ) : null}
              <ol className="space-y-3">
                {clientDecisions.map(({ decision, owner, relatedReq }) => (
                  <DecisionPriorityCard
                    key={decision.decision_id}
                    decision={decision}
                    owner={owner}
                    relatedReq={relatedReq}
                    onSelectRequirement={onSelectRequirement}
                    onSelectConflict={onSelectConflict}
                    onSelectQuestion={onSelectQuestion}
                  />
                ))}
              </ol>
            </div>
          ) : null}

          {developerDecisions.length > 0 ? (
            <div className="space-y-2.5 rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                    Developer responsibilities ({developerDecisions.length})
                  </h3>
                  <p className="mt-0.5 text-xs text-slate-600">
                    Internal architecture and implementation decisions for the delivery team rather than client clarification questions.
                  </p>
                </div>
              </div>
              <ol className="space-y-3">
                {developerDecisions.map(({ decision, owner, relatedReq }) => (
                  <DecisionPriorityCard
                    key={decision.decision_id}
                    decision={decision}
                    owner={owner}
                    relatedReq={relatedReq}
                    onSelectRequirement={onSelectRequirement}
                    onSelectConflict={onSelectConflict}
                    onSelectQuestion={onSelectQuestion}
                  />
                ))}
              </ol>
            </div>
          ) : null}
        </div>
      )}
    </section>
  );
}
