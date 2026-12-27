from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.parsers import parse_statement_file
from app.parsers.base import ParsedTransaction, _rows_from_pdf_text
from app.parsers.evidence import build_borrower_signals
from app.parsers.signals import derive_signals
from app.routes.parse import PERSONA_SIGNAL_SETS

HEADER = "Date,Description,Debit,Credit,Balance\n"


def parse(csv_text: str):
    return parse_statement_file("statement.csv", csv_text.encode("utf-8"), "Asha Rao")


def tx(date: str, narration: str, debit: int = 0, credit: int = 0) -> ParsedTransaction:
    return ParsedTransaction(datetime.fromisoformat(date), narration, debit, credit, None)


def borrower_signals(transactions, gst_applicable: bool = False):
    derived = derive_signals(transactions, borrower_name="Asha Rao")
    return build_borrower_signals(
        transactions,
        derived.signals,
        borrower_name="Asha Rao",
        employment_type="self_employed",
        gst_applicable=gst_applicable,
    )


def test_account_details_above_the_header_are_skipped():
    result = parse(
        "Account Name:,Asha Rao\nStatement Date,01/02/2026\n\n"
        + HEADER
        + "01/01/2026,UPI/A,,1000,1000\n02/01/2026,UPI/B,100,,900\n"
    )

    assert [(t.debit, t.credit) for t in result.transactions] == [(0, 1000), (100, 0)]


def test_reference_numbers_in_the_description_are_not_read_as_credits():
    result = parse(
        "Date,Description,Amount,Type,Balance\n"
        "01/01/2026,UPI/12345/X,1000,CR,1000\n"
        "02/01/2026,UPI/777/B,100,DR,900\n"
    )

    assert [(t.debit, t.credit) for t in result.transactions] == [(0, 1000), (100, 0)]


def test_a_single_blank_balance_does_not_reject_the_statement():
    result = parse(
        HEADER
        + "01/01/2026,UPI/A,,1000,1000\n02/01/2026,UPI/B,100,,\n03/01/2026,UPI/C,100,,800\n"
    )

    assert len(result.transactions) == 3
    assert result.data_quality_audit.parallel_balance_tracks is False


def _consistent_rows() -> list[str]:
    start, balance, rows = datetime(2026, 1, 1), 0, []
    for index in range(120):
        balance += 100
        rows.append(f"{start + timedelta(days=index // 6):%d/%m/%Y},UPI/A,,100,{balance}")
    return rows


@pytest.mark.parametrize("newest_first", [False, True])
def test_a_consistent_statement_is_not_flagged_as_tampered(newest_first):
    rows = _consistent_rows()
    if newest_first:
        rows.reverse()

    audit = parse(HEADER + "\n".join(rows)).data_quality_audit

    assert audit.parallel_balance_tracks is False


def test_a_tampered_statement_is_still_flagged():
    rows = [
        row if index % 3 else row.rsplit(",", 1)[0] + ",999999"
        for index, row in enumerate(_consistent_rows())
    ]

    assert parse(HEADER + "\n".join(rows)).data_quality_audit.parallel_balance_tracks is True


def test_demo_personas_have_consistent_balances():
    for persona in PERSONA_SIGNAL_SETS.personas:
        assert persona.response.data_quality_audit.parallel_balance_tracks is False


def test_lookalike_words_are_not_mistaken_for_payments():
    result = parse(
        HEADER
        + "01/01/2026,SALARY,,50000,50000\n"
        + "02/01/2026,TORRENT POWER,900,,49100\n"
        + "03/01/2026,SERVICE CHEMIST,100,,49000\n"
    )

    assert result.data_quality_audit.rent_payments_found is False
    assert result.data_quality_audit.repayment.emis_found is False
    assert result.parsed_signals["mobile_recharge_freq"] == 0


def test_text_statements_tell_debits_from_credits_by_the_balance():
    rows = _rows_from_pdf_text(
        "01/01/2026 UPI/412345/SHOP 500.00 19,500.00\n"
        "02/01/2026 NEFT 412345678 700.00 18,800.00"
    )

    assert (rows[0]["debit"], rows[0]["credit"]) == (0, 500)
    assert (rows[1]["debit"], rows[1]["credit"]) == (700, 0)


def test_rent_discipline_is_measured_from_rent_payments():
    transactions = [tx(f"2026-0{month}-01", "SALARY", credit=50000) for month in range(1, 7)]
    transactions += [tx(f"2026-0{month}-05", "HOUSE RENT", debit=9000) for month in (1, 2, 3)]
    transactions += [tx("2026-05-20", "HOUSE RENT", debit=9000)]
    transactions += [tx("2026-06-28", "UPI/SHOP", debit=100)]

    rent = borrower_signals(transactions)[0].rent

    # Paid on time in 3 of 6 months; April and June missed, May 15 days late.
    assert rent.rent_amount_inr == 9000
    assert rent.on_time_payment_ratio == 0.5
    assert rent.late_payments_last_24m == 3
    assert rent.longest_gap_months == 1


def test_a_payment_not_yet_due_in_the_last_month_is_not_missed():
    transactions = [tx(f"2026-0{month}-10", "HOUSE RENT", debit=9000) for month in (1, 2, 3)]
    transactions += [tx("2026-04-04", "SALARY", credit=50000)]

    assert borrower_signals(transactions)[0].rent.on_time_payment_ratio == 1


def test_gst_filing_is_measured_and_bank_charges_are_ignored():
    transactions = [tx(f"2026-0{month}-01", "SALE", credit=50000) for month in range(1, 7)]
    transactions += [tx(f"2026-0{month}-18", "GST PAYMENT", debit=3000) for month in (1, 2, 3, 5, 6)]
    charges = [tx(f"2026-0{month}-19", "SMS CHARGES INCL GST", debit=18) for month in range(1, 7)]

    gst = borrower_signals(transactions + charges, gst_applicable=True)[0].gst
    only_charges, notes = borrower_signals(
        [t for t in transactions if "GST" not in t.narration] + charges, gst_applicable=True
    )

    assert gst.filing_frequency == "monthly"
    assert gst.missed_filings_last_12m == 1
    assert only_charges.gst is None
    assert any("GST" in note for note in notes)


def test_a_bounced_emi_lowers_the_emi_ratio():
    transactions = [tx(f"2026-0{month}-05", "EMI/LOAN", debit=5000) for month in range(1, 5)]
    transactions += [tx("2026-02-06", "EMI BOUNCE CHARGES", debit=500)]

    assert borrower_signals(transactions)[0].existing_emi_on_time_ratio == 0.75


def test_signals_a_statement_cannot_show_are_left_empty():
    payload, notes = borrower_signals(
        [tx(f"2026-0{month}-01", "UPI/SALE", credit=30000) for month in range(1, 7)]
    )

    assert payload.rent is None
    assert payload.existing_emi_on_time_ratio is None
    assert payload.utilities.electricity_on_time_ratio is None
    assert payload.mobile.risky_app_usage_score is None
    assert payload.employment.months_in_current_work is None
    assert any("rent" in note for note in notes)
