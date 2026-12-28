from __future__ import annotations

import asyncio
import http.client
import json
import logging
import os
import urllib.error
import urllib.request
from typing import Any

from .schemas import AgentScoreOutput, BorrowerSignalInput, ComplianceAgentOutput, GSTSignal

logger = logging.getLogger(__name__)

PROHIBITED_SIGNALS = {"religion", "caste", "gender", "political_affiliation"}
LLM_TRUE_VALUES = {"1", "true", "yes", "on"}
DEFAULT_LLM_ENDPOINT = "https://api.openai.com/v1/chat/completions"
DEFAULT_LLM_MODEL = "gpt-4.1-mini"
DEFAULT_LLM_TIMEOUT_SECONDS = 14
# Neutral value for a signal the applicant's data does not show.
UNOBSERVED = 0.5


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _clamp_score(score: float) -> int:
    return int(round(max(0.0, min(100.0, score))))


def _ratio(value: float, target: float) -> float:
    if target <= 0:
        return 0.0
    return _clamp01(value / target)


def _inverse_ratio(value: float, threshold: float) -> float:
    if threshold <= 0:
        return 0.0
    return _clamp01(1.0 - (value / threshold))


def _trend_score(trend_pct: float, worst: float = -30.0, best: float = 25.0) -> float:
    if best <= worst:
        return 0.0
    return _clamp01((trend_pct - worst) / (best - worst))


def _band_score(value: float, low: float, high: float, hard_upper: float) -> float:
    if value < 0:
        return 0.0
    if low <= value <= high:
        return 1.0
    if value < low:
        return _clamp01(value / max(low, 1e-6))
    if value >= hard_upper:
        return 0.0
    return _clamp01(1.0 - ((value - high) / max(hard_upper - high, 1e-6)))


def _or_neutral(value: float | None) -> float:
    return UNOBSERVED if value is None else value


def _confidence_from_quality(data_quality: float) -> str:
    if data_quality >= 0.78:
        return "high"
    if data_quality >= 0.55:
        return "medium"
    return "low"


def _income_proof_score(proof_type: str) -> float:
    mapping = {
        "salary_slip": 1.0,
        "bank_statement": 0.95,
        "invoice": 0.9,
        "self_declared": 0.55,
    }
    return mapping.get(proof_type, 0.7)


def _gst_quality(gst: GSTSignal | None) -> float:
    if not gst or not gst.is_applicable:
        return 0.8
    filing_score = gst.filing_consistency_score
    missed_filings_score = _inverse_ratio(gst.missed_filings_last_12m, 6)
    trend_score = _trend_score(gst.revenue_trend_pct, worst=-20, best=20)
    return _clamp01((filing_score * 0.55) + (missed_filings_score * 0.25) + (trend_score * 0.2))


async def income_stability_agent(payload: BorrowerSignalInput) -> AgentScoreOutput:
    await asyncio.sleep(0.05)
    upi = payload.upi
    gst = payload.gst
    employment = payload.employment

    upi_frequency_score = _ratio(upi.transaction_frequency_per_month, 160)
    upi_history_score = _ratio(upi.months_of_history, 24)
    work_tenure_score = (
        UNOBSERVED
        if employment.months_in_current_work is None
        else _ratio(employment.months_in_current_work, 60)
    )
    proof_score = _income_proof_score(employment.income_proof_type)
    gst_score = _gst_quality(gst)

    quality = _clamp01(
        (upi.regularity_score * 0.22)
        + (upi_frequency_score * 0.16)
        + (upi_history_score * 0.1)
        + (upi.merchant_diversity_score * 0.1)
        + (employment.income_stability_score * 0.22)
        + (work_tenure_score * 0.1)
        + (proof_score * 0.05)
        + (gst_score * 0.05)
    )

    penalties = 0.0
    flags: list[str] = []
    if upi.monthly_volume_trend_pct < -10:
        penalties += min(0.12, abs(upi.monthly_volume_trend_pct + 10) / 120)
        flags.append("UPI transaction volume trend is declining")
    if employment.income_proof_type == "self_declared":
        penalties += 0.08
        flags.append("Income proof is self-declared")
    if gst and gst.is_applicable:
        missed_penalty = min(0.22, gst.missed_filings_last_12m * 0.03)
        penalties += missed_penalty
        if gst.missed_filings_last_12m > 0:
            flags.append(f"{gst.missed_filings_last_12m} missed GST filing(s) in last 12 months")
        if gst.revenue_trend_pct < -15:
            penalties += 0.05
            flags.append("GST-reported revenue trend is strongly negative")

    final_quality = _clamp01(quality - penalties)
    score = _clamp_score(final_quality * 100)
    confidence = _confidence_from_quality((final_quality * 0.8) + (upi_history_score * 0.2))

    return AgentScoreOutput(
        score=score,
        confidence=confidence,
        reasoning=(
            "Income stability blends UPI consistency, historical depth, work tenure, income proof quality, "
            "and GST behavior when applicable."
        ),
        flags=flags,
    )


