from __future__ import annotations

from collections.abc import Mapping
from math import isfinite

from fastapi import APIRouter

from ..schemas.simulate import (
    AgentDeltas,
    ScoreSimulationRequest,
    ScoreSimulationResponse,
)
from ..score_bands import clamp_score

router = APIRouter(prefix="/score", tags=["score-simulation"])

# Score points gained or lost per unit of each signal.
FEATURE_COEFFICIENTS: dict[str, float] = {
    "utility_bill_ontime_pct": 0.45,
    "savings_rate_pct": 0.38,
    "upi_monthly_txn_count": 1.2,
    "months_of_history": 3.5,
    "debt_to_income_ratio": -85.0,
    "gst_compliance_score": 42.0,
}

FEATURE_TO_AGENT_WEIGHTS: dict[str, dict[str, float]] = {
    "utility_bill_ontime_pct": {"repayment_agent": 0.7, "lifestyle_agent": 0.2, "compliance_agent": 0.1},
    "savings_rate_pct": {"lifestyle_agent": 0.5, "income_agent": 0.3, "repayment_agent": 0.2},
    "upi_monthly_txn_count": {"lifestyle_agent": 0.6, "income_agent": 0.4},
    "months_of_history": {"income_agent": 0.5, "compliance_agent": 0.5},
    "debt_to_income_ratio": {"repayment_agent": 1.0},
    "gst_compliance_score": {"compliance_agent": 1.0},
}


def _safe_float(value: float) -> float:
    if isfinite(value):
        return float(value)
    return 0.0


def _delta_breakdown(
    current: Mapping[str, float],
    projected: Mapping[str, float],
    coefficients: Mapping[str, float],
) -> dict[str, float]:
    delta_by_feature: dict[str, float] = {}
    for feature, coefficient in coefficients.items():
        current_value = _safe_float(current.get(feature, 0.0))
        projected_value = _safe_float(projected.get(feature, 0.0))
        delta_by_feature[feature] = (projected_value - current_value) * coefficient
    return delta_by_feature


def _agent_deltas(delta_by_feature: Mapping[str, float]) -> AgentDeltas:
    buckets = {
        "income_agent": 0.0,
        "repayment_agent": 0.0,
        "lifestyle_agent": 0.0,
        "compliance_agent": 0.0,
    }
    for feature, feature_delta in delta_by_feature.items():
        for agent, weight in FEATURE_TO_AGENT_WEIGHTS.get(feature, {}).items():
            buckets[agent] += feature_delta * weight

    return AgentDeltas(
        income_agent=int(round(buckets["income_agent"])),
        repayment_agent=int(round(buckets["repayment_agent"])),
        lifestyle_agent=int(round(buckets["lifestyle_agent"])),
        compliance_agent=int(round(buckets["compliance_agent"])),
    )


def _confidence(delta_by_feature: Mapping[str, float]) -> float:
    changed_features = sum(1 for value in delta_by_feature.values() if abs(value) > 0.01)
    change_bonus = min(0.12, changed_features * 0.02)
    return round(0.78 + change_bonus, 2)


@router.post("/simulate", response_model=ScoreSimulationResponse)
async def simulate_score(payload: ScoreSimulationRequest) -> ScoreSimulationResponse:
    current_signals = payload.current_signals.model_dump()
    projected_signals = payload.projected_signals.model_dump()

    baseline_score = payload.baseline_score if payload.baseline_score is not None else 300

    feature_deltas = _delta_breakdown(current_signals, projected_signals, FEATURE_COEFFICIENTS)
    raw_delta = sum(feature_deltas.values())
    projected_score = clamp_score(float(baseline_score) + raw_delta)
    delta = projected_score - baseline_score

    positive_impacts = {key: value for key, value in feature_deltas.items() if value > 0}
    if positive_impacts:
        top_improvement = max(positive_impacts.items(), key=lambda item: item[1])[0]
    else:
        top_improvement = "utility_bill_ontime_pct"

    explanation = (
        f"{top_improvement} contributed the most to your projected score movement. "
        "Simulation uses calibrated signal coefficients and applies weighted feature deltas."
    )

    return ScoreSimulationResponse(
        baseline_score=baseline_score,
        projected_score=projected_score,
        delta=delta,
        top_improvement=top_improvement,
        explanation=explanation,
        agent_deltas=_agent_deltas(feature_deltas),
        confidence=_confidence(feature_deltas),
    )
