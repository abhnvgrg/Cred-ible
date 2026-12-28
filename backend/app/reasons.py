"""Turns the points into sentences a borrower can check against their own statement."""

from __future__ import annotations

from datetime import date

from .cash_flow import CUSHION_MONTHS
from .schemas import CashFlowSignal, SignalPoints
from .scorecard import Earned

GROUP_LABELS = {"income": "Steady income", "repayment": "Paying on time", "lifestyle": "Safety cushion"}
LABELS = {
    "shortfall_months": "Never runs out of money",
    "comfortable_days": "Comfortable days",
    "lowest_balance": "Lowest balance",
    "steady_income": "Steady income",
    "regular_payments": "Regular payments",
}
# Below this there is nothing worth advising.
WORTH_A_TIP = 10


def format_inr(value: float) -> str:
    """₹1,24,000: the last three digits, then groups of two."""
    digits = str(max(0, round(value)))
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return "₹" + ",".join([*groups, tail])


def _on(day: date | None) -> str:
    return f" on {day.day} {day:%B %Y}" if day else ""


def _period(flow: CashFlowSignal) -> str:
    months = round(flow.months)
    return f"the last {months} months" if months > 1 else "the last month"


def _reason(key: str, value: float, flow: CashFlowSignal) -> str:
    half = format_inr(CUSHION_MONTHS * flow.monthly_income_inr)
    if key == "shortfall_months":
        if value == 0:
            return f"No payment bounced and no low-balance charge appeared in {_period(flow)}."
        months = "one month" if value == 1 else f"{value:.0f} months"
        return (
            f"Money ran out in {months}, most recently{_on(flow.last_shortfall_on)}: "
            "a payment bounced or the bank charged for a low balance."
        )
    if key == "comfortable_days":
        days = "every day" if value == 1 else "on no day" if value == 0 else f"on {value:.0%} of days"
        return f"The account held at least {half}, half a month's income, {days}."
    if key == "lowest_balance":
        lowest = flow.lowest_balance_inr or 0
        if lowest < 0:
            return f"The account went {format_inr(-lowest)} below zero{_on(flow.lowest_balance_on)}."
        share = f"{value:.0%}" if value >= 0.01 else "less than 1%"
        return f"The lowest balance was {format_inr(lowest)}{_on(flow.lowest_balance_on)}, {share} of a month's income."
    if key == "steady_income":
        swing = f"{1 - value:.0%}"
        if value >= 0.8:
            return f"Income is steady: a typical month is within {swing} of the average."
        return f"Income changes a lot: a typical month is {swing} above or below the average."
    if value == 0:
        return "Nobody is paid about once a month, such as a landlord, a bill or an instalment."
    return f"{value:.0%} of income goes to payees who are paid about once a month, such as rent, bills or instalments."


def _tip(earned: Earned, flow: CashFlowSignal) -> str | None:
    if earned.value is None or earned.lost < WORTH_A_TIP:
        return None
    key, signal, income = earned.signal.key, earned.signal, flow.monthly_income_inr
    if key == "shortfall_months":
        return f"Six months without a bounced payment or low-balance charge adds {earned.lost} points."
    if key == "comfortable_days":
        return f"Keeping {format_inr(CUSHION_MONTHS * income)} in the account every day adds {earned.lost} points."
    if key == "lowest_balance":
        goal = next(share for share in (0.25, 0.5, 1.0) if share > earned.value + 0.05 or share == 1.0)
        gain = round(signal.points * signal.share(goal)) - earned.points
        return f"Never dropping below {format_inr(goal * income)} adds {gain} points."
    if key == "steady_income":
        return f"The same income every month adds {earned.lost} points."
    return f"Paying rent, a bill or an instalment from this account every month adds {earned.lost} points."


def describe(earned: Earned, flow: CashFlowSignal) -> SignalPoints:
    signal = earned.signal
    reason = (
        "The statement does not show this, so it earns what the average borrower earned."
        if earned.value is None
        else _reason(signal.key, earned.value, flow)
    )
    return SignalPoints(
        key=signal.key,
        group=signal.group,
        label=LABELS[signal.key],
        value=earned.value,
        points=earned.points,
        max_points=signal.points,
        reason=reason,
        improve=_tip(earned, flow),
    )
