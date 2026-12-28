from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.experience import get_marketplace_offers, run_what_if_simulation
from app.fixtures import DEMO_BORROWERS
from app.schemas import WhatIfRequest
from app.score_bands import loan_band
from tests.factories import borrower

FIXTURES = Path(__file__).resolve().parents[1] / "app" / "fixtures"
FORM = {
    "borrower_name": "Asha Rao", "employment_type": "freelance", "gst_applicable": "false", "loan_amount_requested": "50000",
}
# What the web app's own check of a score demands (frontend/lib/scoring.ts).
NEEDED_BY_THE_WEB_APP = {
    "final_score": int, "confidence": str, "explanation": str, "agent_breakdown": dict, "component_weights": dict,
    "component_contributions": dict, "rbi_flags": list, "positive_factors": list, "risk_factors": list,
    "recommended_loan_limit": str, "processing_time_ms": int, "disclaimer": str, "agent_outputs": dict,
}


def upload(client, headers, name: str, content: bytes, **form):
    return client.post("/parse/statement", headers=headers, files={"file": (name, content, "text/csv")}, data={**FORM, **form})


def what_if(base_score: int, shift: int, **base):
    return run_what_if_simulation(
        WhatIfRequest(base_score=base_score, income_shift=shift, compliance_boost=shift, debt_reduction=shift, **base)
    )


def test_the_demo_borrowers_get_three_different_answers(client):
    scores = {demo.id: client.post(f"/score/demo/{demo.id}").json() for demo in DEMO_BORROWERS}

    assert [scores[name]["risk_level"] for name in ("raju", "priya", "mohammed")] == ["low", "medium", "high"]
    assert scores["mohammed"]["recommended_loan_limit"] == "None yet"
    assert "bounced" in scores["mohammed"]["risk_factors"][0]


def test_a_score_has_everything_the_web_app_checks_for(client):
    body = client.post("/score/demo/priya").json()

    for field, kind in NEEDED_BY_THE_WEB_APP.items():
        assert isinstance(body[field], kind), field
    assert set(body["agent_breakdown"]) == {"income", "repayment", "lifestyle", "compliance"}
    for name in ("income", "repayment", "lifestyle"):
        assert set(body["agent_outputs"][name]) == {"score", "confidence", "reasoning", "flags"}
    assert set(body["agent_outputs"]["compliance"]) == {"rbi_compliant", "fraud_risk", "flags", "notes"}
    # The result page shows the first sentence by itself.
    assert body["explanation"].split(".")[0].endswith("600 more points")


@pytest.mark.parametrize("demo", DEMO_BORROWERS, ids=lambda demo: demo.id)
def test_uploading_a_demo_statement_gives_the_demo_score(client, analyst_headers, demo):
    form = {key: str(value).lower() if isinstance(value, bool) else str(value) for key, value in demo.request.model_dump().items()}
    parsed = upload(client, analyst_headers, demo.statement, (FIXTURES / demo.statement).read_bytes(), **form)
    assert parsed.status_code == 200, parsed.text

    # The browser stores borrower_signals and sends it back untouched.
    signals = json.loads(json.dumps(parsed.json()["borrower_signals"]))
    scored = client.post("/score", headers=analyst_headers, json=signals)

    assert scored.status_code == 200, scored.text
    assert scored.json()["final_score"] == client.post(f"/score/demo/{demo.id}").json()["final_score"]


def test_a_score_without_a_statement_is_refused_with_a_reason(client, analyst_headers):
    payload = borrower().model_dump(mode="json")
    payload["cash_flow"] = None
    response = client.post("/score", headers=analyst_headers, json=payload)

    assert response.status_code == 422
    assert "Upload a bank statement first" in response.json()["detail"]


def test_a_statement_with_no_income_is_refused_with_a_reason(client, analyst_headers):
    rows = "Date,Description,Debit,Credit,Balance\n01/06/2026,UPI/SHOP,100,,900\n05/09/2026,UPI/SHOP,100,,800\n"
    parsed = upload(client, analyst_headers, "s.csv", rows.encode())
    response = client.post("/score", headers=analyst_headers, json=parsed.json()["borrower_signals"])

    assert response.status_code == 422
    assert "No income" in response.json()["detail"]


def test_the_whole_model_can_be_read(client):
    card = client.get("/model/card").json()

    assert sum(signal["points"] for signal in card["signals"].values()) == 600
    assert card["trained_on"]["loans"] == 681


@pytest.mark.parametrize("base_score", [450, 670, 800])
def test_improving_every_habit_never_lowers_the_projected_score(base_score):
    assert what_if(base_score, 0).projected_score == base_score
    assert base_score < what_if(base_score, 5).projected_score <= what_if(base_score, 20).projected_score <= 900


def test_the_what_if_agrees_with_the_scorecard(client):
    """Closing every gap must land on 900, and each slider must be worth what its habits are worth."""
    body = client.post("/score/demo/priya").json()
    base = {f"base_{name}_score": body["agent_breakdown"][name] for name in ("income", "repayment", "lifestyle")}
    result = run_what_if_simulation(
        WhatIfRequest(base_score=body["final_score"], income_shift=20, compliance_boost=0, debt_reduction=0, **base)
    )

    assert result.score_delta == 20  # 20 of 100 on income steadiness, which is worth 100 points
    assert result.component_impacts == {"income": 20, "repayment": 0, "lifestyle": 0}
    assert what_if(300, 20, base_income_score=100, base_repayment_score=100, base_lifestyle_score=100).score_delta == 0


def test_offers_depend_on_the_score_band():
    assert get_marketplace_offers(450).offers == []
    assert len(get_marketplace_offers(600).offers) < len(get_marketplace_offers(850).offers)


@pytest.mark.parametrize("score", [600, 670, 750, 850, 900])
def test_offers_stay_within_the_recommended_band(score):
    for offer in get_marketplace_offers(score).offers:
        assert offer.eligible_amount_inr <= loan_band(score)[1]
