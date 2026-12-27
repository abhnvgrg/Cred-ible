import { beforeEach, describe, expect, it, vi } from "vitest";
import { loadSessionToken } from "@/lib/auth";
import { jsonResponse, mockBackend, requestsTo, signIn } from "./helpers";

let apiFetch: typeof import("@/lib/api").apiFetch;
let isSignInRequired: typeof import("@/lib/api").isSignInRequired;

beforeEach(async () => {
  // Each test starts without knowing whether the backend is awake.
  vi.resetModules();
  ({ apiFetch, isSignInRequired } = await import("@/lib/api"));
});

const healthy = () => jsonResponse({ status: "ok" });

describe("requests", () => {
  it("sends the session token", async () => {
    signIn("abc");
    let authorization: string | null = null;
    mockBackend((path, init) => {
      if (path === "/health") return healthy();
      authorization = new Headers(init.headers).get("Authorization");
      return jsonResponse({ ok: true });
    });

    await expect(apiFetch("/score")).resolves.toEqual({ ok: true });
    expect(authorization).toBe("Bearer abc");
  });

  it("reports validation messages", async () => {
    mockBackend((path) =>
      path === "/health" ? healthy() : jsonResponse({ detail: [{ msg: "Too short" }, { msg: "Not an email" }] }, 422)
    );
    await expect(apiFetch("/auth/register")).rejects.toThrow("API request failed (422): Too short; Not an email");
  });

  it("clears an expired session", async () => {
    signIn();
    mockBackend((path) => (path === "/health" ? healthy() : jsonResponse({ detail: "Invalid or expired session." }, 401)));

    const error = await apiFetch("/score").catch((caught: unknown) => caught);
    expect(isSignInRequired(error)).toBe(true);
    expect(loadSessionToken()).toBeNull();
  });

  it("keeps the session when a sign-in attempt has the wrong password", async () => {
    signIn();
    mockBackend((path) => (path === "/health" ? healthy() : jsonResponse({ detail: "Incorrect" }, 401)));

    await expect(apiFetch("/auth/login")).rejects.toThrow("Incorrect");
    expect(loadSessionToken()).toBe("test-token");
  });
});

describe("a sleeping backend", () => {
  it("is waited for, once, however many requests need it", async () => {
    vi.useFakeTimers();
    let awake = false;
    const backend = mockBackend((path) => {
      if (path === "/health") return awake ? healthy() : new Response("waking", { status: 503 });
      return jsonResponse({ path });
    });

    const requests = Promise.all([apiFetch("/personas"), apiFetch("/marketplace/offers")]);
    await vi.advanceTimersByTimeAsync(40_000);
    expect(requestsTo(backend, "/personas")).toBe(0);

    const checksWhileAsleep = requestsTo(backend, "/health");
    awake = true;
    await vi.advanceTimersByTimeAsync(2_000);
    await expect(requests).resolves.toEqual([{ path: "/personas" }, { path: "/marketplace/offers" }]);
    expect(requestsTo(backend, "/health")).toBe(checksWhileAsleep + 1);

    await apiFetch("/personas");
    expect(requestsTo(backend, "/health")).toBe(checksWhileAsleep + 1);
  });

  it("is given up on eventually", async () => {
    vi.useFakeTimers();
    mockBackend(() => new Response("waking", { status: 503 }));

    const outcome = expect(apiFetch("/personas")).rejects.toThrow("Unable to reach Cred-ible API.");
    await vi.advanceTimersByTimeAsync(95_000);
    await outcome;
  });

  it("stops being waited for when the caller cancels", async () => {
    const backend = mockBackend(() => new Response("waking", { status: 503 }));
    const controller = new AbortController();

    const outcome = expect(apiFetch("/score", { signal: controller.signal })).rejects.toThrow("timed out");
    controller.abort();
    await outcome;
    expect(requestsTo(backend, "/score")).toBe(0);
  });
});
