/** Path on this site that next.config.mjs forwards to the backend. */
const PROXY_PATH = "/backend";

/** The backend's own address. next.config.mjs fills in the default. */
const BACKEND_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").trim().replace(/\/+$/, "");

export function isLocalBackend(): boolean {
  return ["localhost", "127.0.0.1", "[::1]"].includes(new URL(BACKEND_URL).hostname);
}

/** Browsers reach a hosted backend through this site, because ad blockers can stop requests to other sites. */
export function backendUrl(path: string): string {
  const useProxy = typeof window !== "undefined" && !isLocalBackend();
  return `${useProxy ? `${window.location.origin}${PROXY_PATH}` : BACKEND_URL}/${path.replace(/^\//, "")}`;
}
