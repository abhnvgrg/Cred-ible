import { API_BASE_URL } from "@/lib/env";

// The hosted backend sleeps when idle and takes about a minute to start again.
const MAX_WAIT_MS = 90_000;
const ATTEMPT_TIMEOUT_MS = 15_000;
const RETRY_DELAY_MS = 2_000;
// Shorter than the host's 15-minute idle limit.
const AWAKE_FOR_MS = 10 * 60_000;

let awakeUntil = 0;
let wakeUp: Promise<boolean> | null = null;
let waitingRequests = 0;
const listeners = new Set<() => void>();

function changeWaiting(difference: number): void {
  waitingRequests += difference;
  listeners.forEach((listener) => listener());
}

function sleepsWhenIdle(): boolean {
  if (typeof window === "undefined") return false;
  return !["localhost", "127.0.0.1", "[::1]"].includes(new URL(API_BASE_URL).hostname);
}

async function isHealthy(): Promise<boolean> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), ATTEMPT_TIMEOUT_MS);
  try {
    const response = await fetch(`${API_BASE_URL}/health`, { cache: "no-store", signal: controller.signal });
    return response.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

async function pollUntilHealthy(): Promise<boolean> {
  const deadline = Date.now() + MAX_WAIT_MS;
  while (navigator.onLine) {
    if (await isHealthy()) {
      markBackendAwake();
      return true;
    }
    if (Date.now() + RETRY_DELAY_MS >= deadline) return false;
    await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
  }
  return false;
}

export function markBackendAwake(): void {
  awakeUntil = Date.now() + AWAKE_FOR_MS;
}

export function markBackendUnknown(): void {
  awakeUntil = 0;
}

/** Starts the backend if it is asleep. Callers share one attempt. Resolves to whether it answered. */
export function wakeBackend(): Promise<boolean> {
  if (!sleepsWhenIdle() || Date.now() < awakeUntil) return Promise.resolve(true);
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
    const awake = await Promise.race([wakeBackend(), aborted]);
    if (!awake) throw new Error("The scoring service did not start.");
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
