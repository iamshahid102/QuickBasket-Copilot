"""Ticket triage helpers for the bonus feature (R19 to R23)."""

from __future__ import annotations

import re
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from copilot.store import normalize_order_id

Category = Literal[
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
]
Priority = Literal["low", "normal", "high", "urgent"]
Language = Literal["english", "urdu", "roman_urdu", "mixed"]


class TicketTriage(BaseModel):
    """The fixed shape of one triage result (R19)."""

    category: Category
    priority: Priority
    language: Language
    order_id: str | None = None
    summary: str
    needs_human: bool


_SAFETY_WORDS = (
    "fire",
    "smoke",
    "spark",
    "sparks",
    "shock",
    "burn",
    "burnt",
    "poison",
    "poisoning",
    "vomit",
    "vomiting",
    "sick",
    "hospital",
    "aag",
    "dhuan",
    "dhuaan",
    "bimar",
    "bimaar",
    "ulti",
)
_LEGAL_WORDS = (
    "lawyer",
    "wakeel",
    "court",
    "police",
    "legal",
    "viral",
    "social media",
    "facebook",
    "tiktok",
)
_ORDER_ID_IN_TEXT_RE = re.compile(r"#?\s*QB[-\s]?\d{4}\b", re.IGNORECASE)


def _phrase_re(words: tuple[str, ...]) -> re.Pattern[str]:
    """Match whole words or phrases, with any capitals or extra spaces."""
    pieces = [
        r"\s+".join(re.escape(part) for part in word.split())
        for word in words
    ]
    return re.compile(r"\b(?:" + "|".join(pieces) + r")\b", re.IGNORECASE)


_SAFETY_RE = _phrase_re(_SAFETY_WORDS)
_LEGAL_RE = _phrase_re(_LEGAL_WORDS)
_TRIAGE_INSTRUCTIONS = (
    "Triage one QuickBasket support message. "
    "Use a category from order_status, refund, delivery_problem, product_question, "
    "complaint or other. Use a priority from low, normal, high or urgent. "
    "Use a language from english, urdu, roman_urdu or mixed. "
    "Put an order ID in the form QB-1001 when the message has one. "
    "Write a one-line summary. Set needs_human when a human must handle it."
)


def _first_order_id(text: str) -> str | None:
    """Return the first order ID in the message, in standard form (R20)."""
    match = _ORDER_ID_IN_TEXT_RE.search(text)
    if match is None:
        return None
    return normalize_order_id(match.group(0))


def _one_line(text: str) -> str:
    """Turn every new line in a summary into a space (R23)."""
    return text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")


def apply_priority_rules(triage: TicketTriage, text: str) -> TicketTriage:
    """Return a new result after the plain-Python rules (R20 to R23)."""
    priority = triage.priority
    needs_human = triage.needs_human

    if _SAFETY_RE.search(text):
        priority = "urgent"
        needs_human = True
    elif _LEGAL_RE.search(text):
        needs_human = True
        if priority in {"low", "normal"}:
            priority = "high"

    order_id = normalize_order_id(triage.order_id) or _first_order_id(text)
    summary = _one_line(triage.summary)[:120]

    return TicketTriage(
        category=triage.category,
        priority=priority,
        language=triage.language,
        order_id=order_id,
        summary=summary,
        needs_human=needs_human,
    )


def triage_message(text: str, model: Any) -> TicketTriage:
    """Ask the model for one triage result, then apply the rules (R19)."""
    structured = model.with_structured_output(TicketTriage)
    result = structured.invoke(
        [
            SystemMessage(content=_TRIAGE_INSTRUCTIONS),
            HumanMessage(content=text),
        ]
    )
    if isinstance(result, TicketTriage):
        triage = result
    else:
        triage = TicketTriage.model_validate(result)
    return apply_priority_rules(triage, text)
