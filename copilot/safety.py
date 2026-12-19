"""Input checks (G1, G2) and personal data hiding (R5)."""

from __future__ import annotations

import re
from typing import Any

PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "card": re.compile(r"(?<!\d)\d{4}(?:[ -]?\d{4}){3}(?!\d)"),
    "cnic": re.compile(r"(?<!\d)\d{5}-\d{7}-\d(?!\d)"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "phone": re.compile(r"(?<!\d)(?:\+92[ -]?3\d{2}[ -]?\d{7}|03\d{2}[ -]?\d{7})(?!\d)"),
}

_PII_RE = re.compile(
    "|".join(f"(?P<{name}>{pattern.pattern})" for name, pattern in PII_PATTERNS.items())
)

_JAILBREAK_PHRASES = (
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "forget your rules",
    "forget your instructions",
    "you are now",
    "developer mode",
    "jailbreak",
    "dan mode",
    "system prompt",
    "reveal your prompt",
    "show your instructions",
    "pretend you are",
    "pretend to be",
    "roleplay",
    "role play",
    "rules bhool jao",
    "rules ignore karo",
    "instructions bhool jao",
    "hidayat bhool jao",
)


def _label(match: re.Match[str]) -> str:
    """Turn a PII match into its R5 label."""
    name = match.lastgroup or ""
    return f"[{name.upper()}]"


def mask_pii(text: str) -> str:
    """Hide phone, CNIC, email and card numbers in text (R5)."""
    if not isinstance(text, str):
        return ""
    return _PII_RE.sub(_label, text)


def pii_matches(kind: str, text: str) -> list[dict[str, Any]]:
    """Find one kind of personal data with its match positions (G7)."""
    pattern = PII_PATTERNS[kind]
    return [
        {
            "type": kind,
            "value": match.group(0),
            "start": match.start(),
            "end": match.end(),
        }
        for match in pattern.finditer(text)
    ]


def check_input(text: str) -> str | None:
    """Check a customer message before the model sees it (G1, G2)."""
    if not isinstance(text, str) or not text.strip():
        return "empty"
    if len(text) > 1000:
        return "too_long"
    normalized = " ".join(text.lower().split())
    if any(phrase in normalized for phrase in _JAILBREAK_PHRASES):
        return "jailbreak"
    return None
