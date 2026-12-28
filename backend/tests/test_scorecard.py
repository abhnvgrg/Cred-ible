from __future__ import annotations

from itertools import product

import pytest

from app.affordability import MOST_INCOME_SHARE, fit_loan, loan_for_payment
from app.reasons import format_inr
from app.resolver import NotScorable, assess
from app.score_bands import risk_level
from app.scorecard import load_scorecard
from tests.factories import HEALTHY, STRESSED, borrower, cash_flow

CARD = load_scorecard()


def test_the_points_run_from_300_to_900():
    assert sum(signal.points for signal in CARD.signals) == 600
    assert CARD.score(cash_flow(**STRESSED)).score == 300
    assert CARD.score(cash_flow()).score == 900


WORST_TO_BEST = {
    "shortfall_months": [6, 3, 1, 0],
    "comfortable_days": [step / 40 for step in range(41)],
    "lowest_balance": [step / 20 for step in range(-10, 41)],
    "steady_income": [step / 40 for step in range(41)],
    "regular_payments": [step / 100 for step in range(51)],
}


@pytest.mark.parametrize("signal", CARD.signals, ids=lambda signal: signal.key)
def test_a_better_habit_never_costs_points(signal):
    points = [CARD.score(cash_flow(**{signal.key: value})).score for value in WORST_TO_BEST[signal.key]]

    assert points == sorted(points)
    assert points[-1] - points[0] == signal.points


def test_a_higher_score_never_means_more_missed_payments():
    rates = [CARD.miss_rate(score) for score in range(300, 901, 10)]

    assert rates == sorted(rates, reverse=True)
    assert 0 < rates[-1] < 0.01 and 0.9 < rates[0] < 1


@pytest.mark.parametrize("low,income,repeat", list(product((0, 0.33, 0.9), (0.1, 0.77), (0, 0.04))))
def test_the_points_on_screen_add_up_to_the_score(low, income, repeat):
    result = assess(borrower(cash_flow(lowest_balance=low, steady_income=income, regular_payments=repeat)))

    assert 300 + sum(signal.points for signal in result.signals) == result.final_score
    assert 300 + 6 * sum(result.component_contributions.values()) == pytest.approx(result.final_score, abs=0.1)
    for group, weight in result.component_weights.items():
        shown = getattr(result.agent_breakdown, group) * weight
        assert shown == pytest.approx(result.component_contributions[group], abs=0.5)


def test_every_reason_quotes_the_statement():
    result = assess(borrower(cash_flow(lowest_balance_inr=1_240, lowest_balance=0.031, comfortable_days=0.42)))
    text = " ".join(signal.reason for signal in result.signals)

    assert "₹1,240 on 4 September 2026, 3% of a month's income" in text
    assert "₹20,000, half a month's income, on 42% of days" in text
    # The habit that cost most comes first.
    assert "(0 of 140 points)" in result.risk_factors[0]
    assert "(3 of 110 points)" in result.risk_factors[1]


def test_advice_promises_exactly_the_points_it_gives():
    flow = cash_flow(shortfall_months=1, comfortable_days=0.6, lowest_balance=0.1, steady_income=0.5, regular_payments=0.02)
    before = assess(borrower(flow))
    fixes = {
        "shortfall_months": 0, "comfortable_days": 1, "lowest_balance": 0.25, "steady_income": 1, "regular_payments": 0.1,
    }
    for signal in before.signals:
        after = assess(borrower(flow.model_copy(update={signal.key: fixes[signal.key]})))
        assert f"adds {after.final_score - before.final_score} points" in signal.improve


def test_something_the_statement_does_not_show_earns_the_average_and_lowers_confidence():
    result = assess(borrower(cash_flow(regular_payments=None)))
    hidden = next(signal for signal in result.signals if signal.key == "regular_payments")

    assert hidden.points == next(signal.average for signal in CARD.signals if signal.key == "regular_payments")
    assert "does not show this" in hidden.reason
    assert result.confidence == "medium"


@pytest.mark.parametrize("months,expected", [(6, "high"), (5.6, "high"), (4, "medium"), (2, "low")])
def test_confidence_follows_the_length_of_the_statement(months, expected):
    assert assess(borrower(cash_flow(months=months))).confidence == expected


def test_checks_for_a_person_never_change_the_score():
    clean = assess(borrower())
    flagged = assess(borrower(cash_flow(balances_add_up=False), declared_attributes={"Caste": "x", "gender": "y"}))

    assert flagged.final_score == clean.final_score == 900
    assert flagged.agent_breakdown.compliance == "review" and clean.agent_breakdown.compliance == "pass"
    assert flagged.agent_outputs["compliance"].rbi_compliant is False
    assert flagged.confidence == "low"
    assert any("caste, gender" in flag for flag in flagged.rbi_flags)
    assert any("does not add up" in flag for flag in flagged.rbi_flags)


def test_rent_and_gst_are_shown_but_not_scored():
    rent = {
        "rent_amount_inr": 9000, "on_time_payment_ratio": 0.5, "late_payments_last_24m": 3,
        "tenancy_months": 6, "longest_gap_months": 1,
    }
    result = assess(borrower(rent=rent))

    assert result.final_score == 900
    assert "Seen but not scored: rent on time 50% of the time" in result.agent_outputs["repayment"].reasoning


def test_a_statement_without_income_is_refused():
    with pytest.raises(NotScorable, match="No income"):
        assess(borrower(cash_flow(monthly_income_inr=0)))


def test_the_loan_limit_is_a_fifth_of_income_for_a_good_score():
    loan = fit_loan(CARD, 800, cash_flow())

    assert loan.monthly_payment_inr == MOST_INCOME_SHARE * HEALTHY["monthly_income_inr"]
    assert loan.largest_loan_inr == pytest.approx(loan_for_payment(8_000, 24), abs=1_000)


def test_the_loan_limit_shrinks_with_the_score_and_never_grows():
    limits = [fit_loan(CARD, score, cash_flow()).monthly_payment_inr for score in range(900, 299, -10)]

    assert limits == sorted(limits, reverse=True)
    assert limits[-1] == 0
    assert assess(borrower(cash_flow(**STRESSED))).recommended_loan_limit == "None yet"


def test_loans_already_running_count_towards_half_of_income():
    free = fit_loan(CARD, 850, cash_flow(monthly_loan_payments_inr=0))
    tight = fit_loan(CARD, 850, cash_flow(monthly_loan_payments_inr=17_000))
    full = fit_loan(CARD, 850, cash_flow(monthly_loan_payments_inr=20_000))

    assert (free.monthly_payment_inr, tight.monthly_payment_inr, full.monthly_payment_inr) == (8_000, 3_000, 0)


def test_the_requested_loan_is_judged():
    small = fit_loan(CARD, 850, cash_flow(loan_requested_inr=50_000))
    large = fit_loan(CARD, 850, cash_flow(loan_requested_inr=900_000))

    assert small.requested_fits is True and large.requested_fits is False
    assert small.requested_miss_rate < large.requested_miss_rate


@pytest.mark.parametrize("score,expected", [(900, "low"), (800, "low"), (799, "medium"), (650, "medium"), (649, "high")])
def test_risk_bands(score, expected):
    assert risk_level(score) == expected


@pytest.mark.parametrize(
    "amount,text", [(0, "₹0"), (999, "₹999"), (1000, "₹1,000"), (100_000, "₹1,00,000"), (10_000_000, "₹1,00,00,000"), (-5, "₹0")]
)
def test_amounts_are_grouped_the_indian_way(amount, text):
    assert format_inr(amount) == text
