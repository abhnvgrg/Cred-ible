from __future__ import annotations

import time
from typing import Any

from . import storage

from .schemas import (
    AgentBreakdown,
    ConfidenceLevel,
    MarketplaceOffer,
    MarketplaceResponse,
    WhatIfRecommendation,
    WhatIfRequest,
    WhatIfResponse,
)
from .score_bands import clamp_score, internal_from_score, loan_band, risk_level
from .scorecard import load_scorecard

WHAT_IF_DISCLAIMER = "This score is indicative and not a guarantee of creditworthiness."
MARKETPLACE_DISCLAIMER = (
    "Lenders and offers shown are illustrative samples matched to the score band. "
    "They are not live products and do not constitute sanctioned credit."
)


def _primary_workspace(user: dict) -> tuple[str, str]:
    memberships = user.get("organizations") or []
    if not memberships:
        return "", "analyst"

    primary = memberships[0]
    return primary.get("name", ""), primary.get("role", "analyst")


# What each slider improves, and what that means for the borrower.
SLIDERS = {
    "income": ("income_shift", "Steadier income", "Bring in a similar amount every month. Swings cost points even when the average is high."),
    "repayment": ("compliance_boost", "No failed payments", "A single bounced payment or low-balance charge in six months costs more than any other habit."),
    "lifestyle": ("debt_reduction", "A bigger cushion", "Keep half a month's income in the account and never let it run close to empty."),
}


def _impact(points: int) -> str:
    if points >= 30:
        return "high"
    return "medium" if points >= 10 else "low"


def run_what_if_simulation(payload: WhatIfRequest) -> WhatIfResponse:
    """Each slider adds its number to one habit group's score out of 100.

    The points follow from the scorecard, so this can never disagree with the score itself.
    """
    started = time.perf_counter()
    most = {group: 0 for group in SLIDERS}
    for signal in load_scorecard().signals:
        most[signal.group] += signal.points

    given = {group: getattr(payload, f"base_{group}_score") for group in SLIDERS}
    average = round(internal_from_score(payload.base_score))
    base = {group: average if score is None else score for group, score in given.items()}
    projected = {
        group: min(100, base[group] + getattr(payload, slider)) for group, (slider, _, _) in SLIDERS.items()
    }
    gains = {group: round(most[group] * (projected[group] - base[group]) / 100) for group in SLIDERS}
    projected_score = clamp_score(payload.base_score + sum(gains.values()))
    delta = projected_score - payload.base_score

    best = max(gains, key=gains.__getitem__)
    explanation = (
        f"These changes take the score from {payload.base_score} to {projected_score}. "
        f"The biggest part, {gains[best]} points, comes from: {SLIDERS[best][1].lower()}."
        if delta
        else "Move a slider to see what it would do to the score."
    )
    return WhatIfResponse(
        base_score=payload.base_score,
        projected_score=projected_score,
        score_delta=delta,
        projected_risk_level=risk_level(projected_score),
        confidence="medium" if None in given.values() else "high",
        explanation=explanation,
        projected_breakdown=AgentBreakdown(**projected, compliance=payload.compliance_status or "pass"),
        component_impacts={group: projected[group] - base[group] for group in SLIDERS},
        recommendations=[
            WhatIfRecommendation(title=title, impact=_impact(gains[group]), note=note)
            for group, (_, title, note) in SLIDERS.items()
        ],
        processing_time_ms=int((time.perf_counter() - started) * 1000),
        disclaimer=WHAT_IF_DISCLAIMER,
    )


def _risk_rate_adjustment(score: int) -> float:
    if score >= 825:
        return -1.6
    if score >= 760:
        return -0.8
    if score >= 680:
        return 0.0
    if score >= 605:
        return 1.4
    return 2.8


def _match(score: int, base: int, index: int) -> int:
    adjusted = base + round((score - 735) / 24) - index
    return max(55, min(99, adjusted))


def get_marketplace_offers(score: int, user: storage.User | dict[str, Any] | None = None) -> MarketplaceResponse:
    normalized_score = clamp_score(score)
    rate_shift = _risk_rate_adjustment(normalized_score)

    if user is None:
        organization_name, role = "Guest Workspace", "analyst"
    else:
        user_dict = user.__dict__ if isinstance(user, storage.User) else user
        organization_name, role = _primary_workspace(user_dict)

    base_offers = [
        {
            "lender": "SwiftBank",
            "min_score": 620,
            "product_type": "Working capital",
            "eligible_amount_inr": 500_000,
            "indicative_rate_apr": 10.5,
            "tenure_months": 24,
            "ai_match_pct": 96,
            "rationale": "Strong transaction regularity and repayment confidence.",
            "requires_additional_docs": False,
        },
        {
            "lender": "Apex Capital",
            "min_score": 720,
            "product_type": "Business expansion",
            "eligible_amount_inr": 1_250_000,
            "indicative_rate_apr": 11.2,
            "tenure_months": 36,
            "ai_match_pct": 86,
            "rationale": "Balanced income and compliance profile suitable for growth lending.",
            "requires_additional_docs": True,
        },
        {
            "lender": "NeoLend",
            "min_score": 560,
            "product_type": "Personal loan",
            "eligible_amount_inr": 375_000,
            "indicative_rate_apr": 9.9,
            "tenure_months": 18,
            "ai_match_pct": 82,
            "rationale": "Good lifestyle and payment discipline with moderate risk exposure.",
            "requires_additional_docs": False,
        },
    ]

    offers = []
    amount_cap = loan_band(normalized_score)[1]
    for idx, offer in enumerate(base_offers):
        if normalized_score < offer["min_score"]:
            continue
        scaled_amount = int(round(offer["eligible_amount_inr"] * (0.72 + (normalized_score / 1000))))
        marketplace_offer = MarketplaceOffer(
            lender=offer["lender"],
            product_type=offer["product_type"],
            eligible_amount_inr=min(amount_cap, max(20_000, scaled_amount)),
            indicative_rate_apr=round(
                max(7.0, min(36.0, offer["indicative_rate_apr"] + rate_shift)),
                2,
            ),
            tenure_months=offer["tenure_months"],
            ai_match_pct=_match(normalized_score, offer["ai_match_pct"], idx),
            rationale=offer["rationale"],
            requires_additional_docs=offer["requires_additional_docs"],
            organization=organization_name,
            role=role,
        )
        offers.append(marketplace_offer)

    offers.sort(key=lambda item: item.ai_match_pct, reverse=True)

    confidence: ConfidenceLevel = "high" if normalized_score >= 735 else "medium" if normalized_score >= 605 else "low"

    return MarketplaceResponse(
        score_used=normalized_score,
        confidence=confidence,
        offers=offers,
        disclaimer=MARKETPLACE_DISCLAIMER,
    )
