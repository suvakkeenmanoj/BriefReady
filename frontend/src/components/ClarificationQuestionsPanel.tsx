import type { ClarificationQuestion, RequirementItem } from "@/types/brief";

interface ClarificationQuestionsPanelProps {
  questions: ClarificationQuestion[];
  requirementMap: Map<string, RequirementItem>;
  onSelectRequirement: (requirementId: string) => void;
}

export function ClarificationQuestionsPanel({
  questions,
  requirementMap,
  onSelectRequirement,
}: ClarificationQuestionsPanelProps) {
  return (
    <section
      id="clarification-questions"
      aria-labelledby="clarification-questions-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-100 pb-3">
        <div>
          <h2
            id="clarification-questions-heading"
            className="text-base font-semibold text-slate-900"
          >
            Clarification questions
          </h2>
          <p className="mt-0.5 text-xs text-slate-600">
            Questions linked directly to unclear requirements or missing client decisions.
          </p>
        </div>
        <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium tabular-nums text-slate-700">
          {questions.length} {questions.length === 1 ? "question" : "questions"}
        </span>
      </div>

      {questions.length > 0 ? (
        <ol className="space-y-3">
          {questions.map((question, index) => {
            const target = requirementMap.get(question.target_item_id);
            const statusLabel =
              question.target_status === "UNCLEAR" ? "Unclear" : "Missing";
            const statusClasses =
              question.target_status === "UNCLEAR"
                ? "border-amber-200 bg-amber-50 text-amber-800"
                : "border-slate-200 bg-slate-100 text-slate-700";

            return (
              <li
                key={question.id}
                className="rounded-lg border border-slate-200 bg-slate-50/50 p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-medium tabular-nums text-slate-500">
                    Question {index + 1}
                  </span>
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${statusClasses}`}
                    >
                      {statusLabel}
                    </span>
                    <a
                      href={`#req-${question.target_item_id}`}
                      onClick={() => onSelectRequirement(question.target_item_id)}
                      className="inline-flex items-center rounded-md border border-indigo-200 bg-white px-2 py-0.5 text-xs font-medium text-indigo-700 hover:bg-indigo-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                    >
                      {target ? target.title : question.target_item_id}
                    </a>
                  </div>
                </div>

                <p className="mt-2 max-w-prose text-sm font-medium leading-relaxed text-slate-900">
                  {question.question}
                </p>

                {question.rationale ? (
                  <p className="mt-1.5 max-w-prose text-xs leading-relaxed text-slate-600">
                    {question.rationale}
                  </p>
                ) : null}
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 py-4 text-sm text-slate-600">
          No clarification questions are needed for this request.
        </p>
      )}
    </section>
  );
}
