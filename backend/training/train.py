"""Learns the scorecard from training/loans.csv and writes app/scorecard.json.

    python -m training.train

What is fixed by hand: the five signals, and where each line starts and ends (round
numbers that can be said in a sentence). What is learned: how many points each is worth.
Points are rounded to the nearest 10, because 75 missed loans cannot tell 113 from 110.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from app.scorecard import SCORECARD_PATH, Scorecard

LOANS_CSV = Path(__file__).with_name("loans.csv")
VERSION = "2026-12-28"
TOTAL_POINTS = 600
ROUND_TO = 10
RIDGE = 0.5

# signal: (group on the result page, value that earns nothing, value that earns everything)
LINES = {
    "shortfall_months": ("repayment", 1, 0),  # any month in which money ran out, against none
    "comfortable_days": ("lifestyle", 0.5, 1),  # half of the days, against every day
    "lowest_balance": ("lifestyle", 0, 1),  # an empty account, against a month's income
    "steady_income": ("income", 0, 1),  # swings by its own size, against the same every month
    "regular_payments": ("repayment", 0, 0.1),  # none, against a tenth of income
}


def load_loans(path: Path = LOANS_CSV) -> dict[str, np.ndarray]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    text = {"granted_on", "sex", "variant"}
    # An empty cell is something the statement was too short to show.
    return {key: np.array([row[key] if key in text else float(row[key] or "nan") for row in rows]) for key in rows[0]}


def take(loans: dict[str, np.ndarray], rows: np.ndarray) -> dict[str, np.ndarray]:
    return {key: values[rows] for key, values in loans.items()}


def shares(loans: dict[str, np.ndarray]) -> np.ndarray:
    """How much of each signal's points every borrower earns, from 0 to 1."""
    return np.column_stack(
        [np.clip((loans[key] - zero) / (full - zero), 0, 1) for key, (_, zero, full) in LINES.items()]
    )


def _logistic(inputs: np.ndarray, paid: np.ndarray, ridge: float, never_negative: bool) -> np.ndarray:
    def loss(weights: np.ndarray) -> tuple[float, np.ndarray]:
        odds = weights[0] + inputs @ weights[1:]
        error = 1 / (1 + np.exp(-odds)) - paid
        value = np.logaddexp(0, odds).sum() - odds @ paid + ridge * weights[1:] @ weights[1:]
        return value, np.append(error.sum(), inputs.T @ error + 2 * ridge * weights[1:])

    size = inputs.shape[1]
    # A better habit must never cost points, so no weight may fall below zero.
    bounds = [(None, None)] + [(0 if never_negative else None, None)] * size
    start = np.append(0.0, np.full(size, 0.1))
    result = minimize(loss, start, jac=True, method="L-BFGS-B", bounds=bounds, options={"ftol": 1e-12, "gtol": 1e-9})
    return result.x


def _to_points(weights: np.ndarray) -> np.ndarray:
    if weights.sum() == 0:  # nothing to learn, which is what shuffled outcomes should give
        return np.zeros(len(weights), dtype=int)
    exact = weights / weights.sum() * TOTAL_POINTS / ROUND_TO
    points = np.floor(exact)
    short = int(round(TOTAL_POINTS / ROUND_TO - points.sum()))
    points[np.argsort(points - exact)[:short]] += 1
    return points.astype(int) * ROUND_TO


def fit(loans: dict[str, np.ndarray]) -> dict:
    paid = 1 - loans["missed_payments"]
    earned = shares(loans)
    points = _to_points(_logistic(earned, paid, RIDGE, never_negative=True)[1:])

    total = np.round(earned * points).sum(axis=1)
    base, per_hundred = _logistic(total[:, None] / 100, paid, 0.0, never_negative=False)

    # Loan size on top of the score: same person, bigger monthly payment.
    size = np.clip(loans["loan_payment_share"], 0, 0.6)
    odds = base + per_hundred * total / 100

    def loan_loss(weights: np.ndarray) -> float:
        shifted = odds + weights[0] - weights[1] * size
        return np.logaddexp(0, shifted).sum() - shifted @ paid

    loan_base, per_share = minimize(loan_loss, [0.0, 1.0], method="Nelder-Mead", options={"xatol": 1e-6}).x
    average = np.round((earned * points).mean(axis=0)).astype(int)
    return {
        "trained_on": {
            "version": VERSION,
            "loans": int(len(paid)),
            "missed_payments": int(len(paid) - paid.sum()),
            "granted_from": min(loans["granted_on"].tolist()),
            "granted_to": max(loans["granted_on"].tolist()),
            "source": "PKDD'99 Discovery Challenge, a Czech bank",
        },
        "signals": {
            key: {
                "group": group, "zero_at": zero, "full_at": full,
                "points": int(points[index]), "average": int(average[index]),
            }
            for index, (key, (group, zero, full)) in enumerate(LINES.items())
        },
        "odds": {"base": round(float(base), 3), "per_point": round(float(per_hundred) / 100, 5)},
        "loan_size": {"base": round(float(loan_base), 2), "per_income_share": round(float(per_share), 2)},
    }


def scores(card: dict, loans: dict[str, np.ndarray]) -> np.ndarray:
    points = np.array([signal["points"] for signal in card["signals"].values()])
    average = np.array([signal["average"] for signal in card["signals"].values()])
    earned = np.round(shares(loans) * points)
    return 300 + np.where(np.isnan(earned), average, earned).sum(axis=1)


def main() -> None:
    card = fit(load_loans())
    Scorecard.from_dict(card)  # fails here, not in the app, if the shapes drift apart
    SCORECARD_PATH.write_text(json.dumps(card, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(card, indent=2))


if __name__ == "__main__":
    main()
