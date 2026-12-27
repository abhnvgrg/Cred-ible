"use client";

import { useSyncExternalStore } from "react";
import { AUTH_CHANGED_EVENT, loadSessionToken } from "./auth";

function subscribe(onChange: () => void): () => void {
  window.addEventListener(AUTH_CHANGED_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(AUTH_CHANGED_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

/** Whether the visitor is signed in, or null while the page is still loading. */
export function useSignedIn(): boolean | null {
  return useSyncExternalStore<boolean | null>(
    subscribe,
    () => Boolean(loadSessionToken()),
    () => null
  );
}
