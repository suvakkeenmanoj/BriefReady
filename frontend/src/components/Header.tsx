interface HeaderProps {
  hasAnalysis: boolean;
  onResetWorkspace: () => void;
}

export function Header({ hasAnalysis, onResetWorkspace }: HeaderProps) {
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
            <div className="flex items-center gap-2.5">
              <span className="text-lg font-semibold tracking-tight text-slate-900">
                BriefReady
              </span>
              <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-600">
                Evidence-verified workspace
              </span>
            </div>
            <p className="text-sm text-slate-600">
              Turn informal client requests into structured, quote-verified project briefs.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {hasAnalysis ? (
            <button
              type="button"
              onClick={onResetWorkspace}
              className="inline-flex items-center justify-center rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-800 shadow-xs transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
            >
              Start new request
            </button>
          ) : (
            <a
              href="#request-input"
              className="inline-flex items-center justify-center rounded-lg bg-indigo-700 px-3.5 py-2 text-sm font-medium text-white shadow-xs transition-colors hover:bg-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
            >
              Analyze a request
            </a>
          )}
        </div>
      </div>
    </header>
  );
}
