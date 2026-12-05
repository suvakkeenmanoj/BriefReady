"use client";

import type { ProjectBrief } from "@/types/brief";

interface EditableBriefPanelProps {
  brief: ProjectBrief;
  draftMarkdown: string;
  onChangeDraft: (nextMarkdown: string) => void;
  onResetDraft: () => void;
}

export function EditableBriefPanel({
  brief,
  draftMarkdown,
  onChangeDraft,
  onResetDraft,
}: EditableBriefPanelProps) {
  const isEdited = draftMarkdown !== brief.rendered_markdown;

  return (
    <section
      id="project-brief"
      aria-labelledby="project-brief-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-100 pb-3">
        <div>
          <h2
            id="project-brief-heading"
            className="text-base font-semibold text-slate-900"
          >
            Project brief
          </h2>
          <p className="mt-0.5 text-xs text-slate-600">
            Built exclusively from verified confirmed requirements; unresolved items stay marked{" "}
            <code className="rounded bg-slate-100 px-1 py-0.5 text-[11px] text-slate-800">
              [To be confirmed]
            </code>
            .
          </p>
        </div>

        {isEdited ? (
          <button
            type="button"
            onClick={onResetDraft}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
          >
            Restore generated brief
          </button>
        ) : null}
      </div>

      <div className="space-y-4">
        <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
          <h3 className="text-xs font-semibold text-slate-700">Verified summary</h3>
          <p className="mt-1 max-w-prose text-sm leading-relaxed text-slate-800">
            {brief.summary}
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-lg border border-emerald-200/80 bg-emerald-50/30 p-3.5">
            <h3 className="text-xs font-semibold text-emerald-900">
              Confirmed scope ({brief.confirmed_scope.length})
            </h3>
            {brief.confirmed_scope.length > 0 ? (
              <ul className="mt-2 list-disc space-y-1.5 pl-4 text-sm text-slate-800">
                {brief.confirmed_scope.map((entry, idx) => (
                  <li key={`${entry}-${idx}`}>{entry}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-xs text-slate-600">
                [To be confirmed] No verified requirements have been confirmed yet.
              </p>
            )}
          </div>

          <div className="rounded-lg border border-amber-200/80 bg-amber-50/30 p-3.5">
            <h3 className="text-xs font-semibold text-amber-900">
              Unresolved decisions ({brief.unresolved_decisions.length})
            </h3>
            {brief.unresolved_decisions.length > 0 ? (
              <ul className="mt-2 list-disc space-y-1.5 pl-4 text-sm text-slate-800">
                {brief.unresolved_decisions.map((entry, idx) => (
                  <li key={`${entry}-${idx}`}>{entry}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-xs text-slate-600">
                All extracted decisions are confirmed.
              </p>
            )}
          </div>
        </div>

        <div>
          <div className="mb-1.5 flex items-center justify-between gap-2">
            <label
              htmlFor="editable-brief-markdown"
              className="text-xs font-semibold text-slate-700"
            >
              Editable brief draft (Markdown)
            </label>
            <span className="text-xs text-slate-500">
              {isEdited ? "Edited locally" : "Matches verified brief"}
            </span>
          </div>
          <textarea
            id="editable-brief-markdown"
            rows={10}
            value={draftMarkdown}
            onChange={(event) => onChangeDraft(event.target.value)}
            className="block w-full resize-y rounded-lg border border-slate-300 bg-white px-3.5 py-3 font-mono text-xs leading-relaxed text-slate-900 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-600/20"
          />
          <p className="mt-1.5 text-xs text-slate-500">
            Editing this draft never alters the preserved original client request or source quotations.
          </p>
        </div>
      </div>
    </section>
  );
}
