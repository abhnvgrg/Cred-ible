"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { hasWaitingRequests, subscribeToWaiting } from "./backend-status";

// A backend that is already awake answers well within this.
const NOTICE_DELAY_MS = 2_500;

/** True once a request has been waiting for the backend to start for a noticeable time. */
export function useBackendWaiting(): boolean {
  const waiting = useSyncExternalStore(subscribeToWaiting, hasWaitingRequests, () => false);
  const [isSlow, setIsSlow] = useState(false);

  useEffect(() => {
    if (!waiting) return;
    const timer = window.setTimeout(() => setIsSlow(true), NOTICE_DELAY_MS);
    return () => {
      window.clearTimeout(timer);
      setIsSlow(false);
    };
  }, [waiting]);

  return waiting && isSlow;
}
