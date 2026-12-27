import { backendUrl, isLocalBackend } from "@/lib/env";

// The hosted backend sleeps when idle and takes about a minute to start again.
const MAX_WAIT_MS = 90_000;
const ATTEMPT_TIMEOUT_MS = 15_000;
const RETRY_DELAY_MS = 2_000;
// Shorter than the host's 15-minute idle limit.
const AWAKE_FOR_MS = 10 * 60_000;
// One failure can be a brief network drop. A sleeping backend still answers through this site's address.
const MAX_FAILURES_IN_A_ROW = 3;

export const UNREACHABLE_MESSAGE =
  "An ad blocker or privacy extension may be blocking Cred-ible, or your connection dropped. Allow this site, then try again.";

type BackendState = "awake" | "starting" | "unreachable";

let awakeUntil = 0;
let wakeUp: Promise<BackendState> | null = null;
let waitingRequests = 0;
const listeners = new Set<() => void>();

function changeWaiting(difference: number): void {
  waitingRequests += difference;
  listeners.forEach((listener) => listener());
}

function sleepsWhenIdle(): boolean {
  return typeof window !== "undefined" && !isLocalBackend();
}

async function checkHealth(): Promise<BackendState> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), ATTEMPT_TIMEOUT_MS);
  try {
    const response = await fetch(backendUrl("/health"), { cache: "no-store", signal: controller.signal });
    return response.ok ? "awake" : "starting";
  } catch {
    return controller.signal.aborted ? "starting" : "unreachable";
  } finally {
    clearTimeout(timer);
  }
}

async function pollUntilHealthy(): Promise<BackendState> {
  const deadline = Date.now() + MAX_WAIT_MS;
  let failures = 0;
  while (navigator.onLine) {
    const state = await checkHealth();
    if (state === "awake") {
      markBackendAwake();
      return state;
    }
    failures = state === "unreachable" ? failures + 1 : 0;
    if (failures === MAX_FAILURES_IN_A_ROW || Date.now() + RETRY_DELAY_MS >= deadline) return state;
    await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
  }
  return "unreachable";
}

export function markBackendAwake(): void {
  awakeUntil = Date.now() + AWAKE_FOR_MS;
}

export function markBackendUnknown(): void {
  awakeUntil = 0;
}

/** Starts the backend if it is asleep. Callers share one attempt. */
export function wakeBackend(): Promise<BackendState> {
  if (!sleepsWhenIdle() || Date.now() < awakeUntil) return Promise.resolve("awake");
  wakeUp ??= pollUntilHealthy().finally(() => {
    wakeUp = null;
  });
  return wakeUp;
}

/** Waits for the backend on behalf of a request, and gives up early when `signal` aborts. */
export async function waitForBackend(signal: AbortSignal): Promise<void> {
  if (!sleepsWhenIdle() || Date.now() < awakeUntil) return;

  let onAbort = () => {};
  const aborted = new Promise<never>((_, reject) => {
    onAbort = () => reject(new Error("Stopped waiting for the scoring service."));
    if (signal.aborted) onAbort();
    signal.addEventListener("abort", onAbort, { once: true });
  });

  changeWaiting(1);
  try {
    const state = await Promise.race([wakeBackend(), aborted]);
    if (state === "unreachable") throw new Error(UNREACHABLE_MESSAGE);
    if (state === "starting") throw new Error("The scoring service did not start.");
  } finally {
    signal.removeEventListener("abort", onAbort);
    changeWaiting(-1);
  }
}

export function subscribeToWaiting(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function hasWaitingRequests(): boolean {
  return waitingRequests > 0;
}
