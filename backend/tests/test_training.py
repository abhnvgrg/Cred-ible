"""The shipped scorecard must be exactly what the training script makes from the committed loans."""

from __future__ import annotations

import json

import numpy as np
import pytest

from app.cash_flow import read_cash_flow
from app.scorecard import SCORECARD_PATH, load_scorecard
from training.berka import SIGNALS, _with_parked_money
from training.evaluate import REPORT_PATH, _auc, later_loans, shuffled
from training.train import LINES, fit, load_loans, scores, take
from tests.factories import Statement, cash_flow

LOANS = load_loans()


def test_training_again_gives_the_shipped_scorecard():
    assert fit(LOANS) == json.loads(SCORECARD_PATH.read_text(encoding="utf-8"))


def test_training_and_the_app_score_every_loan_the_same():
    card, in_app = json.loads(SCORECARD_PATH.read_text(encoding="utf-8")), load_scorecard()
    trained = scores(card, LOANS)
    for row in range(0, len(trained), 7):
        flow = cash_flow(**{signal: float(LOANS[signal][row]) for signal in SIGNALS})
        assert in_app.score(flow).score == trained[row]


def test_who_someone_is_is_never_an_input():
    assert set(LINES) == set(SIGNALS)
    assert not {"sex", "age", "monthly_income", "loan_id", "granted_on"} & set(LINES)


def test_it_still_works_on_loans_granted_later():
    result = later_loans(LOANS)

    assert result["auc_range"][0] > 0.8


def test_shuffled_outcomes_teach_it_nothing():
    assert shuffled(LOANS, times=4) == pytest.approx(0.5, abs=0.1)


def test_better_scores_mean_fewer_missed_loans():
    score = scores(json.loads(SCORECARD_PATH.read_text(encoding="utf-8")), LOANS)
    missed = LOANS["missed_payments"]
    share = [missed[(score >= low) & (score < high)].mean() for low, high in ((300, 650), (650, 800), (800, 901))]

    assert share[0] > 4 * share[1] > 16 * share[2]
    assert _auc(missed, score) > 0.85


def test_loans_are_sorted_by_date_for_the_later_loans_test():
    dates = LOANS["granted_on"].tolist()

    assert dates == sorted(dates)
    assert len(set(LOANS["loan_id"].tolist())) == len(dates)


def test_the_parked_money_variant_adds_the_money_and_nothing_else():
    rows = Statement(opening=2_000).monthly(1, "SALARY", into=10_000).monthly(20, "UPI/SHOP", out=9_500).rows
    parked = _with_parked_money(rows, monthly_income=10_000)

    assert len(parked) == len(rows) + 1
    assert parked[-1].balance == rows[-1].balance + 20_000
    assert read_cash_flow(parked).balances_add_up is True


def test_the_report_was_made_from_these_loans():
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))

    assert report["loans"] == len(LOANS["loan_id"])
    assert report["missed"] == int(LOANS["missed_payments"].sum())
    assert report["later_loans"] == later_loans(LOANS)


def test_a_smaller_training_set_moves_the_points_only_a_little():
    rng = np.random.default_rng(0)
    points = {name: signal["points"] for name, signal in fit(LOANS)["signals"].items()}
    for _ in range(5):
        half = rng.choice(len(LOANS["loan_id"]), size=540, replace=False)
        for name, signal in fit(take(LOANS, half))["signals"].items():
            assert abs(signal["points"] - points[name]) <= 50
