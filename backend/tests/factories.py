from __future__ import annotations

from datetime import date, datetime
from typing import Any

from app.parsers.base import ParsedTransaction
from app.schemas import BorrowerSignalInput, CashFlowSignal

HEALTHY = {
    "months": 6.0,
    "monthly_income_inr": 40_000.0,
    "monthly_spend_inr": 36_000.0,
    "lowest_balance_inr": 40_000.0,
    "lowest_balance_on": date(2026, 9, 4),
    "lowest_balance": 1.0,
    "comfortable_days": 1.0,
    "steady_income": 1.0,
    "regular_payments": 0.25,
    "shortfall_months": 0,
    "balances_add_up": True,
}
STRESSED = {
    **HEALTHY,
    "lowest_balance_inr": 0.0,
    "lowest_balance": 0.0,
    "comfortable_days": 0.1,
    "steady_income": 0.0,
    "regular_payments": 0.0,
    "shortfall_months": 3,
    "last_shortfall_on": date(2026, 11, 5),
}


def cash_flow(**overrides: Any) -> CashFlowSignal:
    return CashFlowSignal(**{**HEALTHY, **overrides})


def borrower(flow: CashFlowSignal | None = None, **overrides: Any) -> BorrowerSignalInput:
    """A borrower as the statement parser returns one. Only cash_flow is scored."""
    return BorrowerSignalInput(
        **{
            "borrower_name": "Asha Rao",
            "upi": {
                "transaction_frequency_per_month": 40,
                "average_transaction_value_inr": 600,
                "merchant_diversity_score": 0.5,
                "regularity_score": 0.8,
                "months_of_history": 6,
                "monthly_volume_trend_pct": 0,
            },
            "mobile": {},
            "utilities": {"average_monthly_total_inr": 900, "payment_months_observed": 6},
            "employment": {
                "employment_type": "freelance",
                "monthly_income_inr": 40_000,
                "income_stability_score": 0.8,
                "income_proof_type": "bank_statement",
            },
            "cash_flow": flow or cash_flow(),
            **overrides,
        }
    )


class Statement:
    """A bank statement written one line at a time, in any order, with the balance worked out."""

    def __init__(self, start: str = "2026-06-01", opening: int = 0) -> None:
        self.start = date.fromisoformat(start)
        self.opening = opening
        self.lines: list[tuple[date, str, int, int]] = []

    def add(self, day: str | date, words: str, *, out: int = 0, into: int = 0) -> Statement:
        self.lines.append((date.fromisoformat(day) if isinstance(day, str) else day, words, out, into))
        return self

    def monthly(self, day: int, words: str, *, out: int = 0, into: int = 0, months: int = 6) -> Statement:
        for offset in range(self.start.month - 1, self.start.month - 1 + months):
            self.add(date(self.start.year + offset // 12, offset % 12 + 1, day), words, out=out, into=into)
        return self

    @property
    def rows(self) -> list[ParsedTransaction]:
        balance, rows = self.opening, []
        for day, words, out, into in sorted(self.lines, key=lambda line: line[0]):
            balance += into - out
            rows.append(ParsedTransaction(datetime(day.year, day.month, day.day), words, out, into, balance))
        return rows
