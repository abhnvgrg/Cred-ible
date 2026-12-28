"""Writes the three demo statements in app/fixtures. The people are invented.

    python -m scripts.demo_statements

Each one is a normal bank export, so the demo runs through the same parser, measurements
and score as an uploaded file.
"""

from __future__ import annotations

from collections.abc import Iterator
import csv
from datetime import date, timedelta
from pathlib import Path
import random

FIXTURES = Path(__file__).resolve().parents[1] / "app" / "fixtures"
START, END = date(2026, 6, 1), date(2026, 11, 30)

Row = tuple[date, str, int, int, int]  # day, narration, money out, money in, balance


class Account:
    def __init__(self, opening: int, seed: str) -> None:
        self.balance = opening
        self.rows: list[Row] = []
        self.random = random.Random(seed)

    def _reference(self) -> int:
        return self.random.randint(600_000_000_000, 699_999_999_999)

    def receive(self, day: date, words: str, amount: int) -> None:
        self.balance += amount
        self.rows.append((day, words.format(ref=self._reference()), 0, amount, self.balance))

    def pay(self, day: date, words: str, amount: int) -> bool:
        if amount > self.balance:
            return False
        self.balance -= amount
        self.rows.append((day, words.format(ref=self._reference()), amount, 0, self.balance))
        return True


def _days() -> Iterator[date]:
    day = START
    while day <= END:
        yield day
        day += timedelta(days=1)


def raju() -> Account:
    """Vegetable vendor. Small takings six days a week, pays everything on time, keeps something back."""
    account = Account(opening=21_400, seed="raju")
    pick = account.random
    for day in _days():
        if day.weekday() != 6:
            account.receive(day, "UPI/CR/{ref}/QR COLLECTION/PHONEPE", pick.randint(900, 1650))
        if day.weekday() in (0, 2, 4):
            account.pay(day, "UPI/DR/{ref}/AZADPUR MANDI/SBIN", pick.randint(950, 1450))
        if day.weekday() in (1, 5):
            shop = pick.choice(("KIRANA STORE", "MEDPLUS", "SABZI TEMPO", "MILK BOOTH"))
            account.pay(day, f"UPI/DR/{{ref}}/{shop}/YESB", pick.randint(250, 700))
        if day.day == 5:
            account.pay(day, "UPI/DR/{ref}/HOUSE RENT/SBIN", 6500)
        if day.day == 8:
            account.pay(day, "UPI/DR/{ref}/SCHOOL FEE/HDFC", 1200)
        if day.day == 11:
            account.pay(day, "BILLPAY/TATA POWER DDL/ELECTRICITY", pick.randint(720, 1150))
        if day.day == 14:
            account.pay(day, "MOBILE RECHARGE/JIO PREPAID", 299)
        if day.day == 20:
            account.pay(day, "UPI/DR/{ref}/MONEY SENT HOME/PUNB", 3000)
    return account


def priya() -> Account:
    """Freelance designer. Clients pay well but at odd times, and one month without a client nearly empties the account."""
    account = Account(opening=68_000, seed="priya")
    pick = account.random
    invoices = {
        date(2026, 6, 9): 48_000, date(2026, 6, 24): 35_000, date(2026, 7, 17): 62_000, date(2026, 9, 4): 120_000,
        date(2026, 9, 21): 28_000, date(2026, 10, 12): 41_000, date(2026, 11, 6): 85_000,
    }
    for day in _days():
        if day in invoices:
            account.receive(day, "NEFT CR-CITIN26{ref}-CLIENT INVOICE PAYMENT", invoices[day])
        if day.day == 3:
            account.pay(day, "UPI-HOUSE RENT-{ref}", 18_000)
        if day.day == 7:
            account.pay(day, "ACH D- INDIAN CLEARING CORP-SIP-{ref}", 5000)
        if day.day == 10:
            account.pay(day, "ACT FIBERNET BROADBAND-{ref}", 999)
        if day.day == 15:
            account.pay(day, "BESCOM ELECTRICITY BILL-{ref}", pick.randint(1350, 2450))
        if day.day == 16:
            account.pay(day, "AIRTEL POSTPAID-{ref}", 449)
        if day == date(2026, 7, 19):
            account.pay(day, "POS 4160XX LAPTOP STORE KORAMANGALA", 38_500)
        if pick.random() < 0.6:
            shop = pick.choice(("SWIGGY", "UBER INDIA", "BLUE TOKAI COFFEE", "BIGBASKET", "MYNTRA", "PHARMEASY"))
            account.pay(day, f"UPI-{shop}-{{ref}}", pick.randint(180, 1900))
    return account


