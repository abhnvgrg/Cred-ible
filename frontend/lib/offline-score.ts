import type {
  AgentScoreOutput,
  BorrowerSignalInput,
  ComplianceAgentOutput,
  ConfidenceLevel,
  GSTSignal,
  IncomeProofType,
  ScoreResponse
} from "@/lib/scoring";
import { loanBand, riskLevelFromScore, scoreFromInternal } from "@/lib/score-bands";

const CONFIDENCE_WEIGHT: Record<ConfidenceLevel, number> = {
  high: 1,
  medium: 0.7,
  low: 0.4
};

const COMPONENT_WEIGHTS = { income: 0.4, repayment: 0.4, lifestyle: 0.2 };
// Neutral value for a signal the applicant's data does not show.
const UNOBSERVED = 0.5;

const PROHIBITED_SIGNALS = new Set(["religion", "caste", "gender", "political_affiliation"]);
const OFFLINE_DISCLAIMER =
  "Offline fallback estimate generated in the frontend because live scoring was unavailable.";

const OFFLINE_PERSONA_PAYLOADS: Record<string, BorrowerSignalInput> = {
  raju: {
    borrower_name: "Raju",
    upi: {
      transaction_frequency_per_month: 180,
      average_transaction_value_inr: 450,
      merchant_diversity_score: 0.74,
      regularity_score: 0.88,
      months_of_history: 14,
      monthly_volume_trend_pct: 8
    },
    gst: {
      filing_frequency: "not_applicable",
      filing_consistency_score: 0,
      missed_filings_last_12m: 0,
      revenue_trend_pct: 0,
      is_applicable: false
    },
    rent: {
      rent_amount_inr: 6500,
      on_time_payment_ratio: 0.98,
      late_payments_last_24m: 0,
      tenancy_months: 36,
      longest_gap_months: 0
    },
    mobile: {
      recharge_frequency_per_month: 1,
      average_recharge_value_inr: 299,
      consistency_score: 0.91,
      finance_app_usage_score: 0.86,
      risky_app_usage_score: 0.08,
      monthly_data_usage_gb: 18
    },
    utilities: {
      electricity_on_time_ratio: 0.94,
      water_on_time_ratio: 0.92,
      average_monthly_total_inr: 2100,
      payment_months_observed: 24
    },
    employment: {
      employment_type: "self_employed",
      monthly_income_inr: 32000,
      income_stability_score: 0.78,
      months_in_current_work: 120,
      income_proof_type: "bank_statement"
    },
    existing_emi_on_time_ratio: 1,
    declared_attributes: {}
  },
  priya: {
    borrower_name: "Priya",
    upi: {
      transaction_frequency_per_month: 40,
      average_transaction_value_inr: 3200,
      merchant_diversity_score: 0.63,
      regularity_score: 0.52,
      months_of_history: 12,
      monthly_volume_trend_pct: 3
    },
    gst: {
      filing_frequency: "quarterly",
      filing_consistency_score: 0.72,
      missed_filings_last_12m: 1,
      revenue_trend_pct: 5,
      is_applicable: true
    },
    rent: {
      rent_amount_inr: 18000,
      on_time_payment_ratio: 0.91,
      late_payments_last_24m: 2,
      tenancy_months: 24,
      longest_gap_months: 0
    },
    mobile: {
      recharge_frequency_per_month: 0.9,
      average_recharge_value_inr: 449,
      consistency_score: 0.77,
      finance_app_usage_score: 0.88,
      risky_app_usage_score: 0.12,
      monthly_data_usage_gb: 26
    },
    utilities: {
      electricity_on_time_ratio: 0.96,
      water_on_time_ratio: 0.94,
      average_monthly_total_inr: 3500,
      payment_months_observed: 24
    },
    employment: {
      employment_type: "freelance",
      monthly_income_inr: 68000,
      income_stability_score: 0.58,
      months_in_current_work: 48,
      income_proof_type: "invoice"
    },
    existing_emi_on_time_ratio: 0.98,
    declared_attributes: {}
  },
  mohammed: {
    borrower_name: "Mohammed",
    upi: {
      transaction_frequency_per_month: 95,
      average_transaction_value_inr: 1100,
      merchant_diversity_score: 0.69,
      regularity_score: 0.75,
      months_of_history: 18,
      monthly_volume_trend_pct: 6
    },
    gst: {
      filing_frequency: "monthly",
      filing_consistency_score: 0.95,
      missed_filings_last_12m: 0,
      revenue_trend_pct: 7,
      is_applicable: true
    },
    rent: {
      rent_amount_inr: 12000,
      on_time_payment_ratio: 0.83,
      late_payments_last_24m: 1,
      tenancy_months: 60,
      longest_gap_months: 3
    },
    mobile: {
      recharge_frequency_per_month: 1.6,
      average_recharge_value_inr: 499,
      consistency_score: 0.82,
      finance_app_usage_score: 0.84,
      risky_app_usage_score: 0.18,
      monthly_data_usage_gb: 32
    },
    utilities: {
      electricity_on_time_ratio: 0.88,
      water_on_time_ratio: 0.9,
      average_monthly_total_inr: 4300,
      payment_months_observed: 24
    },
    employment: {
      employment_type: "self_employed",
      monthly_income_inr: 95000,
      income_stability_score: 0.72,
      months_in_current_work: 132,
      income_proof_type: "bank_statement"
    },
    existing_emi_on_time_ratio: 0.9,
    declared_attributes: {}
  }
};

