from __future__ import annotations

"""
Payment evidence
================
Measures rent, GST, EMI, utility and mobile behaviour directly from statement
rows and builds the scoring payload. Anything the statement does not show stays
None ("not observed") instead of being guessed from another signal.
"""

from collections.abc import Mapping
import math
import re

import pandas as pd

from ..schemas import (
    BorrowerSignalInput,
    EmploymentSignal,
    FinancialSignal,
    GSTSignal,
    MobileAppSignal,
    RentalSignal,
    UPISignal,
    UtilitySignal,
)
from .audit import BNPL_KEYWORDS, EMI_KEYWORDS, RENT_KEYWORDS, UTILITY_PROVIDER_MAP
from .base import ParsedTransaction
from .keywords import compile_keywords
from .signals import is_mobile_recharge, utility_timeliness_score

# A payment counts as late when it lands this many days after its usual date.
LATE_GRACE_DAYS = 5

_RENT_RE = compile_keywords(RENT_KEYWORDS)
_EMI_RE = compile_keywords(EMI_KEYWORDS + BNPL_KEYWORDS)
_GST_RE = compile_keywords(("gst", "gstin", "gstn"))
_CHARGE_RE = re.compile(r"charge|chrg|chg|\bfee|commission|penalty", flags=re.IGNORECASE)
_BOUNCE_RE = re.compile(r"bounce|dishono|\brtn\b|return(?!\s*filing)|insufficient", flags=re.IGNORECASE)
_UTILITY_RE = {
    category: compile_keywords(
        keyword for keyword, (kind, _) in UTILITY_PROVIDER_MAP.items() if kind == category
    )
    for category in ("electricity", "water")
}
_ANY_UTILITY_RE = compile_keywords(UTILITY_PROVIDER_MAP)


def _to_frame(transactions: list[ParsedTransaction]) -> pd.DataFrame:
    frame = pd.DataFrame(
        {
            "date": pd.to_datetime([tx.date for tx in transactions]),
            "narration": [" ".join((tx.narration or "").lower().split()) for tx in transactions],
            "debit": [int(tx.debit) for tx in transactions],
        }
    )
    frame["month"] = frame["date"].dt.to_period("M")
    return frame


def _expected_months(rows: pd.DataFrame, statement_end: pd.Timestamp) -> list[pd.Period]:
    """Months from the first payment on, skipping a final month not yet due."""
    end_month = statement_end.to_period("M")
    months = list(pd.period_range(rows["month"].min(), end_month, freq="M"))
    usual_day = float(rows["date"].dt.day.median())
    if end_month not in set(rows["month"]) and statement_end.day <= usual_day + LATE_GRACE_DAYS:
        months.pop()
    return months


def _longest_gap(months: list[pd.Period], paid: set[pd.Period]) -> int:
    longest = current = 0
    for month in months:
        current = 0 if month in paid else current + 1
        longest = max(longest, current)
    return longest


def _monthly_discipline(
    rows: pd.DataFrame, statement_end: pd.Timestamp
) -> tuple[float, int, int, int]:
    """Return (on-time ratio, late or missed count, longest gap, months expected)."""
    months = _expected_months(rows, statement_end)
    first_day = rows.groupby("month")["date"].min().dt.day
    latest_on_time_day = float(first_day.median()) + LATE_GRACE_DAYS
    on_time = int((first_day <= latest_on_time_day).sum())
    return (
        on_time / len(months),
        len(months) - on_time,
        _longest_gap(months, set(rows["month"])),
        len(months),
    )


def _rent_signal(debits: pd.DataFrame, statement_end: pd.Timestamp) -> RentalSignal | None:
    rows = debits[debits["narration"].str.contains(_RENT_RE)]
    if rows.empty:
        return None
    ratio, late, gap, expected = _monthly_discipline(rows, statement_end)
    monthly_rent = float(rows.groupby("month")["debit"].sum().median())
    return RentalSignal(
        rent_amount_inr=min(500_000.0, monthly_rent),
        on_time_payment_ratio=round(ratio, 4),
        late_payments_last_24m=min(24, late),
        tenancy_months=max(1, expected),
        longest_gap_months=min(36, gap),
    )


def _gst_signal(
    debits: pd.DataFrame, statement_end: pd.Timestamp, revenue_trend_pct: float
) -> GSTSignal | None:
    rows = debits[
        debits["narration"].str.contains(_GST_RE) & ~debits["narration"].str.contains(_CHARGE_RE)
    ]
    if rows.empty:
        return None

    months = _expected_months(rows, statement_end)
    paid_months = rows["month"].nunique()
    is_monthly = paid_months > len(months) / 2
    expected = len(months) if is_monthly else math.ceil(len(months) / 3)
    observed = min(paid_months, expected)
    return GSTSignal(
        filing_frequency="monthly" if is_monthly else "quarterly",
        filing_consistency_score=round(observed / expected, 4),
        missed_filings_last_12m=min(12, expected - observed),
        revenue_trend_pct=revenue_trend_pct,
        is_applicable=True,
    )