def mohammed() -> Account:
    """Small shop owner. Good, steady sales, but stock empties the account and two loan instalments bounce."""
    account = Account(opening=9_300, seed="mohammed")
    pick = account.random
    owed: date | None = None
    for day in _days():
        if day.weekday() != 4:
            account.receive(day, "UPI/{ref}/SHOP QR SETTLEMENT/PAYTM", pick.randint(2300, 4700))
        if day.day == 1:
            account.pay(day, "UPI/{ref}/SHOP RENT/HDFC BANK", 12_000)
        if day.day == 5 and not account.pay(day, "NACH/BAJAJ FINANCE LTD/EMI/{ref}", 14_200):
            owed = day + timedelta(days=7)
            account.pay(day, "NACH RTN CHRG/BAJAJ FINANCE LTD/{ref}", min(590, account.balance))
        if owed and day >= owed and account.pay(day, "UPI/{ref}/BAJAJ FINANCE LTD/EMI", 14_200):
            owed = None
        if day.day == 18:
            account.pay(day, "GST PAYMENT/CBIC/{ref}", pick.randint(2600, 3900))
        if day.day == 21:
            account.pay(day, "BIL/ONL/{ref}/MSEB ELECTRICITY", pick.randint(2900, 4100))
        # In most months he keeps the first week's sales for the instalment on the 5th.
        saving = day.day <= 5 and day.month not in (8, 10)
        if day.weekday() in (1, 5) and account.balance > 9000 and not saving:
            left = pick.randint(700, 4200)
            account.pay(day, "NEFT/{ref}/CITY WHOLESALE TRADERS", account.balance - left)
        elif pick.random() < 0.45:
            shop = pick.choice(("KIRANA", "FUEL STATION", "RESTAURANT", "PHARMACY", "TAILOR"))
            account.pay(day, f"UPI/{{ref}}/{shop}/ICICI BANK", pick.randint(150, 900))
    return account


def _amount(value: int) -> str:
    return f"{value:,.2f}" if value else ""


def write_sbi(path: Path, rows: list[Row]) -> None:
    header = ["Txn Date", "Value Date", "Description", "Ref No./Cheque No.", "Debit", "Credit", "Balance"]
    _write(path, header, [
        [f"{day:%d/%m/%Y}", f"{day:%d/%m/%Y}", words, "", _amount(out), _amount(into), f"{balance:,.2f}"]
        for day, words, out, into, balance in rows
    ])


def write_hdfc(path: Path, rows: list[Row]) -> None:
    header = ["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"]
    _write(path, header, [
        [f"{day:%d-%m-%Y}", words, "", f"{day:%d-%m-%Y}", _amount(out), _amount(into), f"{balance:,.2f}"]
        for day, words, out, into, balance in rows
    ])


def write_icici(path: Path, rows: list[Row]) -> None:
    header = [
        "S No.", "Value Date", "Transaction Date", "Cheque Number", "Transaction Remarks",
        "Withdrawals (Dr)", "Deposit (Cr)", "Balance (INR)",
    ]
    _write(path, header, [
        [number, f"{day:%d/%m/%Y}", f"{day:%d/%m/%Y}", "-", words, _amount(out), _amount(into), f"{balance:,.2f}"]
        for number, (day, words, out, into, balance) in enumerate(rows, 1)
    ])


def _write(path: Path, header: list[str], rows: list[list[object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def main() -> None:
    write_sbi(FIXTURES / "raju_sbi.csv", raju().rows)
    write_hdfc(FIXTURES / "priya_hdfc.csv", priya().rows)
    write_icici(FIXTURES / "mohammed_icici.csv", mohammed().rows)


if __name__ == "__main__":
    main()
