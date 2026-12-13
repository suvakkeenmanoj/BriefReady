"use client";

import type { FormEvent, KeyboardEvent } from "react";
import {
  MAX_CLIENT_REQUEST_CHARS,
  MIN_CLIENT_REQUEST_CHARS,
  validateClientRequest,
} from "@/lib/api";

interface RequestInputFormProps {
  value: string;
  onChange: (nextValue: string) => void;
  onSubmit: () => void;
  onClear: () => void;
  isLoading: boolean;
  errorMessage: string | null;
  errorDetails: string[];
  hasAnalysis: boolean;
  isBaselineLocked?: boolean;
}

export function RequestInputForm({
  value,
  onChange,
  onSubmit,
  onClear,
  isLoading,
  errorMessage,
  errorDetails,
  hasAnalysis,
  isBaselineLocked = false,
}: RequestInputFormProps) {
  const validationError = value.length > 0 ? validateClientRequest(value) : null;
  const charCount = value.length;
  const isOverLimit = charCount > MAX_CLIENT_REQUEST_CHARS;
  const canSubmit = !isLoading && !isBaselineLocked && validateClientRequest(value) === null;

  function handleFormSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (canSubmit) {
      onSubmit();
    }
  }

  function handleTextareaKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
      event.preventDefault();
      if (canSubmit) {
        event.currentTarget.form?.requestSubmit();
      }
    }
  }

  return (
    <section
      id="request-input"
      aria-labelledby="request-input-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:p-6"
    >
      <div className="mb-4 flex flex-col gap-1 sm:flex-row sm:items-baseline sm:justify-between">
        <div>
          <h1
            id="request-input-heading"
            className="text-base font-semibold text-slate-900 sm:text-lg"
          >
            Client request
          </h1>
          <p className="text-sm text-slate-600">
            Paste the client&apos;s email, chat transcript, or project notes exactly as received.
          </p>
        </div>
        {isBaselineLocked ? (
          <span className="inline-flex items-center rounded-md border border-slate-200 bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
            Locked baseline request
          </span>
        ) : hasAnalysis ? (
          <span className="text-xs font-medium text-slate-500">
            Edit and re-run anytime
          </span>
        ) : null}
      </div>

      <form onSubmit={handleFormSubmit} className="space-y-4">
        <div>
          <label htmlFor="client-request-textarea" className="sr-only">
            Client project request
          </label>
          <textarea
            id="client-request-textarea"
            name="client_request"
            rows={hasAnalysis ? 5 : 8}
            value={value}
            readOnly={isBaselineLocked}
            onChange={(event) => {
              if (!isBaselineLocked) {
                onChange(event.target.value);
              }
            }}
            onKeyDown={handleTextareaKeyDown}
            disabled={isLoading}
            placeholder={
              "Example:\nHi team, we need a booking website for our dental clinic so patients can pick a dentist and request an appointment slot online. Keep the design clean and super fast. Also send email confirmations. Let us know when you can start."
            }
            aria-invalid={validationError !== null || errorMessage !== null}
            aria-describedby="request-input-meta"
            className={`block w-full resize-y rounded-lg border px-3.5 py-3 text-sm leading-relaxed text-slate-900 placeholder:text-slate-400 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60 ${
              isBaselineLocked
                ? "border-slate-200 bg-slate-100/80 text-slate-700"
                : "border-slate-300 bg-slate-50/40 focus:border-indigo-600 focus:bg-white focus:ring-2 focus:ring-indigo-600/20"
            }`}
          />

          <div
            id="request-input-meta"
            className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs"
          >
            <span className={validationError ? "text-amber-700" : "text-slate-500"}>
              {validationError
                ? validationError
                : `Minimum ${MIN_CLIENT_REQUEST_CHARS} non-whitespace characters.`}
            </span>
            <span
              className={`tabular-nums font-medium ${
                isOverLimit ? "text-red-700" : "text-slate-500"
              }`}
            >
              {charCount.toLocaleString()} / {MAX_CLIENT_REQUEST_CHARS.toLocaleString()} characters
            </span>
          </div>
        </div>

        {errorMessage ? (
          <div
            role="alert"
            aria-live="polite"
            className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900"
          >
            <p className="font-medium">{errorMessage}</p>
            {errorDetails.length > 0 ? (
              <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-xs text-red-800">
                {errorDetails.map((detail, idx) => (
                  <li key={`${detail}-${idx}`}>{detail}</li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : null}

        {isBaselineLocked ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-600">
            <span>
              Baseline text is immutable so earlier evidence offsets stay accurate. Submit a
              clarification in{" "}
              <a
                href="#clarification-response-panel"
                className="font-semibold text-indigo-700 underline hover:text-indigo-900"
              >
                Latest clarification response
              </a>{" "}
              or create a{" "}
              <button
                type="button"
                onClick={onClear}
                className="font-semibold text-indigo-700 underline hover:text-indigo-900"
              >
                New project draft
              </button>
              .
            </span>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <button
                type="submit"
                disabled={!canSubmit}
                aria-busy={isLoading}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-700 px-4 py-2.5 text-sm font-medium text-white shadow-xs transition-colors hover:bg-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-600"
              >
                {isLoading ? (
                  <>
                    <span
                      className="h-4 w-4 rounded-full border-2 border-white/30 border-t-white animate-spin motion-reduce:animate-none"
                      aria-hidden="true"
                    />
                    Analyzing request...
                  </>
                ) : (
                  "Analyze request"
                )}
              </button>

              {value.length > 0 ? (
                <button
                  type="button"
                  onClick={onClear}
                  disabled={isLoading}
                  className="inline-flex items-center justify-center rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Clear
                </button>
              ) : null}
            </div>

            <p className="text-xs text-slate-500">
              Every confirmed requirement is deterministically checked against your exact text.
            </p>
          </div>
        )}
      </form>
    </section>
  );
}
