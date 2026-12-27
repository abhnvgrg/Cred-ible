import { vi } from "vitest";
import { saveAuthSession } from "@/lib/auth";

export function signIn(token = "test-token"): void {
  saveAuthSession({
    user_id: "user_1",
    full_name: "Test User",
    work_email: "test@example.com",
    organization: "Acme",
    role: "analyst",
    session_token: token,
    expires_in_seconds: 3600,
    message: "Signed in successfully."
  });
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

/** The path the backend sees, after this site has forwarded the request. */
function backendPath(input: RequestInfo | URL): string {
  return new URL(String(input)).pathname.replace(/^\/backend/, "");
}

type Handler = (path: string, init: RequestInit) => Response | Promise<Response>;

/** Replaces fetch. The backend counts as awake unless the handler answers /health itself. */
export function mockBackend(handler: Handler) {
  const mock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const path = backendPath(input);
    return handler(path, init);
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

export function requestsTo(mock: ReturnType<typeof mockBackend>, path: string): number {
  return mock.mock.calls.filter(([input]) => backendPath(input) === path).length;
}
