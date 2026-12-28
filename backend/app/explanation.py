"""An LLM may reword the explanation. It never sees the statement and never touches the score.

Its text is used only if it adds no number and no promise. Anything else, a failed call
included, leaves the original explanation in place.
"""

from __future__ import annotations

import asyncio
import http.client
import json
import logging
import os
import re
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

DEFAULT_ENDPOINT = "https://api.openai.com/v1/chat/completions"
DEFAULT_MODEL = "gpt-4.1-mini"
DEFAULT_TIMEOUT_SECONDS = 8
INSTRUCTIONS = (
    "Reword this explanation of a credit score in simple, kind English for someone who has never had a loan. "
    "Keep every fact and copy every number exactly. Add nothing: no advice, no promise, no opinion, no markdown."
)
FAILURES = (KeyError, IndexError, TypeError, ValueError, OSError, http.client.HTTPException)

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_PROMISE = re.compile(r"guarant|approv|sanction|eligib|qualif|you will (?:get|receive)", re.IGNORECASE)


def _config() -> dict[str, str | float] | None:
    enabled = os.getenv("CREDIBLE_LLM_ORCHESTRATION", "").strip().lower() in {"1", "true", "yes", "on"}
    key = os.getenv("CREDIBLE_LLM_API_KEY", "").strip()
    if not enabled or not key:
        return None
    try:
        timeout = float(os.getenv("CREDIBLE_LLM_TIMEOUT_SECONDS", "") or DEFAULT_TIMEOUT_SECONDS)
    except ValueError:
        timeout = DEFAULT_TIMEOUT_SECONDS
    return {
        "key": key,
        "endpoint": os.getenv("CREDIBLE_LLM_ENDPOINT", "").strip() or DEFAULT_ENDPOINT,
        "model": os.getenv("CREDIBLE_LLM_MODEL", "").strip() or DEFAULT_MODEL,
        "timeout": max(2.0, min(30.0, timeout)),
    }


def status() -> dict[str, str]:
    config = _config()
    return {
        "score": "scorecard",
        "explanation": "reworded by an LLM, checked against the facts" if config else "written from the facts",
        "model": str(config["model"]) if config else "none",
    }


def _ask(config: dict[str, str | float], text: str) -> str:
    request = urllib.request.Request(
        str(config["endpoint"]),
        data=json.dumps(
            {
                "model": config["model"],
                "temperature": 0.2,
                "messages": [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": text}],
            }
        ).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {config['key']}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=float(config["timeout"])) as response:
        return " ".join(json.loads(response.read())["choices"][0]["message"]["content"].split())


def _numbers(text: str) -> set[str]:
    return {number.replace(",", "") for number in _NUMBER.findall(text)}


def problem_with(reworded: str, original: str) -> str | None:
    """Why this text may not be shown, or None when it says the same as the original."""
    if _numbers(reworded) != _numbers(original):
        return "its numbers differ from the facts"
    if _PROMISE.search(reworded):
        return "it makes a promise"
    if not 0.4 * len(original) <= len(reworded) <= 1.6 * len(original):
        return "its length is off"
    return None


def _failure(error: Exception) -> str:
    """Name the failure without the provider's message, which can quote the API key."""
    if not isinstance(error, urllib.error.HTTPError):
        return type(error).__name__
    try:
        details = json.loads(error.read())["error"]
        return f"HTTP {error.code} {details.get('code') or details.get('type')}"
    except (AttributeError, *FAILURES):
        return f"HTTP {error.code}"


async def reword(explanation: str) -> str:
    config = _config()
    if config is None:
        return explanation
    # The first sentence is shown by itself on the result page, so it stays as written.
    first, _, rest = explanation.partition(". ")
    try:
        reworded = await asyncio.to_thread(_ask, config, rest)
    except FAILURES as error:
        logger.warning("Explanation not reworded, the LLM call failed: %s", _failure(error))
        return explanation
    problem = problem_with(reworded, rest)
    if problem:
        logger.warning("Explanation not reworded: %s", problem)
        return explanation
    return f"{first}. {reworded}"
