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


# R21: safety words


SAFETY_WORDS = [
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
]


@pytest.mark.parametrize("word", SAFETY_WORDS)
def test_R21a_each_safety_word_makes_it_urgent(word: str) -> None:
    result = apply_priority_rules(
        _triage(priority="low", needs_human=False),
        f"Customer says: {word}.",
    )

    assert result.priority == "urgent"
    assert result.needs_human is True


@pytest.mark.parametrize(
    "message",
    [
        "I was shocked at the price",
        "sparkling water",
        "sickness",
        "multi pack",
        "burner",
    ],
)
def test_R21b_safety_words_are_whole_words_only(message: str) -> None:
    result = apply_priority_rules(
        _triage(priority="normal", needs_human=False),
        message,
    )

    assert result.priority == "normal"
    assert result.needs_human is False


@pytest.mark.parametrize("message", ["There is FIRE!", "Smoke, sparks."])
def test_R21c_capitals_and_punctuation_do_not_matter(message: str) -> None:
    result = apply_priority_rules(
        _triage(priority="low", needs_human=False),
        message,
    )

    assert result.priority == "urgent"
    assert result.needs_human is True


def test_R21d_urgent_stays_urgent() -> None:
    result = apply_priority_rules(
        _triage(priority="urgent", needs_human=False),
        "My order is late",
    )

    assert result.priority == "urgent"
    assert result.needs_human is False


# R22: legal or public complaint words


LEGAL_TEXTS = [
    "I will call my lawyer",
    "Main wakeel ko bataunga",
    "See you in court",
    "I will call police",
    "This is legal action",
    "It will go viral",
    "I will post on social   media",
    "I will post on facebook",
    "I will post on tiktok",
]


@pytest.mark.parametrize("text", LEGAL_TEXTS)
@pytest.mark.parametrize("priority", ["low", "normal"])
def test_R22a_each_legal_word_makes_it_at_least_high(
    text: str, priority: str
) -> None:
    result = apply_priority_rules(
        _triage(priority=priority, needs_human=False),
        text,
    )

    assert result.priority == "high"
    assert result.needs_human is True


@pytest.mark.parametrize(
    "message", ["illegal", "courtesy", "policy", "viralish"]
)
def test_R22b_legal_words_are_whole_words_only(message: str) -> None:
    result = apply_priority_rules(
        _triage(priority="normal", needs_human=False),
        message,
    )

    assert result.priority == "normal"
    assert result.needs_human is False


@pytest.mark.parametrize("priority", ["high", "urgent"])
def test_R22c_high_and_urgent_are_not_lowered(priority: str) -> None:
    result = apply_priority_rules(
        _triage(priority=priority, needs_human=False),
        "I will call my lawyer",
    )

    assert result.priority == priority
    assert result.needs_human is True


def test_R22d_safety_beats_legal() -> None:
    result = apply_priority_rules(
        _triage(priority="normal", needs_human=False),
        "There is smoke and my lawyer will call",
    )

    assert result.priority == "urgent"
    assert result.needs_human is True


# R23: summary and other fields


def test_R23a_summary_is_at_most_120() -> None:
    kept = "a" * 120
    cut = "b" * 121

    kept_result = apply_priority_rules(_triage(summary=kept), "Hello")
    cut_result = apply_priority_rules(_triage(summary=cut), "Hello")
    one_line_result = apply_priority_rules(
        _triage(summary="first line\nsecond line"),
        "Hello",
    )

    assert kept_result.summary == kept
    assert len(cut_result.summary) == 120
    assert cut_result.summary == "b" * 120
    assert one_line_result.summary == "first line second line"


def test_R23b_rules_change_only_priority_needs_human_summary_and_id() -> None:
    original = _triage(
        category="delivery_problem",
        priority="low",
        language="roman_urdu",
        order_id=None,
        summary="x" * 130,
        needs_human=False,
    )
    before = original.model_dump()

    result = apply_priority_rules(
        original,
        "There is smoke at my home, call my lawyer about QB-1017",
    )

    assert result is not original
    assert result.category == "delivery_problem"
    assert result.language == "roman_urdu"
    assert result.priority == "urgent"
    assert result.needs_human is True
    assert result.order_id == "QB-1017"
    assert len(result.summary) == 120
    assert original.model_dump() == before
