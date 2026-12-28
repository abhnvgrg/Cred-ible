"""The LLM may only reword. These tests are about everything it must not be able to do."""

from __future__ import annotations

import asyncio
import io
import logging
import urllib.error

import pytest

from app import explanation
from app.explanation import problem_with, reword

ORIGINAL = (
    "Everyone starts at 300 and five habits earn up to 600 more points. Raju earned 545 of them, which gives 845 out of 900. "
    "The lowest balance was ₹17,841 on 5 June 2026, 52% of a month's income."
)
REST = ORIGINAL.partition(". ")[2]
GOOD = "Raju got 545 points, so his score is 845 out of 900. His account was lowest on 5 June 2026, at ₹17,841, or 52% of what he earns in a month."


@pytest.fixture
def llm(monkeypatch):
    monkeypatch.setenv("CREDIBLE_LLM_ORCHESTRATION", "true")
    monkeypatch.setenv("CREDIBLE_LLM_API_KEY", "sk-test")

    def answer(reply):
        def ask(config, text):
            if isinstance(reply, Exception):
                raise reply
            return reply

        monkeypatch.setattr(explanation, "_ask", ask)

    return answer


def test_a_faithful_rewording_is_used(llm):
    llm(GOOD)

    assert asyncio.run(reword(ORIGINAL)) == f"{ORIGINAL.partition('. ')[0]}. {GOOD}"


@pytest.mark.parametrize(
    "reply,problem",
    [
        (GOOD.replace("845", "854"), "numbers"),
        (GOOD + " You could reach 900 in 3 months.", "numbers"),
        (GOOD.replace("52%", "half"), "numbers"),
        (GOOD + " Your loan will be approved.", "promise"),
        ("545 845 900 17,841 5 2026 52", "length"),
    ],
)
def test_a_changed_fact_or_a_promise_is_thrown_away(llm, reply, problem):
    llm(reply)

    assert problem in problem_with(reply, REST)
    assert asyncio.run(reword(ORIGINAL)) == ORIGINAL


@pytest.mark.parametrize("error", [TimeoutError(), ValueError("not JSON"), KeyError("choices"), ConnectionResetError()])
def test_a_failed_call_keeps_the_original(llm, error):
    llm(error)

    assert asyncio.run(reword(ORIGINAL)) == ORIGINAL


def test_the_log_names_the_failure_but_never_the_key(llm, caplog):
    body = b'{"error": {"code": "credit_balance_exhausted", "message": "Key sk-test has no credit"}}'
    llm(urllib.error.HTTPError("https://api.example", 429, "Too Many Requests", {}, io.BytesIO(body)))

    with caplog.at_level(logging.WARNING):
        asyncio.run(reword(ORIGINAL))

    assert "HTTP 429 credit_balance_exhausted" in caplog.text
    assert "sk-test" not in caplog.text


def test_nothing_is_sent_unless_it_is_switched_on(monkeypatch):
    monkeypatch.delenv("CREDIBLE_LLM_ORCHESTRATION", raising=False)
    monkeypatch.setattr(explanation, "_ask", lambda *_: pytest.fail("the LLM was called"))

    assert asyncio.run(reword(ORIGINAL)) == ORIGINAL
    assert explanation.status()["model"] == "none"


def test_the_llm_is_not_given_the_statement(llm, monkeypatch):
    sent = []
    monkeypatch.setattr(explanation, "_ask", lambda config, text: sent.append(text) or GOOD)
    asyncio.run(reword(ORIGINAL))

    assert sent == [REST]


def test_a_failed_llm_never_changes_the_score(client, monkeypatch):
    plain = client.post("/score/demo/raju").json()
    monkeypatch.setenv("CREDIBLE_LLM_ORCHESTRATION", "true")
    monkeypatch.setenv("CREDIBLE_LLM_API_KEY", "sk-test")
    monkeypatch.setenv("CREDIBLE_LLM_ENDPOINT", "http://127.0.0.1:9/nothing-listens-here")
    failed = client.post("/score/demo/raju").json()

    for body in (plain, failed):
        body.pop("processing_time_ms")
    assert failed == plain
