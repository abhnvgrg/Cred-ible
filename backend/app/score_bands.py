from __future__ import annotations

"""Single source of truth for the 300-900 Logic Score scale."""

SCORE_MIN = 300
SCORE_MAX = 900
SCORE_SPAN = SCORE_MAX - SCORE_MIN

LOW_RISK_MIN = 800
MEDIUM_RISK_MIN = 650

LOAN_BANDS: tuple[tuple[int, tuple[int, int]], ...] = (
    (520, (20_000, 50_000)),
    (680, (50_000, 150_000)),
    (790, (150_000, 300_000)),
    (870, (220_000, 450_000)),
)
TOP_LOAN_BAND = (300_000, 650_000)


def clamp_score(value: float) -> int:
    return max(SCORE_MIN, min(SCORE_MAX, int(round(value))))


def score_from_internal(value_0_100: float) -> int:
    bounded = max(0.0, min(100.0, value_0_100))
    return clamp_score(SCORE_MIN + (bounded * SCORE_SPAN / 100))


def internal_from_score(score: float) -> float:
    return max(0.0, min(100.0, (score - SCORE_MIN) * 100 / SCORE_SPAN))


def risk_level(score: int) -> str:
    if score >= LOW_RISK_MIN:
        return "low"
    if score >= MEDIUM_RISK_MIN:
        return "medium"
    return "high"


def loan_band(score: int) -> tuple[int, int]:
    for upper, band in LOAN_BANDS:
        if score < upper:
            return band
    return TOP_LOAN_BAND