async def repayment_behaviour_agent(payload: BorrowerSignalInput) -> AgentScoreOutput:
    await asyncio.sleep(0.05)
    rent = payload.rent
    utilities = payload.utilities
    emi_ratio = payload.existing_emi_on_time_ratio

    utility_ratios = [
        ratio
        for ratio in (utilities.electricity_on_time_ratio, utilities.water_on_time_ratio)
        if ratio is not None
    ]
    utility_score = sum(utility_ratios) / len(utility_ratios) if utility_ratios else UNOBSERVED
    rent_on_time_score = rent.on_time_payment_ratio if rent else UNOBSERVED
    tenancy_score = _ratio(rent.tenancy_months, 36) if rent else UNOBSERVED
    gap_score = _inverse_ratio(rent.longest_gap_months, 6) if rent else UNOBSERVED
    late_payment_score = _inverse_ratio(rent.late_payments_last_24m, 10) if rent else UNOBSERVED
    unobserved_weight = (
        (0.0 if rent else 0.58)
        + (0.0 if utility_ratios else 0.22)
        + (0.2 if emi_ratio is None else 0.0)
    )

    quality = _clamp01(
        (rent_on_time_score * 0.36)
        + (utility_score * 0.22)
        + (_or_neutral(emi_ratio) * 0.2)
        + (tenancy_score * 0.1)
        + (gap_score * 0.07)
        + (late_payment_score * 0.05)
    )

    penalties = 0.0
    flags: list[str] = []
    if rent and rent.longest_gap_months >= 2:
        penalties += min(0.2, (rent.longest_gap_months - 1) * 0.04)
        flags.append(f"Rental payment gap of {rent.longest_gap_months} month(s) observed")
    if rent and rent.late_payments_last_24m > 0:
        penalties += min(0.16, rent.late_payments_last_24m * 0.02)
        flags.append(f"{rent.late_payments_last_24m} late rent payment(s) in 24 months")
    if emi_ratio is not None and emi_ratio < 0.85:
        penalties += min(0.15, (0.85 - emi_ratio) * 0.8)
        flags.append("Existing EMI repayment ratio is below preferred threshold")
    if unobserved_weight >= 1:
        flags.append("No rent, utility or EMI payments were available to assess repayment")

    final_quality = _clamp01(quality - penalties)
    score = _clamp_score(final_quality * 100)
    confidence = _confidence_from_quality(
        (final_quality * 0.75)
        + (_ratio(utilities.payment_months_observed, 24) * 0.25)
        - (unobserved_weight * 0.3)
    )

    return AgentScoreOutput(
        score=score,
        confidence=confidence,
        reasoning=(
            "Repayment behavior is driven by rent timeliness, utility bill discipline, EMI consistency, "
            "and payment-gap risk."
        ),
        flags=flags,
    )


