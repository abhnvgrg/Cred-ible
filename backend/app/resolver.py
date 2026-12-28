"""Builds the full assessment: score, reasons, loan size and what a person should check."""

from __future__ import annotations

import time

from .affordability import fit_loan
from .reasons import GROUP_LABELS, describe, format_inr
from .schemas import (
    AgentBreakdown,
    AgentScoreOutput,
    BorrowerSignalInput,
    CashFlowSignal,
    ComplianceAgentOutput,
    ConfidenceLevel,
    LoanFit,
    ModelAssessment,
    ScoreResponse,
    SignalPoints,
)
from .score_bands import SCORE_MIN, SCORE_SPAN, risk_level
from .scorecard import Scorecard, Scored, load_scorecard

GROUPS = ("income", "repayment", "lifestyle")
# Lenders may not use these. If one is sent anyway it is reported, and the score ignores it.
PROHIBITED = {"religion", "caste", "gender", "sex", "political_affiliation"}
FULL_STATEMENT_MONTHS = 5.5
SHORTEST_STATEMENT_MONTHS = 2.9
# A habit counts as a strength from three quarters of its points.
STRENGTH = 0.75
DISCLAIMER = (
    "Decision support, not a credit decision. The score was learned from Czech bank loans of the 1990s: "
    "it ranks borrowers, but the exact odds are untested in India."
)


class NotScorable(ValueError):
    """The statement does not hold enough to score. The message is shown to the user."""


def _confidence(flow: CashFlowSignal, scored: Scored) -> ConfidenceLevel:
    if flow.months < SHORTEST_STATEMENT_MONTHS or flow.balances_add_up is False or len(scored.missing) > 1:
        return "low"
    if flow.months < FULL_STATEMENT_MONTHS or scored.missing:
        return "medium"
    return "high"


def _checks(payload: BorrowerSignalInput, flow: CashFlowSignal) -> ComplianceAgentOutput:
    """Things for a person to look at. They never change the score."""
    flags: list[str] = []
    prohibited = sorted(PROHIBITED & {name.strip().lower() for name in payload.declared_attributes})
    if prohibited:
        flags.append(f"Remove {', '.join(prohibited)} from the input: lenders may not use it. This score ignored it.")
    if flow.balances_add_up is False:
        flags.append("The running balance does not add up, so the statement may have been edited. Ask for the original.")
    if flow.months < SHORTEST_STATEMENT_MONTHS:
        flags.append(f"Only {flow.months:.1f} months of statement. Ask for six, because short ones hide trouble.")
    return ComplianceAgentOutput(
        rbi_compliant=not prohibited,
        fraud_risk="high" if flow.balances_add_up is False else "low",
        flags=flags,
        notes="Flags ask a person to check something. They never change the score.",
    )


def _also_seen(payload: BorrowerSignalInput) -> str:
    """Payment behaviour the training loans could not test. It is shown to the lender and not scored."""
    seen: list[str] = []
    if payload.rent:
        seen.append(f"rent on time {payload.rent.on_time_payment_ratio:.0%} of the time")
    if payload.existing_emi_on_time_ratio is not None:
        seen.append(f"instalments on time {payload.existing_emi_on_time_ratio:.0%} of the time")
    if payload.gst and payload.gst.is_applicable:
        missing = payload.gst.missed_filings_last_12m
        seen.append(f"{missing} GST payments missing" if missing else "no GST payment missing")
    return f" Seen but not scored: {', '.join(seen)}." if seen else ""


def _loan_text(loan: LoanFit) -> str:
    if loan.monthly_payment_inr == 0:
        return "None yet"
    return f"{format_inr(loan.smallest_loan_inr)} - {format_inr(loan.largest_loan_inr)}"


def _explanation(name: str, card: Scorecard, scored: Scored, signals: list[SignalPoints], miss_rate: float) -> str:
    missed = max(1, round(100 * miss_rate))
    weakest = max(signals, key=lambda signal: signal.max_points - signal.points)
    lost = weakest.max_points - weakest.points
    ending = f"The most points were lost here: {weakest.reason}" if lost else "No points were lost."
    return (
        # The result page shows the first sentence by itself, so it must stand alone.
        "Everyone starts at 300 and five habits in the bank account earn up to 600 more points. "
        f"{name} earned {scored.score - SCORE_MIN} of them, which gives {scored.score} out of 900. "
        f"Of the {card.trained_on['loans']} real loans the score was learned from, about {missed} in 100 "
        f"with a score like this had missed payments. {ending}"
    )


def assess(payload: BorrowerSignalInput) -> ScoreResponse:
    started = time.perf_counter()
    flow = payload.cash_flow
    if flow is None:
        raise NotScorable("There is no statement to score. Upload a bank statement first.")
    if flow.monthly_income_inr <= 0:
        raise NotScorable("No income was found in this statement, so there is nothing to score.")

    card = load_scorecard()
    scored = card.score(flow)
    signals = [describe(earned, flow) for earned in scored.signals]
    confidence = _confidence(flow, scored)
    checks = _checks(payload, flow)
    loan = fit_loan(card, scored.score, flow)
    miss_rate = card.miss_rate(scored.score)

    outputs: dict[str, AgentScoreOutput | ComplianceAgentOutput] = {}
    weights: dict[str, float] = {}
    contributions: dict[str, float] = {}
    for group in GROUPS:
        members = [signal for signal in signals if signal.group == group]
        points = sum(signal.points for signal in members)
        most = sum(signal.max_points for signal in members)
        weights[group] = round(most / SCORE_SPAN, 4)
        contributions[group] = round(100 * points / SCORE_SPAN, 2)
        outputs[group] = AgentScoreOutput(
            score=round(100 * points / most),
            confidence=confidence,
            reasoning=" ".join(signal.reason for signal in members) + (_also_seen(payload) if group == "repayment" else ""),
            flags=[signal.reason for signal in members if signal.points < STRENGTH * signal.max_points],
        )
    outputs["compliance"] = checks

    strengths = sorted(
        (signal for signal in signals if signal.points >= STRENGTH * signal.max_points), key=lambda signal: -signal.points
    )
    weak_spots = sorted(
        (signal for signal in signals if signal.points < STRENGTH * signal.max_points),
        key=lambda signal: signal.points - signal.max_points,
    )
    return ScoreResponse(
        final_score=scored.score,
        risk_level=risk_level(scored.score),
        confidence=confidence,
        explanation=_explanation(payload.borrower_name, card, scored, signals, miss_rate),
        agent_breakdown=AgentBreakdown(
            **{group: outputs[group].score for group in GROUPS}, compliance="review" if checks.flags else "pass"
        ),
        component_weights=weights,
        component_contributions=contributions,
        component_labels=GROUP_LABELS,
        rbi_flags=checks.flags,
        positive_factors=[f"{signal.reason} ({signal.points} of {signal.max_points} points)" for signal in strengths],
        risk_factors=[f"{signal.reason} ({signal.points} of {signal.max_points} points)" for signal in weak_spots]
        or ["No weak spot in the five habits the score looks at."],
        recommended_loan_limit=_loan_text(loan),
        processing_time_ms=int((time.perf_counter() - started) * 1000),
        disclaimer=DISCLAIMER,
        agent_outputs=outputs,
        model_assessment=ModelAssessment(score=scored.score, trained_at_utc=str(card.trained_on["version"])),
        model_weight=1,
        signals=signals,
        miss_rate=round(miss_rate, 3),
        loan=loan,
    )
