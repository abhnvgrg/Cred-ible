"""Five facts about how a bank account is run, read from its transactions.

Training and live scoring both call read_cash_flow(), so a borrower is measured in
exactly the same way as the loans the scorecard learned from. Amounts are compared
with the person's own monthly income, never with a fixed sum, because the training
loans are in Czech crowns and the app's statements are in rupees.
"""

from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
import re
from statistics import fmean, median, pstdev

from .parsers.base import ParsedTransaction
from .parsers.keywords import compile_keywords
from .parsers.signals import is_internal_transfer
from .schemas import CashFlowSignal

WINDOW_MONTHS = 6
DAYS_PER_MONTH = 365.25 / 12
# A comfortable balance: half of what comes in during a month.
CUSHION_MONTHS = 0.5
# A regular payment goes to the same payee about once a month, in at least three months.
REPEATS_NEEDED = 3
ABOUT_MONTHLY = 1.5
# Three calendar months can be as short as 89 days.
MONTHS_TO_SEE_REPEATS = 2.9
BALANCE_TOLERANCE = 2

_NOT_INCOME = re.compile(
    r"refund|revers|\brev\b|\brvsl|\brtn\b|return|disburs|loan (?:credit|amount|amt)", re.IGNORECASE
)
_MONTHS = r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b"
_NOT_A_NAME = re.compile(rf"\w*\d\w*|{_MONTHS}|[^a-z ]", re.IGNORECASE)
_CASH = re.compile(r"\batm\b|\batw\b|\bnwd\b|\beaw\b|cash w|cash-w|self chq|withdrawal in cash", re.IGNORECASE)
_LOANS = compile_keywords(("emi", "loan", "bajaj fin", "lazypay", "zestmoney", "simpl", "postpe"))

# Charges for running out of money: a bounced payment, a low-balance charge or overdraft interest.
_BOUNCED = re.compile(
    r"bounce|dishono|insuf|"
    r"(?:chq|cheque|ecs|nach|\bach\b|\bachd|\bemi\b|mandate|\bsi\b|auto ?pay).{0,40}(?:\brtn|return|fail|unpaid)|"
    r"(?:\brtn|return).{0,25}(?:chg|charge|chrg|\bfee)",
    re.IGNORECASE,
)
_MINIMUM = r"(?:min(?:imum)?\.?\s*(?:avg|average)?\s*bal|\bamb\b|\bmab\b|\bqab\b|non.?maint)"
_CHARGE = r"(?:chg|charge|chrg|penal|\bfee)"
_LOW_BALANCE = re.compile(
    rf"{_MINIMUM}.{{0,30}}{_CHARGE}|{_CHARGE}.{{0,30}}{_MINIMUM}|overdrawn.{{0,30}}(?:{_CHARGE}|interest)", re.IGNORECASE
)
# Someone else's cheque that bounced after being paid in, and tax paperwork that only sounds alike.
_NOT_A_SHORTFALL = re.compile(
    r"\bo/?w\b|outward|\bgst.{0,12}(?:return|filing)|tax return|return filing|\bitr\b", re.IGNORECASE
)


def is_shortfall(narration: str) -> bool:
    """True when the bank charged or refused something because the money was not there."""
    if _NOT_A_SHORTFALL.search(narration):
        return False
    return bool(_BOUNCED.search(narration) or _LOW_BALANCE.search(narration))