async def lifestyle_risk_agent(payload: BorrowerSignalInput) -> AgentScoreOutput:
    await asyncio.sleep(0.05)
    mobile = payload.mobile
    upi = payload.upi

    safe_app_score = 1 - _or_neutral(mobile.risky_app_usage_score)
    recharge_regularity_score = UNOBSERVED if mobile.recharge_frequency_per_month is None else _band_score(
        mobile.recharge_frequency_per_month,
        low=0.8,
        high=2.5,
        hard_upper=8.0,
    )
    data_usage_score = UNOBSERVED if mobile.monthly_data_usage_gb is None else _band_score(
        mobile.monthly_data_usage_gb,
        low=4.0,
        high=50.0,
        hard_upper=180.0,
    )

    quality = _clamp01(
        (_or_neutral(mobile.consistency_score) * 0.25)
        + (_or_neutral(mobile.finance_app_usage_score) * 0.2)
        + (safe_app_score * 0.25)
        + (upi.merchant_diversity_score * 0.15)
        + (recharge_regularity_score * 0.1)
        + (data_usage_score * 0.05)
    )

    penalties = 0.0
    flags: list[str] = []
    if mobile.risky_app_usage_score is not None and mobile.risky_app_usage_score > 0.6:
        penalties += min(0.2, (mobile.risky_app_usage_score - 0.6) * 0.6)
        flags.append("Elevated risky app usage pattern detected")
    if mobile.consistency_score is not None and mobile.consistency_score < 0.4:
        penalties += 0.08
        flags.append("Mobile recharge behavior appears inconsistent")

    final_quality = _clamp01(quality - penalties)
    score = _clamp_score(final_quality * 100)
    confidence = _confidence_from_quality((final_quality * 0.8) + (_ratio(upi.months_of_history, 24) * 0.2))

    return AgentScoreOutput(
        score=score,
        confidence=confidence,
        reasoning=(
            "Lifestyle score evaluates digital consistency, app-risk exposure, spending diversity, "
            "and recharge/data usage regularity."
        ),
        flags=flags,
    )


async def compliance_and_fraud_agent(payload: BorrowerSignalInput) -> ComplianceAgentOutput:
    await asyncio.sleep(0.05)
    flags: list[str] = []
    severity = 0

    sensitive_keys = {k.strip().lower() for k in payload.declared_attributes}
    prohibited_found = sorted(PROHIBITED_SIGNALS.intersection(sensitive_keys))
    if prohibited_found:
        severity += 5
        flags.append(
            "Prohibited sensitive attributes present in input: " + ", ".join(prohibited_found)
        )

    if payload.employment.monthly_income_inr > 200_000 and payload.upi.average_transaction_value_inr < 400:
        severity += 2
        flags.append("Declared income appears inconsistent with transaction behavior")

    if payload.gst and payload.gst.is_applicable:
        if payload.gst.missed_filings_last_12m >= 4:
            severity += 2
            flags.append("High GST filing irregularity detected")
        elif payload.gst.missed_filings_last_12m >= 2:
            severity += 1
            flags.append("Moderate GST filing irregularity detected")

    electricity_ratio = payload.utilities.electricity_on_time_ratio
    if (
        payload.rent
        and payload.rent.longest_gap_months >= 4
        and electricity_ratio is not None
        and electricity_ratio < 0.6
    ):
        severity += 2
        flags.append("Multiple repayment stress indicators detected")

    emi_ratio = payload.existing_emi_on_time_ratio
    if emi_ratio is not None and emi_ratio < 0.75:
        severity += 2
        flags.append("Severe EMI repayment stress detected")

    risky_app_usage = payload.mobile.risky_app_usage_score
    if risky_app_usage is not None and risky_app_usage > 0.75:
        severity += 1
        flags.append("Very high risky app usage pattern detected")

    if severity >= 5:
        fraud_risk = "high"
    elif severity >= 2:
        fraud_risk = "medium"
    else:
        fraud_risk = "low"

    rbi_compliant = not prohibited_found
    return ComplianceAgentOutput(
        rbi_compliant=rbi_compliant,
        fraud_risk=fraud_risk,
        flags=flags,
        notes=(
            "Compliance checks evaluate RBI-sensitive attribute usage and cross-signal consistency. "
            "Higher severity indicates stronger review requirement."
        ),
    )


