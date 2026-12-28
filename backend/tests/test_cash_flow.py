"""Each habit is checked on a small statement where the right answer can be worked out by hand."""

from __future__ import annotations

from datetime import date
from dataclasses import replace

import pytest

from app.cash_flow import is_shortfall, read_cash_flow
from tests.factories import Statement


def salaried(opening: int = 10_000) -> Statement:
    return Statement(opening=opening).monthly(1, "NEFT SALARY ACME LTD", into=30_000).monthly(28, "UPI/SHOP", out=24_000)


def test_income_and_balance_are_read_from_the_statement():
    flow = read_cash_flow(salaried().rows)

    assert flow.months == pytest.approx(5.95, abs=0.1)
    assert flow.monthly_income_inr == pytest.approx(30_000, rel=0.03)
    # The account is lowest on 28 June: 10,000 + 30,000 - 24,000.
    assert (flow.lowest_balance_inr, flow.lowest_balance_on) == (16_000, date(2026, 6, 28))
    assert flow.lowest_balance == pytest.approx(16_000 / flow.monthly_income_inr, abs=0.001)
    assert flow.comfortable_days == 1
    assert flow.balances_add_up is True


def test_days_without_transactions_keep_the_last_balance():
    statement = Statement(opening=0).monthly(1, "SALARY", into=30_000).monthly(16, "UPI/SHOP", out=30_000)
    statement.add("2026-11-30", "UPI/SHOP", out=0, into=1)

    # Full from the 1st to the 15th and empty from the 16th to the end of every month.
    assert read_cash_flow(statement.rows).comfortable_days == pytest.approx(6 * 15 / 183, abs=0.01)


def test_a_salary_that_lands_a_day_early_is_not_a_missing_month():
    statement = Statement(opening=5_000)
    for day in ("2026-06-01", "2026-07-01", "2026-07-31", "2026-09-01", "2026-10-01", "2026-10-30"):
        statement.add(day, "SALARY", into=30_000)
    statement.add("2026-11-29", "UPI/SHOP", out=1_000)

    assert read_cash_flow(statement.rows).steady_income == 1


def test_uneven_income_is_not_steady():
    statement = Statement(opening=5_000).add("2026-06-10", "CLIENT", into=150_000).add("2026-09-10", "CLIENT", into=20_000)
    statement.add("2026-11-30", "UPI/SHOP", out=1_000)

    assert read_cash_flow(statement.rows).steady_income == 0


def test_only_payees_paid_about_once_a_month_count_as_regular():
    statement = salaried().monthly(5, "UPI/DR/1/HOUSE RENT/SBIN", out=6_000)
    rent_only = read_cash_flow(statement.rows)
    for day in range(1, 29, 2):
        statement.monthly(day, "UPI/DR/22/VEGETABLE MARKET/SBIN", out=100)

    # Buying stock every other day is not a monthly commitment, however alike the amounts are.
    assert read_cash_flow(statement.rows).regular_payments == rent_only.regular_payments
    assert rent_only.regular_payments == pytest.approx((6_000 + 24_000) / rent_only.monthly_income_inr, abs=0.01)


def test_reference_numbers_and_month_names_do_not_split_a_payee():
    statement = salaried()
    for month, name in ((6, "JUNE"), (7, "JULY"), (8, "AUG")):
        statement.add(f"2026-{month:02d}-05", f"NEFT-{month}8812-FLAT RENT {name} 2026", out=5_000)

    without = read_cash_flow(salaried().rows).regular_payments
    assert read_cash_flow(statement.rows).regular_payments == pytest.approx(without + 5_000 / 30_000, abs=0.01)


