"""Tests the scorecard on loans it has not seen and writes training/report.json.

    python -m training.evaluate

Every number here comes from cross-validation: the points are learned again without the
loans they are tested on. AUC is the chance that a borrower who paid scores higher than one
who missed payments. 0.5 is a coin toss and 1 is perfect.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

from app.scorecard import Scorecard
from training.berka import SIGNALS, VARIANTS_CSV
from training.train import fit, load_loans, scores, take

REPORT_PATH = Path(__file__).with_name("report.json")
ROUNDS = 20
FOLDS = 5


def _folds(missed: np.ndarray, seed: int):
    return StratifiedKFold(FOLDS, shuffle=True, random_state=seed).split(missed, missed)


def _auc(missed: np.ndarray, score: np.ndarray) -> float:
    return float(roc_auc_score(1 - missed, score))


def _range(missed: np.ndarray, score: np.ndarray, draws: int = 2000) -> list[float]:
    """95% range of the AUC when the borrowers are drawn again at random."""
    rng = np.random.default_rng(0)
    values = []
    for _ in range(draws):
        rows = rng.integers(0, len(missed), len(missed))
        if 0 < missed[rows].sum() < len(rows):
            values.append(_auc(missed[rows], score[rows]))
    return [round(float(edge), 3) for edge in np.percentile(values, [2.5, 97.5])]


def unseen_scores(loans: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Scores and predicted miss rates, one row per round, each from a scorecard that never saw the loan."""
    missed = loans["missed_payments"]
    score, rate = (np.zeros((ROUNDS, len(missed))) for _ in range(2))
    for seed in range(ROUNDS):
        for learn, test in _folds(missed, seed):
            card = fit(take(loans, learn))
            score[seed, test] = scores(card, take(loans, test))
            rate[seed, test] = [Scorecard.from_dict(card).miss_rate(value) for value in score[seed, test]]
    return score, rate


def rival(loans: dict[str, np.ndarray], columns: tuple[str, ...], make) -> float:
    missed = loans["missed_payments"]
    inputs = np.column_stack([loans[column] for column in columns])
    results = []
    for seed in range(ROUNDS):
        score = np.zeros(len(missed))
        for learn, test in _folds(missed, seed):
            score[test] = make().fit(inputs[learn], 1 - missed[learn]).predict_proba(inputs[test])[:, 1]
        results.append(_auc(missed, score))
    return round(float(np.mean(results)), 3)


def later_loans(loans: dict[str, np.ndarray]) -> dict:
    """Learn from the older 60% of loans and test on the newer 40%, as a lender would have to."""
    cut = int(len(loans["loan_id"]) * 0.6)
    order = np.arange(len(loans["loan_id"]))  # loans.csv is sorted by date
    card, newer = fit(take(loans, order[:cut])), take(loans, order[cut:])
    score, missed = scores(card, newer), newer["missed_payments"]
    expected = sum(Scorecard.from_dict(card).miss_rate(value) for value in score)
    return {
        "tested_from": newer["granted_on"][0],
        "loans": len(missed),
        "missed": int(missed.sum()),
        "missed_expected": round(expected, 1),
        "auc": round(_auc(missed, score), 3),
        "auc_range": _range(missed, score),
    }


def shuffled(loans: dict[str, np.ndarray], times: int = 10) -> float:
    """Same steps with the outcomes dealt out at random. Anything far above 0.5 would mean a leak."""
    rng = np.random.default_rng(0)
    results = []
    for seed in range(times):
        fake = {**loans, "missed_payments": rng.permutation(loans["missed_payments"])}
        score = np.zeros(len(fake["loan_id"]))
        for learn, test in _folds(fake["missed_payments"], seed):
            score[test] = scores(fit(take(fake, learn)), take(fake, test))
        results.append(_auc(fake["missed_payments"], score))
    return round(float(np.mean(results)), 3)


