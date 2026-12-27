import { describe, expect, it } from "vitest";
import { loadOfflinePersonaPayload, scoreBorrowerOffline } from "@/lib/offline-score";
import { loanBand, riskLevelFromScore, scoreFromInternal } from "@/lib/score-bands";

describe("score bands", () => {
  it("maps 0-100 to the 300-900 scale", () => {
    expect([-5, 0, 50, 100, 120].map(scoreFromInternal)).toEqual([300, 300, 600, 900, 900]);
  });

  it("changes risk level at 650 and 800", () => {
    expect([649, 650, 799, 800].map(riskLevelFromScore)).toEqual(["high", "medium", "medium", "low"]);
  });

  it("never lowers the loan range as the score rises", () => {
    const limits = [300, 520, 680, 790, 870].map((score) => loanBand(score).max);
    expect(limits).toEqual([...limits].sort((a, b) => a - b));
  });
});

describe("offline scoring", () => {
  // The backend gives these scores for the same borrowers when the trained model is not used.
  it.each([
    ["raju", 846],
    ["priya", 736],
    ["mohammed", 762]
  ])("matches the backend's rules for %s", (persona, expected) => {
    const payload = loadOfflinePersonaPayload(persona);
    expect(payload).not.toBeNull();
    expect(scoreBorrowerOffline(payload!).final_score).toBe(expected);
  });

  it("scores signals that were not observed neutrally", () => {
    const payload = loadOfflinePersonaPayload("raju")!;
    const response = scoreBorrowerOffline({ ...payload, rent: null, existing_emi_on_time_ratio: null });
    expect(response.agent_breakdown.repayment).toBeGreaterThan(40);
    expect(response.agent_breakdown.repayment).toBeLessThan(scoreBorrowerOffline(payload).agent_breakdown.repayment);
  });

  it("does not know other personas", () => {
    expect(loadOfflinePersonaPayload("nobody")).toBeNull();
  });
});
