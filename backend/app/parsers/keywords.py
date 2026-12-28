from __future__ import annotations

"""
Whole-word narration matching.

Plain substring checks misread common narrations: "rent" is inside "TORRENT",
"vi" inside "SERVICE", "emi" inside "CHEMIST". Short keywords must therefore
not touch another letter; longer ones are distinctive enough to match anywhere.
"""

from collections.abc import Iterable
import re

_WHOLE_WORD_MAX_LENGTH = 5


def compile_keywords(keywords: Iterable[str]) -> re.Pattern[str]:
    parts: list[str] = []
    for keyword in keywords:
        text = keyword.strip().lower()
        escaped = re.escape(text)
        if len(text) <= _WHOLE_WORD_MAX_LENGTH and text.isalpha():
            escaped = rf"(?<![a-z]){escaped}(?![a-z])"
        parts.append(escaped)
    return re.compile("|".join(parts), flags=re.IGNORECASE)
