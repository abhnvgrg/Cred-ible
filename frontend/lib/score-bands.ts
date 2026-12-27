import type { FraudRiskLevel } from "@/lib/scoring";

// Mirrors backend/app/score_bands.py. Change both together.
export const SCORE_MIN = 300;
export const SCORE_MAX = 900;

export function scoreFromInternal(internal: number): number {
  const bounded = Math.max(0, Math.min(100, internal));
  return Math.round(SCORE_MIN + (bounded * (SCORE_MAX - SCORE_MIN)) / 100);
}

export function riskLevelFromScore(score: number): FraudRiskLevel {
  if (score >= 800) return "low";
  if (score >= 650) return "medium";
  return "high";
}

export function loanBand(score: number): { min: number; max: number } {
  if (score < 520) return { min: 20_000, max: 50_000 };
  if (score < 680) return { min: 50_000, max: 150_000 };
  if (score < 790) return { min: 150_000, max: 300_000 };
  if (score < 870) return { min: 220_000, max: 450_000 };
  return { min: 300_000, max: 650_000 };
}
