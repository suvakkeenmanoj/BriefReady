"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { ActionFeedback } from "@/lib/export";

export function useTimedFeedback(durationMs = 3000) {
  const [feedback, setFeedback] = useState<ActionFeedback | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
    };
  }, []);

  const showFeedback = useCallback(
    (nextFeedback: ActionFeedback) => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
      setFeedback(nextFeedback);
      timerRef.current = setTimeout(() => {
        setFeedback(null);
      }, durationMs);
    },
    [durationMs]
  );

  return { feedback, showFeedback };
}