function clamp01(value: number): number {
  return Math.max(0, Math.min(1, value));
}

function ratio(value: number, target: number): number {
  return clamp01(value / target);
}

function inverseRatio(value: number, threshold: number): number {
  return clamp01(1 - value / threshold);
}

function trendScore(trendPct: number, worst: number, best: number): number {
  return clamp01((trendPct - worst) / (best - worst));
}

function bandScore(value: number, low: number, high: number, hardUpper: number): number {
  if (value < 0 || value >= hardUpper) return 0;
  if (value < low) return clamp01(value / low);
  if (value <= high) return 1;
  return clamp01(1 - (value - high) / (hardUpper - high));
}

function toScore(quality: number): number {
  return Math.round(clamp01(quality) * 100);
}

function confidenceFromQuality(quality: number): ConfidenceLevel {
  if (quality >= 0.78) return "high";
  if (quality >= 0.55) return "medium";
  return "low";
}

const INCOME_PROOF_SCORE: Record<IncomeProofType, number> = {
  salary_slip: 1,
  bank_statement: 0.95,
  invoice: 0.9,
  self_declared: 0.55
};

function gstQuality(gst: GSTSignal | null): number {
  if (!gst?.is_applicable) return 0.8;
  return clamp01(
    gst.filing_consistency_score * 0.55 +
      inverseRatio(gst.missed_filings_last_12m, 6) * 0.25 +
      trendScore(gst.revenue_trend_pct, -20, 20) * 0.2
  );
}

function runIncomeAgent({ upi, gst, employment }: BorrowerSignalInput): AgentScoreOutput {
  const historyScore = ratio(upi.months_of_history, 24);
  const tenureScore =
    employment.months_in_current_work === null ? UNOBSERVED : ratio(employment.months_in_current_work, 60);
  const quality =
    upi.regularity_score * 0.22 +
    ratio(upi.transaction_frequency_per_month, 160) * 0.16 +
    historyScore * 0.1 +
    upi.merchant_diversity_score * 0.1 +
    employment.income_stability_score * 0.22 +
    tenureScore * 0.1 +
    INCOME_PROOF_SCORE[employment.income_proof_type] * 0.05 +
    gstQuality(gst) * 0.05;

  let penalties = 0;
  const flags: string[] = [];
  if (upi.monthly_volume_trend_pct < -10) {
    penalties += Math.min(0.12, Math.abs(upi.monthly_volume_trend_pct + 10) / 120);
    flags.push("UPI transaction volume trend is declining");
  }
  if (employment.income_proof_type === "self_declared") {
    penalties += 0.08;
    flags.push("Income proof is self-declared");
  }
  if (gst?.is_applicable) {
    penalties += Math.min(0.22, gst.missed_filings_last_12m * 0.03);
    if (gst.missed_filings_last_12m > 0) {
      flags.push(`${gst.missed_filings_last_12m} missed GST filing(s) in last 12 months`);
    }
    if (gst.revenue_trend_pct < -15) {
      penalties += 0.05;
      flags.push("GST-reported revenue trend is strongly negative");
    }
  }

  const finalQuality = clamp01(clamp01(quality) - penalties);
  return {
    score: toScore(finalQuality),
    confidence: confidenceFromQuality(finalQuality * 0.8 + historyScore * 0.2),
    reasoning:
      "Income stability blends UPI consistency, historical depth, work tenure, income proof quality, and GST behavior when applicable.",
    flags
  };
}