# Kept out of the flags on purpose: flags lower the score and are shown as risk factors,
# and a failed LLM call says nothing about the borrower.
FALLBACK_NOTE = "Scored by the built-in rules because the LLM was unavailable."
LLM_FAILURES = (
    KeyError,
    TypeError,
    ValueError,  # includes invalid JSON and failed validation
    OSError,  # includes timeouts, HTTP errors and dropped connections
    http.client.HTTPException,
)


def _env_enabled(name: str) -> bool:
    raw_value = os.getenv(name, "")
    return raw_value.strip().lower() in LLM_TRUE_VALUES


def _llm_runtime_config() -> dict[str, str | int | bool]:
    llm_requested = _env_enabled("CREDIBLE_LLM_ORCHESTRATION")
    api_key = os.getenv("CREDIBLE_LLM_API_KEY", "").strip()
    api_key_present = len(api_key) > 0
    model = os.getenv("CREDIBLE_LLM_MODEL", DEFAULT_LLM_MODEL).strip() or DEFAULT_LLM_MODEL
    endpoint = os.getenv("CREDIBLE_LLM_ENDPOINT", DEFAULT_LLM_ENDPOINT).strip() or DEFAULT_LLM_ENDPOINT
    timeout_raw = os.getenv("CREDIBLE_LLM_TIMEOUT_SECONDS", str(DEFAULT_LLM_TIMEOUT_SECONDS)).strip()
    try:
        timeout_seconds = int(timeout_raw)
    except ValueError:
        timeout_seconds = DEFAULT_LLM_TIMEOUT_SECONDS
    timeout_seconds = max(5, min(90, timeout_seconds))

    llm_enabled = llm_requested and api_key_present
    mode = "llm_parallel" if llm_enabled else "rules_parallel"

    return {
        "mode": mode,
        "llm_requested": llm_requested,
        "llm_enabled": llm_enabled,
        "api_key_present": api_key_present,
        "model": model,
        "endpoint": endpoint,
        "timeout_seconds": timeout_seconds,
    }


def get_orchestration_status() -> dict[str, str | int | bool | list[str]]:
    config = _llm_runtime_config()
    return {
        "mode": str(config["mode"]),
        "llm_requested": bool(config["llm_requested"]),
        "llm_enabled": bool(config["llm_enabled"]),
        "api_key_present": bool(config["api_key_present"]),
        "model": str(config["model"]),
        "endpoint": str(config["endpoint"]),
        "timeout_seconds": int(config["timeout_seconds"]),
        "parallel_agents": ["income", "repayment", "lifestyle", "compliance"],
    }