def test_borrowed_and_returned_money_is_not_income():
    statement = salaried()
    before = read_cash_flow(statement.rows, borrower_name="Asha Rao").monthly_income_inr
    statement.add("2026-08-03", "LOAN DISBURSAL BAJAJ", into=100_000)
    statement.add("2026-08-04", "UPI REFUND SWIGGY", into=400)
    statement.add("2026-08-05", "IMPS FROM ASHA RAO HDFC", into=50_000)

    assert read_cash_flow(statement.rows, borrower_name="Asha Rao").monthly_income_inr == before


@pytest.mark.parametrize(
    "words",
    [
        "NACH RTN CHRG/BAJAJ FIN/05082026", "ECS RETURN CHGS", "ACH DEBIT RETURN CHARGES 030724", "CHQ RTN CHG INCL GST",
        "CHEQUE BOUNCE CHARGES", "I/W CHQ RETURN-INSUFFICIENT FUNDS", "MIN BAL CHGS JUN26", "AMB CHRG INCL GST",
        "NON MAINTENANCE OF AMB CHARGES", "SI FAILURE CHARGES", "EMI UNPAID CHARGE", "OVERDRAWN ACCOUNT PENALTY INTEREST",
    ],
)
def test_charges_for_running_out_of_money_are_recognised(words):
    assert is_shortfall(words)


@pytest.mark.parametrize(
    "words",
    [
        "GST RETURN FILING FEE", "INCOME TAX RETURN FILING", "AMAZON RETURN REFUND", "O/W CHQ RETURN CHARGES",
        "SMS CHARGES", "ATM WDL CHARGES", "EMI/HDFC LTD/612", "UPI/AMBIKA STORE/CHARGES", "MAB TEXTILES",
        "INTEREST ON MIN BALANCE", "RETURN GIFT SHOP", "ACH D- INDIAN CLEARING CORP-SIP",
    ],
)
def test_words_that_only_sound_alike_are_not_shortfalls(words):
    assert not is_shortfall(words)


def test_one_bounce_with_its_charge_is_one_month_of_trouble():
    statement = salaried().add("2026-08-05", "NACH RETURN BAJAJ", into=9_000)
    statement.add("2026-08-07", "NACH RTN CHRG BAJAJ", out=590)
    flow = read_cash_flow(statement.rows)

    assert (flow.shortfall_months, flow.last_shortfall_on) == (1, date(2026, 8, 7))


def test_missing_balances_are_filled_in_from_the_others():
    rows = salaried().rows
    gaps = [replace(row, balance=None) if index % 2 else row for index, row in enumerate(rows)]

    assert read_cash_flow(gaps) == read_cash_flow(rows)


def test_a_statement_without_balances_says_so_instead_of_guessing():
    flow = read_cash_flow([replace(row, balance=None) for row in salaried().rows])

    assert flow.lowest_balance is flow.comfortable_days is flow.balances_add_up is None
    assert flow.steady_income == 1


def test_an_edited_balance_is_noticed():
    rows = salaried().rows
    rows[4] = replace(rows[4], balance=rows[4].balance + 50_000)

    assert read_cash_flow(rows).balances_add_up is False


def test_habits_need_enough_months_to_show():
    one_month = Statement(opening=5_000).add("2026-06-01", "SALARY", into=30_000).add("2026-06-28", "UPI/SHOP", out=9_000)
    flow = read_cash_flow(one_month.rows)

    assert flow.steady_income is flow.regular_payments is None


def test_only_the_last_six_months_count():
    old_trouble = Statement(start="2026-01-01", opening=0).add("2026-01-02", "CHEQUE BOUNCE CHARGES", into=1)
    rows = old_trouble.rows + salaried().rows

    assert read_cash_flow(rows).shortfall_months == 0


def test_money_parked_for_a_week_does_not_look_like_a_better_borrower():
    from app.scorecard import load_scorecard

    honest = salaried(opening=1_000)
    before = load_scorecard().score(read_cash_flow(honest.rows)).score
    after = load_scorecard().score(read_cash_flow(honest.add("2026-11-24", "TRANSFER", into=60_000).rows)).score

    assert after <= before
