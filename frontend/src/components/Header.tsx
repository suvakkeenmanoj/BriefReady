interface HeaderProps {
  hasAnalysis: boolean;
  onResetWorkspace: () => void;
  activeProjectName?: string;
  isSavedProject?: boolean;
}

export function Header({
  hasAnalysis,
  onResetWorkspace,
  activeProjectName,
  isSavedProject = false,
}: HeaderProps) {
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
        <div className="flex items-start gap-3 sm:items-center">
          <div
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-indigo-700 text-sm font-semibold text-white shadow-xs"
            aria-hidden="true"
          >
            BR
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-lg font-semibold tracking-tight text-slate-900">
                BriefReady
              </span>
              <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-600">
                Evidence-verified workspace
              </span>
              {activeProjectName ? (
                <span className="rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-800">
                  {activeProjectName}
                  {isSavedProject ? "" : " (draft)"}
                </span>
              ) : null}
            </div>
            <p className="text-sm text-slate-600">
              Turn informal client requests into structured, quote-verified project briefs.
            </p>
          </div>
        </div>

        {hasAnalysis ? (
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onResetWorkspace}
              className="inline-flex items-center justify-center rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-800 shadow-xs transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
            >
              Start new request
            </button>
          </div>
        ) : null}
      </div>
    </header>
  );
}
