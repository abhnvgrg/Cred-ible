import { describe, expect, it } from "vitest";
import { passwordProblem, passwordStrength } from "@/lib/password";

describe("passwordProblem", () => {
  it("accepts exactly what the backend accepts", () => {
    expect(passwordProblem("a".repeat(11))).toContain("Add 1 more");
    expect(passwordProblem("a".repeat(12))).toBeNull();
    expect(passwordProblem("a".repeat(128))).toBeNull();
    expect(passwordProblem("a".repeat(129))).toContain("at most 128");
  });

  it("counts an emoji as one character, as the backend does", () => {
    expect(passwordProblem("😀".repeat(6))).toContain("Add 6 more");
  });
});

describe("passwordStrength", () => {
  it.each([
    ["", ""],
    ["Xk9#mP2$", "Too short"],
    ["aaaaaaaaaaaaaaaa", "Weak"],
    ["abcdefghijklmnop", "Weak"],
    ["password1234", "Weak"],
    ["correct horse battery", "Strong"],
    ["Xk9#mP2$vL7qRt", "Strong"]
  ])("rates %j as %j", (password, label) => {
    expect(passwordStrength(password).label).toBe(label);
  });

  it("gives little credit for the person's own details", () => {
    const details = ["Aarav Mehta", "aarav@firm.in"];
    expect(passwordStrength("aaravmehta2026", details).score).toBeLessThan(passwordStrength("aaravmehta2026").score);
  });
});
