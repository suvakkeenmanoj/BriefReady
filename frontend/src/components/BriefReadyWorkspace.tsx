"use client";

import { useMemo, useRef, useState } from "react";
import { ClarificationQuestionsPanel } from "@/components/ClarificationQuestionsPanel";
import { ConflictsPanel } from "@/components/ConflictsPanel";
import { DecisionPrioritiesPanel } from "@/components/DecisionPrioritiesPanel";
import { DeliverablesChecklistPanel } from "@/components/DeliverablesChecklistPanel";
import { EditableBriefPanel } from "@/components/EditableBriefPanel";
import { Header } from "@/components/Header";
import { OriginalRequestPanel } from "@/components/OriginalRequestPanel";
import { RequestInputForm } from "@/components/RequestInputForm";
import { RequirementsBoard } from "@/components/RequirementsBoard";
import { ApiClientError, analyzeClientRequest } from "@/lib/api";
import { toggleDeliverableById } from "@/lib/export";
import type {
  AnalysisResponse,
  DeliverableItem,
  HighlightTarget,
  RequirementItem,
} from "@/types/brief";

function scrollToTargetElement(elementId: string, shouldFocus: boolean) {
  if (typeof document === "undefined" || typeof window === "undefined") {
    return;
  }

  const target = document.getElementById(elementId);
  if (!target) {
    return;
  }

  const prefersReducedMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  ).matches;
  target.scrollIntoView({
    behavior: prefersReducedMotion ? "auto" : "smooth",
    block: "start",
  });

  if (shouldFocus && target instanceof HTMLElement) {
    target.focus({ preventScroll: true });
  }
}

