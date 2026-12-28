"""How large a loan fits this person. The strictest of three limits counts:

  - a monthly payment of a fifth of income: above that, three times as many of the training
    loans were missed (training/report.json, loan_size)
  - the payment at which one in ten people with this score would miss, learned from the same
    loans: a bigger payment is missed more often by the same person
  - half of income for all loans together, RBI's cap for low-income households
    https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12256
"""

from __future__ import annotations

from math import log

from .schemas import CashFlowSignal, LoanFit
from .scorecard import Scorecard

MOST_INCOME_SHARE = 0.20
WORST_MISS_RATE = 0.10
RBI_INCOME_SHARE = 0.50
YEARLY_RATE = 0.18
MONTHS_SHORT, MONTHS_LONG = 12, 24
# A payment smaller than this share of income is not worth offering.
SMALLEST_SHARE = 0.02


def loan_for_payment(monthly_payment: float, months: int) -> float:
    rate = YEARLY_RATE / 12
    return monthly_payment * (1 - (1 + rate) ** -months) / rate


def payment_for_loan(amount: float, months: int) -> float:
    return amount / loan_for_payment(1, months)


def _share_at_worst_miss_rate(card: Scorecard, score: int) -> float:
    return (card.paid_odds(score) + card.loan_base - log(1 / WORST_MISS_RATE - 1)) / card.loan_per_income_share


def fit_loan(card: Scorecard, score: int, flow: CashFlowSignal) -> LoanFit:
    income = flow.monthly_income_inr
    already = flow.monthly_loan_payments_inr
    share = min(MOST_INCOME_SHARE, _share_at_worst_miss_rate(card, score))
    payment = max(0.0, min(share * income, RBI_INCOME_SHARE * income - already))
    if payment < SMALLEST_SHARE * income:
        payment = 0.0
    payment = float(int(payment // 100 * 100))

    fit = LoanFit(
        monthly_payment_inr=payment,
        smallest_loan_inr=round(loan_for_payment(payment, MONTHS_SHORT), -3),
        largest_loan_inr=round(loan_for_payment(payment, MONTHS_LONG), -3),
        existing_payments_inr=already,
        assumes=f"{YEARLY_RATE:.0%} a year over {MONTHS_SHORT} to {MONTHS_LONG} months",
    )
    if flow.loan_requested_inr and income > 0:
        wanted = payment_for_loan(flow.loan_requested_inr, MONTHS_LONG)
        fit.requested_loan_inr = flow.loan_requested_inr
        fit.requested_payment_inr = round(wanted)
        fit.requested_miss_rate = round(card.miss_rate_with_loan(score, min(0.6, wanted / income)), 3)
        fit.requested_fits = wanted <= payment
    return fit
