import { describe, expect, it } from "vitest";
import { authLink, clearSessionToken, loadSessionToken, safeNextPath } from "@/lib/auth";
import { signIn } from "./helpers";

describe("safeNextPath", () => {
  it.each(["/intake", "/ai-processing?source=intake"])("keeps the in-app path %s", (path) => {
    expect(safeNextPath(path)).toBe(path);
  });

  it.each([null, "", "intake", "//evil.example", "/\\evil.example", "https://evil.example", "javascript:alert(1)"])(
    "replaces %s with the default page",
    (path) => {
      expect(safeNextPath(path)).toBe("/persona-selection");
    }
  );
});

describe("authLink", () => {
  it("carries the page to return to", () => {
    expect(authLink("/login", "/ai-processing?source=intake")).toBe("/login?next=%2Fai-processing%3Fsource%3Dintake");
    expect(authLink("/register", null)).toBe("/register");
  });
});

it("stores and clears the session token", () => {
  signIn("abc");
  expect(loadSessionToken()).toBe("abc");
  clearSessionToken();
  expect(loadSessionToken()).toBeNull();
});