function runRepaymentAgent(payload: BorrowerSignalInput): AgentScoreOutput {
  const { rent, utilities, existing_emi_on_time_ratio: emiRatio } = payload;
  const utilityRatios = [utilities.electricity_on_time_ratio, utilities.water_on_time_ratio].filter(
    (value): value is number => value !== null
  );
  const utilityScore = utilityRatios.length
    ? utilityRatios.reduce((sum, value) => sum + value, 0) / utilityRatios.length
    : UNOBSERVED;
  const unobservedWeight =
    (rent ? 0 : 0.58) + (utilityRatios.length ? 0 : 0.22) + (emiRatio === null ? 0.2 : 0);

  const quality =
    (rent ? rent.on_time_payment_ratio : UNOBSERVED) * 0.36 +
    utilityScore * 0.22 +
    (emiRatio ?? UNOBSERVED) * 0.2 +
    (rent ? ratio(rent.tenancy_months, 36) : UNOBSERVED) * 0.1 +
    (rent ? inverseRatio(rent.longest_gap_months, 6) : UNOBSERVED) * 0.07 +
    (rent ? inverseRatio(rent.late_payments_last_24m, 10) : UNOBSERVED) * 0.05;

  let penalties = 0;
  const flags: string[] = [];
  if (rent && rent.longest_gap_months >= 2) {
    penalties += Math.min(0.2, (rent.longest_gap_months - 1) * 0.04);
    flags.push(`Rental payment gap of ${rent.longest_gap_months} month(s) observed`);
  }
  if (rent && rent.late_payments_last_24m > 0) {
    penalties += Math.min(0.16, rent.late_payments_last_24m * 0.02);
    flags.push(`${rent.late_payments_last_24m} late rent payment(s) in 24 months`);
  }
  if (emiRatio !== null && emiRatio < 0.85) {
    penalties += Math.min(0.15, (0.85 - emiRatio) * 0.8);
    flags.push("Existing EMI repayment ratio is below preferred threshold");
  }
  if (!rent && !utilityRatios.length && emiRatio === null) {
    flags.push("No rent, utility or EMI payments were available to assess repayment");
  }

  const finalQuality = clamp01(clamp01(quality) - penalties);
  return {
    score: toScore(finalQuality),
    confidence: confidenceFromQuality(
      finalQuality * 0.75 + ratio(utilities.payment_months_observed, 24) * 0.25 - unobservedWeight * 0.3
    ),
    reasoning:
      "Repayment behavior is driven by rent timeliness, utility bill discipline, EMI consistency, and payment-gap risk.",
    flags
  };
}

function runLifestyleAgent({ mobile, upi }: BorrowerSignalInput): AgentScoreOutput {
  const rechargeScore =
    mobile.recharge_frequency_per_month === null
      ? UNOBSERVED
      : bandScore(mobile.recharge_frequency_per_month, 0.8, 2.5, 8);
  const dataScore =
    mobile.monthly_data_usage_gb === null ? UNOBSERVED : bandScore(mobile.monthly_data_usage_gb, 4, 50, 180);
  const quality =
    (mobile.consistency_score ?? UNOBSERVED) * 0.25 +
    (mobile.finance_app_usage_score ?? UNOBSERVED) * 0.2 +
    (1 - (mobile.risky_app_usage_score ?? UNOBSERVED)) * 0.25 +
    upi.merchant_diversity_score * 0.15 +
    rechargeScore * 0.1 +
    dataScore * 0.05;

  let penalties = 0;
  const flags: string[] = [];
  if (mobile.risky_app_usage_score !== null && mobile.risky_app_usage_score > 0.6) {
    penalties += Math.min(0.2, (mobile.risky_app_usage_score - 0.6) * 0.6);
    flags.push("Elevated risky app usage pattern detected");
  }
  if (mobile.consistency_score !== null && mobile.consistency_score < 0.4) {
    penalties += 0.08;
    flags.push("Mobile recharge behavior appears inconsistent");
  }

  const finalQuality = clamp01(clamp01(quality) - penalties);
  return {
    score: toScore(finalQuality),
    confidence: confidenceFromQuality(finalQuality * 0.8 + ratio(upi.months_of_history, 24) * 0.2),
    reasoning:
      "Lifestyle score evaluates digital consistency, app-risk exposure, spending diversity, and recharge/data usage regularity.",
    flags
  };
}

function runComplianceAgent(payload: BorrowerSignalInput): ComplianceAgentOutput {
  const { employment, upi, gst, rent, utilities, mobile, existing_emi_on_time_ratio: emiRatio } = payload;
  const flags: string[] = [];
  let severity = 0;
  const raise = (points: number, flag: string) => {
    severity += points;
    flags.push(flag);
  };

  const prohibitedFound = Object.keys(payload.declared_attributes)
    .map((key) => key.trim().toLowerCase())
    .filter((key) => PROHIBITED_SIGNALS.has(key))
    .sort();
  if (prohibitedFound.length) {
    raise(5, `Prohibited sensitive attributes present in input: ${prohibitedFound.join(", ")}`);
  }
  if (employment.monthly_income_inr > 200_000 && upi.average_transaction_value_inr < 400) {
    raise(2, "Declared income appears inconsistent with transaction behavior");
  }
  if (gst?.is_applicable && gst.missed_filings_last_12m >= 4) {
    raise(2, "High GST filing irregularity detected");
  } else if (gst?.is_applicable && gst.missed_filings_last_12m >= 2) {
    raise(1, "Moderate GST filing irregularity detected");
  }
  const electricityRatio = utilities.electricity_on_time_ratio;
  if (rent && rent.longest_gap_months >= 4 && electricityRatio !== null && electricityRatio < 0.6) {
    raise(2, "Multiple repayment stress indicators detected");
  }
  if (emiRatio !== null && emiRatio < 0.75) {
    raise(2, "Severe EMI repayment stress detected");
  }
  if (mobile.risky_app_usage_score !== null && mobile.risky_app_usage_score > 0.75) {
    raise(1, "Very high risky app usage pattern detected");
  }

  return {
    rbi_compliant: prohibitedFound.length === 0,
    fraud_risk: severity >= 5 ? "high" : severity >= 2 ? "medium" : "low",
    flags,
    notes:
      "Compliance checks evaluate RBI-sensitive attribute usage and cross-signal consistency. Higher severity indicates stronger review requirement."
  };
}

