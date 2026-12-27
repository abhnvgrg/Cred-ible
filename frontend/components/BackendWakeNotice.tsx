"use client";

import { useEffect } from "react";
import { wakeBackend } from "@/lib/backend-status";
import { useBackendWaiting } from "@/lib/use-backend-waiting";

/** Wakes the backend as soon as someone visits, and explains the wait when a request needs it. */
export function BackendWakeNotice() {
  const waiting = useBackendWaiting();

  useEffect(() => {
    void wakeBackend();
  }, []);

  return (
    <div role="status">
      {waiting ? (
        <p className="border-b border-indigo-400/30 bg-indigo-500/15 px-5 py-3 text-center text-sm text-slate-200">
          The scoring service is starting up after a quiet spell. This can take about a minute, and your request will
          continue on its own.
        </p>
      ) : null}
    </div>
  );
}