def _months_before(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 - months
    year, month = index // 12, index % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def _fill_balances(rows: list[ParsedTransaction]) -> tuple[list[float], bool] | None:
    """Return every row's balance and whether the printed ones add up. None when none are printed."""
    known = next((index for index, row in enumerate(rows) if row.balance is not None), None)
    if known is None:
        return None
    balance = float(rows[known].balance)
    for row in reversed(rows[1 : known + 1]):
        balance += row.debit - row.credit
    balances = [balance]
    checked = broken = 0
    for row in rows[1:]:
        expected = balances[-1] + row.credit - row.debit
        if row.balance is None:
            balances.append(expected)
            continue
        checked += 1
        broken += abs(expected - row.balance) > BALANCE_TOLERANCE
        balances.append(float(row.balance))
    return balances, broken <= 0.05 * checked


def _daily_balances(
    rows: list[ParsedTransaction], balances: list[float], start: date, end: date
) -> dict[date, float]:
    """End-of-day balance for every day from start to end, carried over quiet days."""
    closing = {row.date.date(): balance for row, balance in zip(rows, balances, strict=True)}
    earlier = [day for day in closing if day < start]
    balance = closing[max(earlier)] if earlier else balances[0] - rows[0].credit + rows[0].debit
    daily: dict[date, float] = {}
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        balance = closing.get(day, balance)
        daily[day] = balance
    return daily


def _steadiness(income: list[tuple[date, int]], start: date, end: date) -> float | None:
    """1 when every month brings the same income, 0 when it swings by its own size.

    Months are cut on the 1st, 11th and 21st and the steadiest cut is kept. Otherwise a
    salary that lands a day early would look like one double month and one without pay.
    """
    best: float | None = None
    for cut in (1, 11, 21):
        first = date(start.year, start.month, cut)
        totals: list[int] = []
        while first <= end:
            following = _months_before(first, -1)
            if first >= start and following - timedelta(days=1) <= end:
                totals.append(sum(amount for day, amount in income if first <= day < following))
            first = following
        if len(totals) >= 2 and sum(totals) > 0:
            best = max(best or 0.0, 1.0 - pstdev(totals) / fmean(totals))
    return best


def _payee(narration: str) -> str:
    """The words that stay the same from month to month: no reference numbers and no month names."""
    return " ".join(_NOT_A_NAME.sub(" ", narration.lower()).split())


def _regular_payments(debits: list[ParsedTransaction]) -> float:
    """Money per month that goes to payees who are paid about once a month, such as rent, bills or instalments."""
    paid: dict[str, dict[tuple[int, int], list[int]]] = defaultdict(lambda: defaultdict(list))
    for row in debits:
        paid[_payee(row.narration)][row.date.year, row.date.month].append(row.debit)
    total = 0.0
    for months in paid.values():
        payments = sum(len(amounts) for amounts in months.values())
        if len(months) >= REPEATS_NEEDED and payments <= ABOUT_MONTHLY * len(months):
            total += median(sum(amounts) for amounts in months.values())
    return total


def read_cash_flow(
    transactions: Iterable[ParsedTransaction],
    *,
    borrower_name: str = "",
    loan_requested_inr: float | None = None,
) -> CashFlowSignal:
    """Measure the last six months of a statement. Transactions must be oldest first."""
    rows = list(transactions)
    if not rows:
        raise ValueError("The statement has no transactions.")

    end = rows[-1].date.date()
    start = max(rows[0].date.date(), _months_before(end, WINDOW_MONTHS) + timedelta(days=1))
    window = [row for row in rows if row.date.date() >= start]
    months = ((end - start).days + 1) / DAYS_PER_MONTH

    income = [
        (row.date.date(), row.credit)
        for row in window
        if row.credit > 0
        and not _NOT_INCOME.search(row.narration)
        and not is_internal_transfer(row.narration, borrower_name)
    ]
    debits = [
        row
        for row in window
        if row.debit > 0
        and not _CASH.search(row.narration)
        and not is_shortfall(row.narration)
        and not is_internal_transfer(row.narration, borrower_name)
    ]
    monthly_income = sum(amount for _, amount in income) / months
    loan_payments = sum(row.debit for row in debits if _LOANS.search(row.narration)) / months
    shortfalls = [row.date.date() for row in window if is_shortfall(row.narration)]

    filled = _fill_balances(rows)
    lowest_day: date | None = None
    lowest: float | None = None
    comfortable: float | None = None
    if filled is not None:
        daily = _daily_balances(rows, filled[0], start, end)
        lowest_day = min(daily, key=daily.__getitem__)
        lowest = daily[lowest_day]
        enough = CUSHION_MONTHS * monthly_income
        comfortable = sum(balance >= enough for balance in daily.values()) / len(daily)

    has_income = monthly_income > 0
    return CashFlowSignal(
        months=round(min(float(WINDOW_MONTHS), months), 2),
        monthly_income_inr=round(monthly_income, 2),
        monthly_spend_inr=round(sum(row.debit for row in window) / months, 2),
        monthly_loan_payments_inr=round(loan_payments, 2),
        lowest_balance_inr=lowest,
        lowest_balance_on=lowest_day,
        lowest_balance=round(lowest / monthly_income, 4) if has_income and lowest is not None else None,
        comfortable_days=round(comfortable, 4) if has_income and comfortable is not None else None,
        steady_income=_rounded(_steadiness(income, start, end)),
        regular_payments=(
            round(_regular_payments(debits) / monthly_income, 4)
            if has_income and months >= MONTHS_TO_SEE_REPEATS
            else None
        ),
        shortfall_months=len({(day.year, day.month) for day in shortfalls}),
        last_shortfall_on=max(shortfalls, default=None),
        balances_add_up=filled[1] if filled is not None else None,
        loan_requested_inr=loan_requested_inr or None,
    )


def _rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 4)
