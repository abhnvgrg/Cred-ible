from __future__ import annotations

import pandas as pd
import pytest

from app import score_model
from app.experience import get_marketplace_offers, run_what_if_simulation
from app.ml_model import _select_features
from app.schemas import WhatIfRequest
from app.score_bands import loan_band
from tests.factories import strong_borrower, weak_borrower

SIGNALS = {
    "upi_monthly_txn_count": 40,
    "utility_bill_ontime_pct": 70,
    "savings_rate_pct": 10,
    "months_of_history": 12,
    "debt_to_income_ratio": 0.3,
    "gst_compliance_score": 0.5,
}


def what_if(base_score: int, shift: int):
    return run_what_if_simulation(
        WhatIfRequest(
            base_score=base_score, income_shift=shift, compliance_boost=shift, debt_reduction=shift
        )
    )


@pytest.mark.parametrize("base_score", [450, 670, 800])
def test_improving_every_signal_never_lowers_the_projected_score(base_score):
    assert what_if(base_score, 0).projected_score == base_score
    assert base_score < what_if(base_score, 5).projected_score <= what_if(base_score, 20).projected_score


def test_the_signal_simulator_makes_proportionate_changes(client):
    response = client.post(
        "/score/simulate",
        json={
            "current_signals": SIGNALS,
            "projected_signals": {**SIGNALS, "savings_rate_pct": 20},
            "baseline_score": 600,
        },
    )

    assert response.status_code == 200
    assert response.json()["delta"] == 4


def test_offers_depend_on_the_score_band():
    assert get_marketplace_offers(450).offers == []
    assert len(get_marketplace_offers(600).offers) < len(get_marketplace_offers(850).offers)


@pytest.mark.parametrize("score", [600, 670, 750, 850, 900])
def test_offers_stay_within_the_recommended_band(score):
    for offer in get_marketplace_offers(score).offers:
        assert offer.eligible_amount_inr <= loan_band(score)[1]


def test_the_shipped_model_ranks_a_strong_borrower_higher():
    strong = score_model.assess(strong_borrower())
    weak = score_model.assess(weak_borrower())

    assert strong is not None and weak is not None
    assert strong.score > weak.score


def test_scoring_continues_without_a_model(client, monkeypatch, tmp_path):
    monkeypatch.setattr(score_model, "SCORE_MODEL_PATH", tmp_path / "missing.joblib")

    body = client.post("/score/demo/raju").json()

    assert body["model_assessment"] is None
    assert body["model_weight"] == 0


def test_the_demo_score_uses_the_model(client):
    body = client.post("/score/demo/raju").json()

    assert 300 <= body["model_assessment"]["score"] <= 900
    assert body["model_weight"] == 0.5


def test_a_parsed_statement_can_be_scored_as_returned(client, analyst_headers):
    rows = "\n".join(
        f"0{day}/0{month}/2026,UPI/SHOP {day},,900,{(month * 10 + day) * 900}"
        for month in range(1, 5)
        for day in range(1, 9)
    )
    parsed = client.post(
        "/parse/statement",
        headers=analyst_headers,
        files={"file": ("s.csv", f"Date,Description,Debit,Credit,Balance\n{rows}", "text/csv")},
        data={
            "borrower_name": "Asha Rao",
            "employment_type": "freelance",
            "gst_applicable": "false",
            "loan_amount_requested": "50000",
        },
    )
    assert parsed.status_code == 200, parsed.text

    scored = client.post("/score", headers=analyst_headers, json=parsed.json()["borrower_signals"])

    assert scored.status_code == 200, scored.text
    assert 300 <= scored.json()["final_score"] <= 900


def test_leaked_and_sensitive_columns_are_never_model_inputs():
    columns = [
        "monthly_income_inr", "gender", "marital_status", "applicant_id", "credit_score",
        "loan_decision", "matched_lender", "offered_loan_amount_inr", "decision_final_score_mean",
        "risk_category",
    ]

    selected = _select_features(pd.DataFrame([[0] * len(columns)], columns=columns))

    assert list(selected.columns) == ["monthly_income_inr"]
    assert not {"gender", "marital_status", "credit_score"} & set(score_model.FEATURE_COLUMNS)
