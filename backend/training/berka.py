"""Reads the PKDD'99 Czech bank data and measures every borrower with the app's own read_cash_flow().

    python -m training.berka path/to/folder    # writes loans.csv and variants.csv

The folder needs trans.asc, loan.asc, disp.asc and client.asc. The data was released for
research, with no names or account numbers that point at a person. training/README.md says where to get it.
"""

from __future__ import annotations

from collections import defaultdict
import csv
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
import sys

from app.cash_flow import _months_before, read_cash_flow
from app.parsers.base import ParsedTransaction

LOANS_CSV = Path(__file__).with_name("loans.csv")
VARIANTS_CSV = Path(__file__).with_name("variants.csv")
SIGNALS = ("lowest_balance", "comfortable_days", "steady_income", "regular_payments", "shortfall_months")
COLUMNS = (
    "loan_id", "granted_on", "missed_payments", "finished",
    "months", "monthly_income", *SIGNALS,
    "loan_payment_share", "sex", "age",
)

# The bank's codes in the words an Indian statement would use, so the same patterns read both.
_OPERATIONS = {"VYBER": "CASH WITHDRAWAL", "VYBER KARTOU": "ATM CASH WITHDRAWAL"}
_PURPOSES = {
    "SIPO": "RENT AND HOUSEHOLD BILL",
    "POJISTNE": "INSURANCE PREMIUM",
    "UVER": "LOAN EMI",
    "SANKC. UROK": "OVERDRAWN ACCOUNT PENALTY INTEREST",
    "DUCHOD": "PENSION",
    "UROK": "INTEREST CREDITED",
    "SLUZBY": "STATEMENT FEE",
}


# The payee's account number, spelled in letters so that it reads like a name.
_AS_NAME = str.maketrans("0123456789", "abcdefghij")


def _day(text: str) -> date:
    return datetime.strptime(text, "%y%m%d").date()


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="latin-1", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def _transaction(row: dict[str, str]) -> ParsedTransaction:
    amount = round(float(row["amount"]))
    is_credit = row["type"] == "PRIJEM"
    payee = (row["account"] or "").strip().translate(_AS_NAME)
    words = (_PURPOSES.get(row["k_symbol"].strip(), ""), _OPERATIONS.get(row["operation"], ""), row["bank"] or "", payee)
    return ParsedTransaction(
        date=datetime.strptime(row["date"], "%y%m%d"),
        narration=" ".join(word for word in words if word) or "TRANSFER",
        debit=0 if is_credit else amount,
        credit=amount if is_credit else 0,
        balance=round(float(row["balance"])),
    )


def _born(number: str) -> tuple[str, date]:
    """Czech birth numbers are YYMMDD, with 50 added to the month for women."""
    year, month, day = int(number[:2]), int(number[2:4]), int(number[4:6])
    return ("woman", date(1900 + year, month - 50, day)) if month > 50 else ("man", date(1900 + year, month, day))


def _last_months(rows: list[ParsedTransaction], months: int) -> list[ParsedTransaction]:
    first = _months_before(rows[-1].date.date(), months) + timedelta(days=1)
    return [row for row in rows if row.date.date() >= first]


def _with_parked_money(rows: list[ParsedTransaction], monthly_income: float) -> list[ParsedTransaction]:
    """The same statement if two months' income had been borrowed and parked in it for its last week."""
    parked = round(2 * monthly_income)
    day = rows[-1].date - timedelta(days=6)
    before = [row for row in rows if row.date < day]
    if not before:
        return rows
    deposit = ParsedTransaction(day, "TRANSFER", 0, parked, before[-1].balance + parked)
    return [*before, deposit, *(replace(row, balance=row.balance + parked) for row in rows[len(before) :])]


def measure(folder: Path) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    loans = {row["account_id"]: row for row in _rows(folder / "loan.asc")}
    birth_numbers = {row["client_id"]: row["birth_number"].zfill(6) for row in _rows(folder / "client.asc")}
    owners = {row["account_id"]: row["client_id"] for row in _rows(folder / "disp.asc") if row["type"] == "OWNER"}

    # Only what happened before the loan was granted may reach the model. After that day the answer
    # is written in the account itself: borrowers who miss payments go below zero and the others do not.
    history: dict[str, list[tuple[date, int, dict[str, str]]]] = defaultdict(list)
    future: dict[str, list[tuple[date, int, dict[str, str]]]] = defaultdict(list)
    for row in _rows(folder / "trans.asc"):
        loan = loans.get(row["account_id"])
        if loan:
            side = history if row["date"] < loan["date"] else future
            side[row["account_id"]].append((_day(row["date"]), int(row["trans_id"]), row))

    measured: list[dict[str, object]] = []
    variants: list[dict[str, object]] = []
    def in_order(items: list[tuple[date, int, dict[str, str]]]) -> list[ParsedTransaction]:
        return [_transaction(row) for *_, row in sorted(items, key=lambda item: item[:2])]

    for account, loan in loans.items():
        rows = in_order(history[account])
        if not rows:
            continue
        flow = read_cash_flow(rows)
        if flow.monthly_income_inr <= 0 or flow.steady_income is None:
            continue
        granted = _day(loan["date"])
        sex, born = _born(birth_numbers[owners[account]])
        measured.append(
            {
                "loan_id": int(loan["loan_id"]),
                "granted_on": granted.isoformat(),
                # A: finished, paid. B: finished, not paid. C: running, on time. D: running, behind.
                "missed_payments": int(loan["status"] in "BD"),
                "finished": int(loan["status"] in "AB"),
                "months": flow.months,
                "monthly_income": round(flow.monthly_income_inr),
                **{signal: getattr(flow, signal) for signal in SIGNALS},
                "loan_payment_share": round(float(loan["payments"]) / flow.monthly_income_inr, 4),
                "sex": sex,
                "age": (granted - born).days // 365,
            }
        )
        changed = {
            "last 3 months": _last_months(rows, 3),
            "last 2 months": _last_months(rows, 2),
            "last month": _last_months(rows, 1),
            "parked money": _with_parked_money(rows, flow.monthly_income_inr),
            "after the loan": in_order(future[account]) or rows,
        }
        for name, other in changed.items():
            seen = read_cash_flow(other)
            variants.append(
                {"loan_id": int(loan["loan_id"]), "variant": name, **{signal: getattr(seen, signal) for signal in SIGNALS}}
            )
    order = {row["loan_id"]: (row["granted_on"], row["loan_id"]) for row in measured}
    measured.sort(key=lambda row: order[row["loan_id"]])
    variants.sort(key=lambda row: (row["variant"], order[row["loan_id"]]))
    return measured, variants


def _write(path: Path, columns: tuple[str, ...], rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    rows, variants = measure(Path(sys.argv[1]))
    _write(LOANS_CSV, COLUMNS, rows)
    _write(VARIANTS_CSV, ("loan_id", "variant", *SIGNALS), variants)
    print(f"{len(rows)} loans, {sum(row['missed_payments'] for row in rows)} with missed payments")


if __name__ == "__main__":
    main()
