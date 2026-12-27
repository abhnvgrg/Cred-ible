export type AuthRole = "analyst" | "admin" | "owner";

export interface AuthSession {
  user_id: string;
  full_name: string;
  work_email: string;
  organization: string;
  role: AuthRole;
  session_token: string;
  expires_in_seconds: number;
  message: string;
}

const AUTH_SESSION_KEY = "cred-ible:auth-session:v1";
const AUTH_TOKEN_KEY = "cred-ible:session-token:v1";
export const AUTH_CHANGED_EVENT = "cred-ible:auth-changed";
const DEFAULT_SIGNED_IN_PATH = "/persona-selection";

function notifyAuthChanged(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(AUTH_CHANGED_EVENT));
}

function setSessionStorageValue(key: string, value: string): boolean {
  if (typeof window === "undefined") return false;
  try {
    window.sessionStorage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}

function removeSessionStorageValue(key: string): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(key);
  } catch {
    return;
  }
}

export function saveAuthSession(session: AuthSession): boolean {
  const ok = setSessionStorageValue(AUTH_SESSION_KEY, JSON.stringify(session));
  try {
    if (typeof window !== "undefined") {
      window.localStorage.setItem(AUTH_TOKEN_KEY, session.session_token);
    }
  } catch {}
  notifyAuthChanged();
  return ok;
}

export function loadSessionToken(): string | null {
  try {
    if (typeof window === "undefined") return null;
    return window.localStorage.getItem(AUTH_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function clearSessionToken(): void {
  removeSessionStorageValue(AUTH_SESSION_KEY);
  try {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(AUTH_TOKEN_KEY);
    }
  } catch {}
  notifyAuthChanged();
}

/** Builds a sign-in or register link that returns the visitor to `nextPath`. */
export function authLink(page: "/login" | "/register", nextPath: string | null): string {
  return nextPath ? `${page}?next=${encodeURIComponent(nextPath)}` : page;
}

/** Accepts only paths inside this app, so a crafted link cannot redirect elsewhere. */
export function safeNextPath(rawPath: string | null): string {
  if (!rawPath?.startsWith("/")) return DEFAULT_SIGNED_IN_PATH;
  try {
    const base = "http://app.invalid";
    const url = new URL(rawPath, base);
    return url.origin === base ? `${url.pathname}${url.search}` : DEFAULT_SIGNED_IN_PATH;
  } catch {
    return DEFAULT_SIGNED_IN_PATH;
  }
}