function compliancePenalty(compliance: ComplianceAgentOutput): number {
  let penalty = Math.min(14, compliance.flags.length * 1.8);
  if (compliance.fraud_risk === "medium") penalty += 8;
  if (compliance.fraud_risk === "high") penalty += 18;
  if (!compliance.rbi_compliant) penalty += 10;
  return Math.min(36, penalty);
}

function formatInr(value: number): string {
  return `₹${Math.round(value).toLocaleString("en-IN")}`;
}

function resolvedConfidence(
  agents: AgentScoreOutput[],
  compliance: ComplianceAgentOutput,
  penalty: number
): ConfidenceLevel {
  const scores = agents.map((agent) => agent.score);
  const spread = Math.max(...scores) - Math.min(...scores);
  const base = agents.reduce((sum, agent) => sum + CONFIDENCE_WEIGHT[agent.confidence], 0) / agents.length;
  const value =
    base - Math.min(0.2, spread / 120) - Math.min(0.25, penalty / 120) - (compliance.rbi_compliant ? 0 : 0.18);
  if (value >= 0.78) return "high";
  if (value >= 0.52) return "medium";
  return "low";
}

/** Applies the backend's agent rules in the browser. The trained model is not available offline. */
export function scoreBorrowerOffline(
  payload: BorrowerSignalInput,
  options?: { processingTimeMs?: number }
): ScoreResponse {
  const income = runIncomeAgent(payload);
  const repayment = runRepaymentAgent(payload);
  const lifestyle = runLifestyleAgent(payload);
  const compliance = runComplianceAgent(payload);

  const contributions = {
    income: income.score * COMPONENT_WEIGHTS.income,
    repayment: repayment.score * COMPONENT_WEIGHTS.repayment,
    lifestyle: lifestyle.score * COMPONENT_WEIGHTS.lifestyle
  };
  const weighted = contributions.income + contributions.repayment + contributions.lifestyle;
  const penalty = compliancePenalty(compliance);
  const finalScore = scoreFromInternal(weighted - penalty);
  const band = loanBand(finalScore);
  const riskFactors = [...compliance.flags, ...repayment.flags, ...income.flags, ...lifestyle.flags];

  return {
    final_score: finalScore,
    risk_level: riskLevelFromScore(finalScore),
    confidence: resolvedConfidence([income, repayment, lifestyle], compliance, penalty),
    explanation:
      `Your score is based mostly on income stability (${income.score}/100) and payment history ` +
      `(${repayment.score}/100), with digital-behaviour consistency (${lifestyle.score}/100) as a smaller input. ` +
      `Together those signals average ${weighted.toFixed(1)} out of 100. ` +
      `A ${penalty.toFixed(1)}-point data-quality and compliance adjustment then gives ${finalScore} out of 900. The trained model is not used offline, so the live score can differ.`,
    agent_breakdown: {
      income: income.score,
      repayment: repayment.score,
      lifestyle: lifestyle.score,
      compliance: compliance.rbi_compliant && compliance.fraud_risk === "low" ? "pass" : "review"
    },
    component_weights: { ...COMPONENT_WEIGHTS },
    component_contributions: contributions,
    rbi_flags: compliance.flags,
    risk_factors: riskFactors.slice(0, 3),
    recommended_loan_limit: `${formatInr(band.min)} - ${formatInr(band.max)}`,
    processing_time_ms: options?.processingTimeMs ?? 900,
    disclaimer: OFFLINE_DISCLAIMER,
    agent_outputs: { income, repayment, lifestyle, compliance }
  };
}

export function loadOfflinePersonaPayload(personaId: string): BorrowerSignalInput | null {
  const payload = OFFLINE_PERSONA_PAYLOADS[personaId.trim().toLowerCase()];
  if (!payload) return null;
  return JSON.parse(JSON.stringify(payload)) as BorrowerSignalInput;
}
