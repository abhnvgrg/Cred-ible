from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

ConfidenceLevel = Literal["high", "medium", "low"]
FraudRiskLevel = Literal["low", "medium", "high"]
EmploymentType = Literal["salaried", "freelance", "self_employed"]
IncomeProofType = Literal["salary_slip", "invoice", "bank_statement", "self_declared"]
GSTFilingFrequency = Literal["monthly", "quarterly", "not_applicable"]
ComplianceStatus = Literal["pass", "fail", "review"]


class UPISignal(BaseModel):
    transaction_frequency_per_month: int = Field(ge=0, le=2000)
    average_transaction_value_inr: float = Field(ge=0, le=1_000_000)
    merchant_diversity_score: float = Field(ge=0, le=1)
    regularity_score: float = Field(ge=0, le=1)
    months_of_history: int = Field(ge=1, le=60)
    monthly_volume_trend_pct: float = Field(ge=-100, le=300)


class GSTSignal(BaseModel):
    filing_frequency: GSTFilingFrequency
    filing_consistency_score: float = Field(ge=0, le=1)
    missed_filings_last_12m: int = Field(ge=0, le=12)
    revenue_trend_pct: float = Field(ge=-100, le=300)
    is_applicable: bool = True


class RentalSignal(BaseModel):
    rent_amount_inr: float = Field(ge=0, le=500_000)
    on_time_payment_ratio: float = Field(ge=0, le=1)
    late_payments_last_24m: int = Field(ge=0, le=24)
    tenancy_months: int = Field(ge=1, le=600)
    longest_gap_months: int = Field(ge=0, le=36)


class UtilitySignal(BaseModel):
    electricity_on_time_ratio: float | None = Field(default=None, ge=0, le=1)
    water_on_time_ratio: float | None = Field(default=None, ge=0, le=1)
    average_monthly_total_inr: float = Field(ge=0, le=200_000)
    payment_months_observed: int = Field(ge=0, le=120)


class MobileAppSignal(BaseModel):
    recharge_frequency_per_month: float | None = Field(default=None, ge=0, le=30)
    average_recharge_value_inr: float | None = Field(default=None, ge=0, le=10_000)
    consistency_score: float | None = Field(default=None, ge=0, le=1)
    finance_app_usage_score: float | None = Field(default=None, ge=0, le=1)
    risky_app_usage_score: float | None = Field(default=None, ge=0, le=1)
    monthly_data_usage_gb: float | None = Field(default=None, ge=0, le=500)


class EmploymentSignal(BaseModel):
    employment_type: EmploymentType
    monthly_income_inr: float = Field(ge=0, le=5_000_000)
    income_stability_score: float = Field(ge=0, le=1)
    months_in_current_work: int | None = Field(default=None, ge=0, le=480)
    income_proof_type: IncomeProofType


class FinancialSignal(BaseModel):
    bank_balance_avg_3m_inr: float | None = None
    savings_rate_pct: float | None = Field(default=None, ge=-100, le=100)
    emi_to_income_ratio: float | None = Field(default=None, ge=0)


class CashFlowSignal(BaseModel):
    """How the account was run in the last six months. The score is built from these and nothing else.

    None means the statement does not show it. Shares are parts of one: 0.25 is a quarter.
    """

    months: float = Field(gt=0, le=6)
    monthly_income_inr: float = Field(ge=0)
    monthly_spend_inr: float = Field(ge=0)
    monthly_loan_payments_inr: float = Field(default=0, ge=0)
    lowest_balance_inr: float | None = None
    lowest_balance_on: date | None = None
    lowest_balance: float | None = None  # in months of income
    comfortable_days: float | None = Field(default=None, ge=0, le=1)  # days holding half a month's income
    steady_income: float | None = Field(default=None, ge=0, le=1)
    regular_payments: float | None = Field(default=None, ge=0)  # share of income
    shortfall_months: int = Field(default=0, ge=0, le=7)
    last_shortfall_on: date | None = None
    balances_add_up: bool | None = None
    loan_requested_inr: float | None = Field(default=None, ge=0)


class BorrowerSignalInput(BaseModel):
    """What a statement shows about a borrower. Only cash_flow is scored; the rest is evidence for the lender."""

    borrower_name: str = Field(min_length=1, max_length=100)
    upi: UPISignal
    gst: GSTSignal | None = None
    rent: RentalSignal | None = None
    mobile: MobileAppSignal
    utilities: UtilitySignal
    employment: EmploymentSignal
    existing_emi_on_time_ratio: float | None = Field(default=None, ge=0, le=1)
    financials: FinancialSignal | None = None
    cash_flow: CashFlowSignal | None = None
    declared_attributes: dict[str, str] = Field(default_factory=dict)


class AgentScoreOutput(BaseModel):
    score: int = Field(ge=0, le=100)
    confidence: ConfidenceLevel
    reasoning: str = Field(min_length=10)
    flags: list[str] = Field(default_factory=list)