export function BriefReadyWorkspace() {
  const [requestText, setRequestText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [errorDetails, setErrorDetails] = useState<string[]>([]);
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [briefDraft, setBriefDraft] = useState("");
  const [deliverables, setDeliverables] = useState<DeliverableItem[]>([]);
  const [highlightedEvidence, setHighlightedEvidence] = useState<HighlightTarget | null>(
    null
  );
  const [highlightedRequirementId, setHighlightedRequirementId] = useState<string | null>(null);
  const [highlightedQuestionId, setHighlightedQuestionId] = useState<string | null>(null);
  const [highlightedConflictId, setHighlightedConflictId] = useState<string | null>(null);

  const activeRequestController = useRef<AbortController | null>(null);

  const groupedRequirements = useMemo(() => {
    const confirmed: RequirementItem[] = [];
    const unclear: RequirementItem[] = [];
    const missing: RequirementItem[] = [];

    if (!analysis) {
      return { confirmed, unclear, missing };
    }

    for (const item of analysis.requirements) {
      if (item.status === "CONFIRMED") {
        confirmed.push(item);
      } else if (item.status === "UNCLEAR") {
        unclear.push(item);
      } else {
        missing.push(item);
      }
    }

    return { confirmed, unclear, missing };
  }, [analysis]);

  const requirementMap = useMemo(() => {
    const map = new Map<string, RequirementItem>();
    if (!analysis) {
      return map;
    }
    for (const item of analysis.requirements) {
      map.set(item.id, item);
    }
    return map;
  }, [analysis]);

  async function handleAnalyze() {
    if (activeRequestController.current !== null) {
      return;
    }
    const controller = new AbortController();
    activeRequestController.current = controller;

    setIsLoading(true);
    setErrorMessage(null);
    setErrorDetails([]);

    try {
      const result = await analyzeClientRequest(requestText, controller.signal);
      setAnalysis(result);
      setBriefDraft(result.project_brief.rendered_markdown);
      setDeliverables(result.project_brief.deliverables);
      setHighlightedEvidence(null);
      setHighlightedRequirementId(null);
      setHighlightedQuestionId(null);
      setHighlightedConflictId(null);
    } catch (error) {
      if (
        error instanceof ApiClientError &&
        error.errorCode === "request_aborted" &&
        activeRequestController.current !== controller
      ) {
        return;
      }

      if (error instanceof ApiClientError) {
        setErrorMessage(error.message);
        setErrorDetails(error.details);
      } else {
        setErrorMessage("An unexpected error occurred while analyzing the request.");
        setErrorDetails([]);
      }
    } finally {
      if (activeRequestController.current === controller) {
        activeRequestController.current = null;
        setIsLoading(false);
      }
    }
  }

  function handleClearInput() {
    setRequestText("");
    setErrorMessage(null);
    setErrorDetails([]);
  }

  function handleResetWorkspace() {
    activeRequestController.current?.abort();
    activeRequestController.current = null;
    setIsLoading(false);
    setRequestText("");
    setErrorMessage(null);
    setErrorDetails([]);
    setAnalysis(null);
    setBriefDraft("");
    setDeliverables([]);
    setHighlightedEvidence(null);
    setHighlightedRequirementId(null);
    setHighlightedQuestionId(null);
    setHighlightedConflictId(null);

    if (typeof window !== "undefined") {
      window.requestAnimationFrame(() => {
        scrollToTargetElement("request-input", false);
        const textarea = document.getElementById("client-request-textarea");
        if (textarea instanceof HTMLElement) {
          textarea.focus({ preventScroll: true });
        }
      });
    }
  }

  function handleToggleDeliverable(deliverableId: string) {
    setDeliverables((prev) => toggleDeliverableById(prev, deliverableId));
  }

  const conflicts = analysis?.conflicts ?? [];
  const prioritizedDecisions = analysis?.prioritized_decisions ?? [];

  function handleSelectRequirement(requirementId: string) {
    setHighlightedRequirementId(requirementId);
    scrollToTargetElement(`req-${requirementId}`, true);
  }

  function handleSelectQuestion(questionId: string) {
    setHighlightedQuestionId(questionId);
    scrollToTargetElement(`question-${questionId}`, true);
  }

  function handleSelectConflict(conflictId: string) {
    setHighlightedConflictId(conflictId);
    scrollToTargetElement(`conflict-${conflictId}`, true);
  }

  function handleHighlightEvidence(target: HighlightTarget) {
    setHighlightedEvidence(target);
    if (
      typeof window !== "undefined" &&
      window.matchMedia("(max-width: 1023px)").matches
    ) {
      scrollToTargetElement("original-request-panel", false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Header
        hasAnalysis={analysis !== null}
        onResetWorkspace={handleResetWorkspace}
      />

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        <div className={analysis ? "" : "mx-auto max-w-4xl"}>
          <RequestInputForm
            value={requestText}
            onChange={setRequestText}
            onSubmit={handleAnalyze}
            onClear={handleClearInput}
            isLoading={isLoading}
            errorMessage={errorMessage}
            errorDetails={errorDetails}
            hasAnalysis={analysis !== null}
          />
        </div>

        {analysis ? (
          <div className="space-y-5">
            <nav
              aria-label="Analysis sections"
              className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs font-medium text-slate-700 shadow-xs"
            >
              <span className="mr-1 text-slate-500">Jump to:</span>
              <a
                href="#decision-priorities"
                className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
              >
                Priority queue ({prioritizedDecisions.length})
              </a>
              <a
                href="#conflicts-panel"
                className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
              >
                Conflicts ({conflicts.length})
              </a>
              <a
                href="#requirements-board"
                className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
              >
                Requirements ({analysis.requirements.length})
              </a>
              <a
                href="#clarification-questions"
                className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
              >
                Clarification questions ({analysis.clarification_questions.length})
              </a>
              <a
                href="#project-brief"
                className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
              >
                Project brief
              </a>
              <a
                href="#deliverables-checklist"
                className="rounded-md bg-slate-100 px-2.5 py-1 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
              >
                Deliverables ({deliverables.length})
              </a>
            </nav>

            <div className="grid gap-6 lg:grid-cols-12">
              <div className="lg:col-span-4">
                <OriginalRequestPanel
                  originalRequest={analysis.original_request}
                  warnings={analysis.warnings}
                  highlightedEvidence={highlightedEvidence}
                  onClearHighlight={() => setHighlightedEvidence(null)}
                />
              </div>

              <div className="space-y-6 lg:col-span-8">
                <DecisionPrioritiesPanel
                  decisions={prioritizedDecisions}
                  requirementMap={requirementMap}
                  onSelectRequirement={handleSelectRequirement}
                  onSelectConflict={handleSelectConflict}
                  onSelectQuestion={handleSelectQuestion}
                />

                <ConflictsPanel
                  conflicts={conflicts}
                  requirementMap={requirementMap}
                  highlightedConflictId={highlightedConflictId}
                  onHighlightEvidence={handleHighlightEvidence}
                  onSelectRequirement={handleSelectRequirement}
                  onSelectQuestion={handleSelectQuestion}
                />

                <RequirementsBoard
                  confirmed={groupedRequirements.confirmed}
                  unclear={groupedRequirements.unclear}
                  missing={groupedRequirements.missing}
                  highlightedRequirementId={highlightedRequirementId}
                  onHighlightEvidence={handleHighlightEvidence}
                />

                <ClarificationQuestionsPanel
                  questions={analysis.clarification_questions}
                  requirementMap={requirementMap}
                  highlightedQuestionId={highlightedQuestionId}
                  onSelectRequirement={handleSelectRequirement}
                />

                <EditableBriefPanel
                  brief={analysis.project_brief}
                  draftMarkdown={briefDraft}
                  onChangeDraft={setBriefDraft}
                  onResetDraft={() =>
                    setBriefDraft(analysis.project_brief.rendered_markdown)
                  }
                />

                <DeliverablesChecklistPanel
                  deliverables={deliverables}
                  requirementMap={requirementMap}
                  onToggleDeliverable={handleToggleDeliverable}
                  onSelectRequirement={handleSelectRequirement}
                />
              </div>
            </div>
          </div>
        ) : (
          <section
            aria-label="Workflow overview"
            className="mx-auto max-w-4xl rounded-xl border border-slate-200 bg-white p-6 shadow-xs"
          >
            <h2 className="text-sm font-semibold text-slate-900">
              How BriefReady verifies your brief
            </h2>
            <div className="mt-4 grid gap-4 sm:grid-cols-3">
              <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
                <h3 className="text-xs font-semibold text-slate-900">
                  Three-state classification
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">
                  Separates explicitly confirmed requirements from unclear wording and missing project decisions.
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
                <h3 className="text-xs font-semibold text-slate-900">
                  Deterministic quote check
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">
                  Every supporting quotation is verified against your original text; unsupported claims are downgraded.
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
                <h3 className="text-xs font-semibold text-slate-900">
                  Confirmed-only scope
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">
                  Deliverables come only from verified requirements while open decisions stay marked [To be confirmed].
                </p>
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
