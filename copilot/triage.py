"""Ticket triage helpers for the bonus feature (R19 to R23)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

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


def apply_priority_rules(triage: TicketTriage, text: str) -> TicketTriage:
    """Return a new result after the plain-Python rules (R20 to R23)."""
    raise NotImplementedError("apply_priority_rules is built in Task 4")


def triage_message(text: str, model: Any) -> TicketTriage:
    """Ask the model for one triage result, then apply the rules (R19)."""
    raise NotImplementedError("triage_message is built in Task 5")