def _emi_on_time_ratio(debits: pd.DataFrame, statement_end: pd.Timestamp) -> float | None:
    emi_rows = debits[debits["narration"].str.contains(_EMI_RE)]
    bounced = emi_rows["narration"].str.contains(_BOUNCE_RE)
    paid = emi_rows[~bounced]
    if paid.empty:
        return 0.0 if bounced.any() else None

    months = _expected_months(paid, statement_end)
    on_time = set(paid["month"]) - set(emi_rows.loc[bounced, "month"])
    return round(len(on_time) / len(months), 4)


def _timeliness_ratio(rows: pd.DataFrame) -> float | None:
    if rows.empty:
        return None
    return round(float(rows["date"].dt.day.map(utility_timeliness_score).mean()), 4)


def _utility_signal(debits: pd.DataFrame) -> UtilitySignal:
    rows = debits[debits["narration"].str.contains(_ANY_UTILITY_RE)]
    ratios = {
        category: _timeliness_ratio(debits[debits["narration"].str.contains(pattern)])
        for category, pattern in _UTILITY_RE.items()
    }
    months_paid = int(rows["month"].nunique())
    return UtilitySignal(
        electricity_on_time_ratio=ratios["electricity"],
        water_on_time_ratio=ratios["water"],
        average_monthly_total_inr=min(200_000.0, float(rows["debit"].sum()) / max(1, months_paid)),
        payment_months_observed=min(120, months_paid),
    )


def _mobile_signal(debits: pd.DataFrame, signals: Mapping[str, int | float]) -> MobileAppSignal:
    is_recharge = [
        is_mobile_recharge(narration, amount)
        for narration, amount in zip(debits["narration"], debits["debit"], strict=True)
    ]
    rows = debits[is_recharge]
    if rows.empty:
        return MobileAppSignal()
    return MobileAppSignal(
        recharge_frequency_per_month=min(30.0, float(signals["mobile_recharge_freq"])),
        average_recharge_value_inr=float(rows["debit"].mean()),
        consistency_score=float(signals["recharge_consistency_score"]) if len(rows) > 1 else None,
    )


def build_borrower_signals(
    transactions: list[ParsedTransaction],
    signals: Mapping[str, int | float],
    *,
    borrower_name: str,
    employment_type: str,
    gst_applicable: bool,
) -> tuple[BorrowerSignalInput, list[str]]:
    frame = _to_frame(transactions)
    debits = frame[frame["debit"] > 0]
    statement_end = frame["date"].max()
    trend = float(signals["monthly_volume_trend_pct"])

    rent = _rent_signal(debits, statement_end)
    gst = _gst_signal(debits, statement_end, trend) if gst_applicable else None
    emi_ratio = _emi_on_time_ratio(debits, statement_end)
    utilities = _utility_signal(debits)

    notes: list[str] = []
    if rent is None:
        notes.append("No rent payments were found, so rent was scored as not observed.")
    if gst_applicable and gst is None:
        notes.append("No GST payments were found, so GST filing could not be verified.")
    if utilities.electricity_on_time_ratio is None and utilities.water_on_time_ratio is None:
        notes.append("No electricity or water bills were found, so they were scored as not observed.")

    history = max(1, min(60, int(signals["months_of_history"])))
    payload = BorrowerSignalInput(
        borrower_name=borrower_name,
        upi=UPISignal(
            transaction_frequency_per_month=min(2000, int(signals["upi_monthly_txn_count"])),
            average_transaction_value_inr=min(1_000_000.0, float(signals["upi_avg_txn_value"])),
            merchant_diversity_score=float(signals["merchant_diversity_score"]),
            regularity_score=float(signals["regularity_score"]),
            months_of_history=history,
            monthly_volume_trend_pct=trend,
        ),
        gst=gst,
        rent=rent,
        mobile=_mobile_signal(debits, signals),
        utilities=utilities,
        employment=EmploymentSignal(
            employment_type=employment_type,
            monthly_income_inr=min(5_000_000.0, float(signals["monthly_income_inr"])),
            income_stability_score=float(signals["income_stability_score"]),
            months_in_current_work=None,
            income_proof_type="bank_statement",
        ),
        existing_emi_on_time_ratio=emi_ratio,
        financials=FinancialSignal(
            bank_balance_avg_3m_inr=float(signals["bank_balance_avg_3m"]),
            savings_rate_pct=max(-100.0, min(100.0, float(signals["savings_rate_pct"]))),
            emi_to_income_ratio=float(signals["debt_to_income_ratio"]),
        ),
    )
    return payload, notes