class ComplianceAgentOutput(BaseModel):
    rbi_compliant: bool
    fraud_risk: FraudRiskLevel
    flags: list[str] = Field(default_factory=list)
    notes: str = Field(min_length=5)


class AgentBreakdown(BaseModel):
    income: int = Field(ge=0, le=100)
    repayment: int = Field(ge=0, le=100)
    lifestyle: int = Field(ge=0, le=100)
    compliance: ComplianceStatus


class ModelAssessment(BaseModel):
    score: int = Field(ge=300, le=900)
    trained_at_utc: str


class SignalPoints(BaseModel):
    """One habit, the points it earned and why. The points add up to final_score - 300."""

    key: str
    group: Literal["income", "repayment", "lifestyle"]
    label: str
    value: float | None
    points: int = Field(ge=0)
    max_points: int = Field(gt=0)
    reason: str
    improve: str | None = None


class LoanFit(BaseModel):
    monthly_payment_inr: float = Field(ge=0)
    smallest_loan_inr: float = Field(ge=0)
    largest_loan_inr: float = Field(ge=0)
    existing_payments_inr: float = Field(ge=0)
    assumes: str
    requested_loan_inr: float | None = None
    requested_payment_inr: float | None = None
    requested_miss_rate: float | None = Field(default=None, ge=0, le=1)
    requested_fits: bool | None = None


class ScoreResponse(BaseModel):
    final_score: int = Field(ge=300, le=900)
    risk_level: FraudRiskLevel
    confidence: ConfidenceLevel
    explanation: str
    agent_breakdown: AgentBreakdown
    component_weights: dict[str, float] = Field(default_factory=dict)
    component_contributions: dict[str, float] = Field(default_factory=dict)
    rbi_flags: list[str] = Field(default_factory=list)
    positive_factors: list[str] = Field(default_factory=list)
    risk_factors: list[str] = Field(default_factory=list)
    recommended_loan_limit: str
    processing_time_ms: int = Field(ge=0)
    disclaimer: str
    agent_outputs: dict[str, AgentScoreOutput | ComplianceAgentOutput]
    model_assessment: ModelAssessment | None = None
    model_weight: float = Field(default=0, ge=0, le=1)
    component_labels: dict[str, str] = Field(default_factory=dict)
    signals: list[SignalPoints] = Field(default_factory=list)
    miss_rate: float | None = Field(default=None, ge=0, le=1)
    loan: LoanFit | None = None


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=12, max_length=128)


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    work_email: str = Field(min_length=5, max_length=254)
    organization: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=12, max_length=128)
    confirm_password: str = Field(min_length=12, max_length=128)


class PasswordResetRequest(BaseModel):
    work_email: str = Field(min_length=5, max_length=254)


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)


class AuthResponse(BaseModel):
    user_id: str
    full_name: str
    work_email: str
    organization: str
    role: Literal["analyst", "admin", "owner"]
    session_token: str
    expires_in_seconds: int = Field(ge=1)
    message: str


class WhatIfRequest(BaseModel):
    base_score: int = Field(ge=300, le=900)
    income_shift: int = Field(ge=0, le=20)
    compliance_boost: int = Field(ge=0, le=20)
    debt_reduction: int = Field(ge=0, le=20)
    base_income_score: int | None = Field(default=None, ge=0, le=100)
    base_repayment_score: int | None = Field(default=None, ge=0, le=100)
    base_lifestyle_score: int | None = Field(default=None, ge=0, le=100)
    compliance_status: ComplianceStatus | None = None
    rbi_flags_count: int = Field(default=0, ge=0, le=50)


class WhatIfRecommendation(BaseModel):
    title: str
    impact: Literal["high", "medium", "low"]
    note: str


class WhatIfResponse(BaseModel):
    base_score: int = Field(ge=300, le=900)
    projected_score: int = Field(ge=300, le=900)
    score_delta: int
    projected_risk_level: FraudRiskLevel
    confidence: ConfidenceLevel
    explanation: str
    projected_breakdown: AgentBreakdown
    component_impacts: dict[str, int]
    recommendations: list[WhatIfRecommendation]
    processing_time_ms: int = Field(ge=0)
    disclaimer: str


class MarketplaceOffer(BaseModel):
    lender: str
    product_type: str
    eligible_amount_inr: int = Field(ge=20_000)
    indicative_rate_apr: float = Field(ge=7.0, le=36.0)
    tenure_months: int = Field(ge=6, le=84)
    ai_match_pct: int = Field(ge=50, le=99)
    rationale: str
    requires_additional_docs: bool = False


class MarketplaceResponse(BaseModel):
    score_used: int = Field(ge=300, le=900)
    confidence: ConfidenceLevel
    offers: list[MarketplaceOffer]
    disclaimer: str


from .parse import (  # noqa: E402
    ParsePersonaSet,
    ParsePersonasResponse,
    ParseRequest,
    ParseResponse,
    ParsedSignals,
)
