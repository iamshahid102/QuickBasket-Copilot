"""Tests for the ticket triage bonus (R19 to R23)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

import copilot.config as config
from copilot.cli import main
from copilot.triage import TicketTriage, apply_priority_rules, triage_message
from tests.fakes import FakeChatModel

CATEGORIES = [
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
]
PRIORITIES = ["low", "normal", "high", "urgent"]
LANGUAGES = ["english", "urdu", "roman_urdu", "mixed"]


def _data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "category": "refund",
        "priority": "high",
        "language": "roman_urdu",
        "summary": "Refund request",
        "needs_human": False,
    }
    data.update(overrides)
    return data


def _triage(**overrides: Any) -> TicketTriage:
    return TicketTriage(**_data(**overrides))


# R19: the shape and the model call


def test_R19a_fields_and_allowed_values() -> None:
    assert set(TicketTriage.model_fields) == {
        "category",
        "priority",
        "language",
        "order_id",
        "summary",
        "needs_human",
    }
    result = TicketTriage(**_data())
    assert result.category == "refund"
    assert result.priority == "high"
    assert result.language == "roman_urdu"
    assert result.order_id is None
    assert result.summary == "Refund request"
    assert result.needs_human is False

    for category in CATEGORIES:
        assert TicketTriage(**_data(category=category)).category == category
    for priority in PRIORITIES:
        assert TicketTriage(**_data(priority=priority)).priority == priority
    for language in LANGUAGES:
        assert TicketTriage(**_data(language=language)).language == language

    for field, value in [
        ("category", "billing"),
        ("priority", "critical"),
        ("language", "french"),
    ]:
        with pytest.raises(ValidationError):
            TicketTriage(**_data(**{field: value}))


def test_R19b_triage_calls_the_model_once() -> None:
    model = FakeChatModel(
        replies=[
            _data(
                category="order_status",
                priority="normal",
                language="english",
                summary="Order status question",
            )
        ]
    )

    result = triage_message("Where is my order QB-1005?", model)

    assert len(model.received) == 1
    assert isinstance(result, TicketTriage)
    assert result.category == "order_status"


def test_R19c_triage_command_prints_the_result(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    model = FakeChatModel(
        replies=[
            _data(
                category="product_question",
                priority="low",
                language="english",
                summary="Asks about basmati rice",
                needs_human=False,
            )
        ]
    )
    monkeypatch.setattr(config, "get_model", lambda: model)

    code = main(["triage", "Do you have basmati rice?"])
    out = capsys.readouterr().out

    assert code == 0
    assert len(model.received) == 1
    assert "Category: product_question" in out
    assert "Priority: low" in out
    assert "Language: english" in out
    assert "Order ID: none" in out
    assert "Summary: Asks about basmati rice" in out
    assert "Needs human: False" in out


def test_R19d_normal_message_is_left_as_the_model_said() -> None:
    model = FakeChatModel(
        replies=[
            _data(
                category="product_question",
                priority="low",
                language="english",
                summary="Asks about basmati rice",
                needs_human=False,
            )
        ]
    )

    result = triage_message("Do you have basmati rice?", model)

    assert result == TicketTriage(
        category="product_question",
        priority="low",
        language="english",
        order_id=None,
        summary="Asks about basmati rice",
        needs_human=False,
    )


# R20: the order ID


def test_R20a_missed_id_is_taken_from_the_message() -> None:
    result = apply_priority_rules(
        _triage(order_id=None, summary="Order not delivered yet"),
        "Mera order QB 1017 abhi tak nahi aaya",
    )

    assert result.order_id == "QB-1017"


def test_R20b_model_id_is_put_in_standard_form() -> None:
    result = apply_priority_rules(
        _triage(order_id="qb1017", summary="Order not delivered yet"),
        "My order has not arrived",
    )

    assert result.order_id == "QB-1017"


def test_R20c_bad_model_id_is_replaced_or_dropped() -> None:
    with_message_id = apply_priority_rules(
        _triage(order_id="1017"),
        "Mera order QB-1017 abhi tak nahi aaya",
    )
    without_message_id = apply_priority_rules(
        _triage(order_id="1017"),
        "My order has not arrived",
    )

    assert with_message_id.order_id == "QB-1017"
    assert without_message_id.order_id is None


def test_R20d_no_id_anywhere_is_none() -> None:
    result = apply_priority_rules(
        _triage(order_id=None),
        "My order has not arrived",
    )

    assert result.order_id is None
