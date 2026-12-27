import { clearSessionToken, loadSessionToken } from "./auth";
import { UNREACHABLE_MESSAGE, markBackendAwake, markBackendUnknown, waitForBackend } from "@/lib/backend-status";
import { backendUrl } from "@/lib/env";

type QueryValue = string | number | boolean | null | undefined;

type ApiRequestInit = RequestInit & {
  query?: Record<string, QueryValue>;
  timeoutMs?: number;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function isSignInRequired(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}

function buildApiUrl(path: string, query?: Record<string, QueryValue>): string {
  const url = new URL(backendUrl(path));

  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === null || value === undefined) continue;
      url.searchParams.set(key, String(value));
    }
  }

  return url.toString();
}

export async function apiFetch<T>(path: string, init: ApiRequestInit = {}): Promise<T> {
  const { query, headers: customHeaders, timeoutMs = 15000, ...requestInit } = init;
  const headers = new Headers(customHeaders);
  const abortController = new AbortController();
  const upstreamSignal = requestInit.signal;
  let timeoutHandle: ReturnType<typeof setTimeout> | null = null;

  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }

  if (requestInit.body && !(requestInit.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (!headers.has("Authorization")) {
    const token = loadSessionToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  const onAbort = () => abortController.abort();
  if (upstreamSignal) {
    if (upstreamSignal.aborted) {
      abortController.abort();
    } else {
      upstreamSignal.addEventListener("abort", onAbort, { once: true });
    }
  }

  try {
    // The timeout below covers the request itself, not the time the backend needs to start.
    await waitForBackend(abortController.signal);

    if (timeoutMs > 0) {
      timeoutHandle = setTimeout(() => abortController.abort(), timeoutMs);
    }

    const response = await fetch(buildApiUrl(path, query), {
      ...requestInit,
      headers,
      signal: abortController.signal,
      cache: requestInit.cache ?? "no-store"
    });

    if (response.status < 500) {
      markBackendAwake();
    }

    if (!response.ok) {
      const bodyText = await response.text();
      let detail = bodyText.trim();
      let isReadable = false;
      const contentType = response.headers.get("content-type") ?? "";
      if (contentType.includes("application/json")) {
        try {
          const bodyJson = JSON.parse(bodyText) as {
            detail?:
              | string
              | Array<{ msg?: string; loc?: Array<string | number> }>
              | Record<string, unknown>;
            error?: string;
            message?: string;
          };
          if (typeof bodyJson.detail === "string") {
            detail = bodyJson.detail;
            // The backend writes these for people. Server errors keep their status for the offline fallback.
            isReadable = response.status < 500 && detail.length > 0;
          } else if (Array.isArray(bodyJson.detail)) {
            const messages = bodyJson.detail
              .map((item) => (typeof item?.msg === "string" ? item.msg : null))
              .filter((value): value is string => Boolean(value));
            detail = messages.join("; ") || detail;
          } else {
            detail = bodyJson.error || bodyJson.message || detail;
          }
        } catch {
          detail = bodyText.trim();
        }
      }

      // Sign-in itself answers 401 for a wrong password, which says nothing about the stored session.
      if (response.status === 401 && path !== "/auth/login") {
        clearSessionToken();
      }

      const clippedDetail = detail.length > 240 ? `${detail.slice(0, 237)}...` : detail;
      throw new ApiError(
        isReadable ? clippedDetail : `API request failed (${response.status}): ${clippedDetail || response.statusText}`,
        response.status
      );
    }

    if (response.status === 204) {
      return undefined as T;
    }

    const contentType = response.headers.get("content-type") ?? "";
    if (contentType.includes("application/json")) {
      return (await response.json()) as T;
    }

    return (await response.text()) as T;
  } catch (error) {
    if (!(error instanceof ApiError) || error.status >= 500) {
      markBackendUnknown();
    }

    if (abortController.signal.aborted) {
      throw new Error("Request timed out while contacting Cred-ible API. Please retry.");
    }

    if (error instanceof ApiError) {
      throw error;
    }

    // fetch rejects with a TypeError when the request never got an answer.
    if (error instanceof TypeError) {
      throw new Error(`Unable to reach Cred-ible API. ${UNREACHABLE_MESSAGE}`);
    }

    if (error instanceof Error) {
      throw new Error(`Unable to reach Cred-ible API. ${error.message}`);
    }

    throw new Error("Unable to reach Cred-ible API.");
  } finally {
    if (timeoutHandle) clearTimeout(timeoutHandle);
    upstreamSignal?.removeEventListener("abort", onAbort);
  }
}