def _strip_json_fences(content: str) -> str:
    trimmed = content.strip()
    if not trimmed.startswith("```"):
        return trimmed
    lines = [line for line in trimmed.splitlines() if line.strip() != "```"]
    if lines and lines[0].strip().lower() in {"json", "```json"}:
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _chat_completion_json(
    *,
    endpoint: str,
    api_key: str,
    model: str,
    timeout_seconds: int,
    system_prompt: str,
    user_prompt: str,
) -> dict[str, Any]:
    request_payload = {
        "model": model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    encoded_body = json.dumps(request_payload).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=encoded_body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        raw_response = response.read().decode("utf-8")
    response_body = json.loads(raw_response)
    choices = response_body.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("LLM response did not include choices.")

    first_choice = choices[0]
    if not isinstance(first_choice, dict):
        raise ValueError("LLM response choice was not a dictionary.")
    message = first_choice.get("message")
    if not isinstance(message, dict):
        raise ValueError("LLM response did not include a message object.")
    content = message.get("content")

    if isinstance(content, list):
        text_parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                part = item.get("text")
                if isinstance(part, str):
                    text_parts.append(part)
        content = "".join(text_parts).strip()

    if not isinstance(content, str) or len(content.strip()) == 0:
        raise ValueError("LLM response did not include JSON content.")

    return json.loads(_strip_json_fences(content))


def _scoring_prompt(agent_name: str, payload: BorrowerSignalInput) -> str:
    serialized_payload = json.dumps(payload.model_dump(mode="json"), ensure_ascii=True)
    return (
        f"You are the {agent_name} specialist in a parallel credit-risk orchestration pipeline for Indian "
        "credit-invisible borrowers. Score only from the given payload. A null value means the signal was not "
        "observed: treat it as neutral, not as bad behaviour.\n\n"
        "Return strict JSON with keys: score (0-100 integer), confidence (high|medium|low), reasoning (>=10 chars), "
        "flags (array of short strings).\n"
        "Do not add markdown. Do not include extra keys.\n\n"
        f"Borrower payload:\n{serialized_payload}"
    )


def _compliance_prompt(payload: BorrowerSignalInput) -> str:
    serialized_payload = json.dumps(payload.model_dump(mode="json"), ensure_ascii=True)
    return (
        "You are the Compliance and Fraud specialist in a parallel credit-risk orchestration pipeline for Indian "
        "digital lending.\n\n"
        "Return strict JSON with keys: rbi_compliant (boolean), fraud_risk (low|medium|high), "
        "flags (array of short strings), notes (>=5 chars).\n"
        "Treat these as prohibited sensitive attributes if present in declared_attributes keys: religion, caste, "
        "gender, political_affiliation.\n"
        "Do not add markdown. Do not include extra keys.\n\n"
        f"Borrower payload:\n{serialized_payload}"
    )


async def _llm_income_agent(
    payload: BorrowerSignalInput,
    *,
    endpoint: str,
    api_key: str,
    model: str,
    timeout_seconds: int,
) -> AgentScoreOutput:
    llm_output = await asyncio.to_thread(
        _chat_completion_json,
        endpoint=endpoint,
        api_key=api_key,
        model=model,
        timeout_seconds=timeout_seconds,
        system_prompt="You are a precise financial risk scoring assistant.",
        user_prompt=_scoring_prompt("Income Stability", payload),
    )
    return AgentScoreOutput.model_validate(llm_output)


async def _llm_repayment_agent(
    payload: BorrowerSignalInput,
    *,
    endpoint: str,
    api_key: str,
    model: str,
    timeout_seconds: int,
) -> AgentScoreOutput:
    llm_output = await asyncio.to_thread(
        _chat_completion_json,
        endpoint=endpoint,
        api_key=api_key,
        model=model,
        timeout_seconds=timeout_seconds,
        system_prompt="You are a precise financial risk scoring assistant.",
        user_prompt=_scoring_prompt("Repayment Behaviour", payload),
    )
    return AgentScoreOutput.model_validate(llm_output)


async def _llm_lifestyle_agent(
    payload: BorrowerSignalInput,
    *,
    endpoint: str,
    api_key: str,
    model: str,
    timeout_seconds: int,
) -> AgentScoreOutput:
    llm_output = await asyncio.to_thread(
        _chat_completion_json,
        endpoint=endpoint,
        api_key=api_key,
        model=model,
        timeout_seconds=timeout_seconds,
        system_prompt="You are a precise financial risk scoring assistant.",
        user_prompt=_scoring_prompt("Lifestyle Risk", payload),
    )
    return AgentScoreOutput.model_validate(llm_output)


async def _llm_compliance_agent(
    payload: BorrowerSignalInput,
    *,
    endpoint: str,
    api_key: str,
    model: str,
    timeout_seconds: int,
) -> ComplianceAgentOutput:
    llm_output = await asyncio.to_thread(
        _chat_completion_json,
        endpoint=endpoint,
        api_key=api_key,
        model=model,
        timeout_seconds=timeout_seconds,
        system_prompt="You are a precise compliance and fraud-control assistant.",
        user_prompt=_compliance_prompt(payload),
    )
    return ComplianceAgentOutput.model_validate(llm_output)


def _failure_reason(error: Exception) -> str:
    """Name the failure for the logs, without the provider's message, which can quote the API key."""
    if not isinstance(error, urllib.error.HTTPError):
        return type(error).__name__
    try:
        details = json.loads(error.read())["error"]
        return f"HTTP {error.code} {details.get('code') or details.get('type')}"
    except (AttributeError, KeyError, TypeError, ValueError, OSError):
        return f"HTTP {error.code}"


def _log_failure(agent_name: str, error: Exception) -> None:
    logger.warning("LLM call for the %s agent failed: %s. Using rules.", agent_name, _failure_reason(error))


async def _run_scoring_agent_with_fallback(
    payload: BorrowerSignalInput,
    *,
    agent_name: str,
    llm_enabled: bool,
    llm_config: dict[str, str | int | bool],
    llm_runner: Any,
    rules_runner: Any,
) -> AgentScoreOutput:
    if not llm_enabled:
        return await rules_runner(payload)

    try:
        return await llm_runner(
            payload,
            endpoint=str(llm_config["endpoint"]),
            api_key=str(os.getenv("CREDIBLE_LLM_API_KEY", "").strip()),
            model=str(llm_config["model"]),
            timeout_seconds=int(llm_config["timeout_seconds"]),
        )
    except LLM_FAILURES as error:
        _log_failure(agent_name, error)
        fallback = await rules_runner(payload)
        return fallback.model_copy(update={"reasoning": f"{fallback.reasoning} {FALLBACK_NOTE}"})


async def _run_compliance_agent_with_fallback(
    payload: BorrowerSignalInput,
    *,
    llm_enabled: bool,
    llm_config: dict[str, str | int | bool],
) -> ComplianceAgentOutput:
    if not llm_enabled:
        return await compliance_and_fraud_agent(payload)

    try:
        return await _llm_compliance_agent(
            payload,
            endpoint=str(llm_config["endpoint"]),
            api_key=str(os.getenv("CREDIBLE_LLM_API_KEY", "").strip()),
            model=str(llm_config["model"]),
            timeout_seconds=int(llm_config["timeout_seconds"]),
        )
    except LLM_FAILURES as error:
        _log_failure("compliance", error)
        fallback = await compliance_and_fraud_agent(payload)
        return fallback.model_copy(update={"notes": f"{fallback.notes} {FALLBACK_NOTE}"})


async def run_all_agents(payload: BorrowerSignalInput) -> dict[str, AgentScoreOutput | ComplianceAgentOutput]:
    llm_config = _llm_runtime_config()
    llm_enabled = bool(llm_config["llm_enabled"])
    income, repayment, lifestyle, compliance = await asyncio.gather(
        _run_scoring_agent_with_fallback(
            payload,
            agent_name="income",
            llm_enabled=llm_enabled,
            llm_config=llm_config,
            llm_runner=_llm_income_agent,
            rules_runner=income_stability_agent,
        ),
        _run_scoring_agent_with_fallback(
            payload,
            agent_name="repayment",
            llm_enabled=llm_enabled,
            llm_config=llm_config,
            llm_runner=_llm_repayment_agent,
            rules_runner=repayment_behaviour_agent,
        ),
        _run_scoring_agent_with_fallback(
            payload,
            agent_name="lifestyle",
            llm_enabled=llm_enabled,
            llm_config=llm_config,
            llm_runner=_llm_lifestyle_agent,
            rules_runner=lifestyle_risk_agent,
        ),
        _run_compliance_agent_with_fallback(
            payload,
            llm_enabled=llm_enabled,
            llm_config=llm_config,
        ),
    )
    return {
        "income": income,
        "repayment": repayment,
        "lifestyle": lifestyle,
        "compliance": compliance,
    }
