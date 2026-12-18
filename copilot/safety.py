"""Personal data hiding (R5). Input checks are added in Feature 3."""

from __future__ import annotations

import re

_PII_RE = re.compile(
    r"(?P<card>(?<!\d)\d{4}(?:[ -]?\d{4}){3}(?!\d))"
    r"|(?P<cnic>(?<!\d)\d{5}-\d{7}-\d(?!\d))"
    r"|(?P<email>[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})"
    r"|(?P<phone>(?<!\d)(?:\+92[ -]?3\d{2}[ -]?\d{7}|03\d{2}[ -]?\d{7})(?!\d))"
)


def _label(match: re.Match[str]) -> str:
    if match.group("card") is not None:
        return "[CARD]"
    if match.group("cnic") is not None:
        return "[CNIC]"
    if match.group("email") is not None:
        return "[EMAIL]"
    return "[PHONE]"


def mask_pii(text: str) -> str:
    """Hide phone, CNIC, email and card numbers in text (R5)."""
    if not isinstance(text, str):
        return ""
    return _PII_RE.sub(_label, text)
