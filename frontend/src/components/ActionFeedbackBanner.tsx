import type { ActionFeedback } from "@/lib/export";

interface ActionFeedbackBannerProps {
  feedback: ActionFeedback | null;
}

export function ActionFeedbackBanner({ feedback }: ActionFeedbackBannerProps) {
  if (!feedback) {
    return null;
  }

  const isError = feedback.kind === "error";

  return (
    <p
      role={isError ? "alert" : "status"}
      aria-live="polite"
      className={`rounded-md border px-3 py-1.5 text-xs font-medium ${
        isError
          ? "border-red-200 bg-red-50 text-red-800"
          : "border-emerald-200 bg-emerald-50 text-emerald-800"
      }`}
    >
      {feedback.message}
    </p>
  );
}