def groups(loans: dict[str, np.ndarray], score: np.ndarray) -> dict[str, dict]:
    """Sex and age are never inputs. This checks that the score still treats the groups alike."""
    missed, age = loans["missed_payments"], loans["age"]
    parts = {
        "women": loans["sex"] == "woman",
        "men": loans["sex"] == "man",
        "under 30": age < 30,
        "30 to 49": (age >= 30) & (age < 50),
        "50 and over": age >= 50,
    }
    return {
        name: {
            "people": int(rows.sum()),
            "missed": round(float(missed[rows].mean()), 3),
            "average_score": round(float(score[rows].mean())),
            "auc": round(_auc(missed[rows], score[rows]), 3),
            "auc_range": _range(missed[rows], score[rows]),
            "paid_but_scored_under_650": round(float((score[rows & (missed == 0)] < 650).mean()), 3),
        }
        for name, rows in parts.items()
    }


def variants(loans: dict[str, np.ndarray]) -> dict:
    """The same borrowers seen differently: shorter statements, borrowed money parked for a week, or
    transactions from after the loan, which is the mistake to avoid with this dataset."""
    missed, table = loans["missed_payments"], load_loans(VARIANTS_CSV)
    result = {}
    for name in dict.fromkeys(table["variant"].tolist()):
        changed = take(table, table["variant"] == name)
        assert (changed["loan_id"] == loans["loan_id"]).all()
        aucs, moves = [], []
        for seed in range(ROUNDS):
            before, after = (np.zeros(len(missed)) for _ in range(2))
            for learn, test in _folds(missed, seed):
                card = fit(take(loans, learn))
                before[test], after[test] = scores(card, take(loans, test)), scores(card, take(changed, test))
            aucs.append(_auc(missed, after))
            moves.append(after - before)
        move = np.mean(moves, axis=0)
        result[name] = {
            "auc": round(float(np.mean(aucs)), 3),
            "average_change_in_score": round(float(move.mean())),
            "largest_gain": round(float(move.max())),
        }
    return result


def evaluate() -> dict:
    loans = load_loans()
    missed = loans["missed_payments"]
    score, rate = unseen_scores(loans)
    middle, middle_rate = score.mean(axis=0), rate.mean(axis=0)
    finished = loans["finished"] == 1
    share = loans["loan_payment_share"]

    def outcome(rows: np.ndarray) -> dict:
        return {"people": int(rows.sum()), "missed": int(missed[rows].sum()), "missed_share": round(float(missed[rows].mean()), 3)}

    return {
        "loans": len(missed),
        "missed": int(missed.sum()),
        "auc": round(float(np.mean([_auc(missed, row) for row in score])), 3),
        "auc_range": _range(missed, middle),
        "rivals": {
            "income alone": rival(loans, ("monthly_income",), LogisticRegression),
            "lowest balance alone": rival(loans, ("lowest_balance",), LogisticRegression),
            "boosted trees on the same signals": rival(
                loans,
                (*SIGNALS, "monthly_income", "months"),
                lambda: HistGradientBoostingClassifier(
                    max_depth=3, learning_rate=0.05, max_iter=120, min_samples_leaf=20, random_state=0
                ),
            ),
        },
        "later_loans": later_loans(loans),
        "finished_loans_auc": round(_auc(missed[finished], middle[finished]), 3),
        "running_loans_auc": round(_auc(missed[~finished], middle[~finished]), 3),
        "shuffled_outcomes_auc": shuffled(loans),
        "bands": {
            name: {**outcome(rows), "predicted_share": round(float(middle_rate[rows].mean()), 3)}
            for name, rows in {
                "800 to 900": middle >= 800,
                "650 to 799": (middle >= 650) & (middle < 800),
                "300 to 649": middle < 650,
            }.items()
        },
        "loan_size": {
            "payment up to 20% of income": outcome(share <= 0.2),
            "payment above 20% of income": outcome(share > 0.2),
        },
        "groups": groups(loans, middle),
        "variants": variants(loans),
    }


def main() -> None:
    report = evaluate()
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
