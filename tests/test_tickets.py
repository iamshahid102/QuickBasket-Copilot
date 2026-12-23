"""Tests for Feature 6: ticket desk, handover and staff desk (T1 to T13)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from copilot.store import Store
from tests.fakes import FakeChatModel

TODAY = "2026-12-21"
TICKET_KEYS = {
    "ticket_id",
    "customer_id",
    "order_id",
    "category",
    "priority",
    "status",
    "reason",
    "summary",
    "chat_summary",
    "created_at",
    "updated_at",
    "staff_reply",
    "internal_note",
    "sku",
    "amount",
    "refund_reason",
}


def _tickets() -> Any:
    from copilot import tickets

    return tickets


def _desk(db_path: str | Path = ":memory:") -> Any:
    return _tickets().TicketDesk(str(db_path))


def _make_ticket(desk: Any, customer_id: str = "C-101") -> str:
    result = desk.create(customer_id, "not_found", "Test ticket")
    assert result["ok"] is True
    return result["ticket_id"]


def _triage_reply(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "category": "other",
        "priority": "normal",
        "language": "english",
        "order_id": None,
        "summary": "Triage summary",
        "needs_human": True,
    }
    data.update(overrides)
    return data


def _create_with_triage(
    desk: Any, model: Any, **kwargs: Any
) -> dict[str, Any]:
    return _tickets().create_with_triage(desk=desk, model=model, **kwargs)


def _read_logs(path: Path) -> list[dict[str, Any]]:
    assert path.is_file(), f"log file missing: {path}"
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


# --- SQLite saving (T1, X3) ---


def test_T1_tickets_saved_across_desks(tmp_path: Path) -> None:
    first_path = tmp_path / "first.db"
    second_path = tmp_path / "second.db"

    desk = _desk(first_path)
    created = desk.create(
        "C-101",
        "asked_for_human",
        "Customer asked for a human",
        order_id="QB-1001",
        chat_summary="Please call me on 0300-1234567",
    )
    assert created["ok"] is True
    assert created["ticket_id"] == "T-0001"
    original = desk.get("T-0001")
    assert original is not None

    reopened = _desk(first_path)
    assert reopened.get("T-0001") == original

    other = _desk(second_path)
    assert other.get("T-0001") is None

    memory_desk = _desk()
    assert memory_desk.get("T-0001") is None
    memory_created = memory_desk.create("C-101", "not_found", "Memory ticket")
    assert memory_created["ok"] is True
    assert memory_created["ticket_id"] == "T-0001"
    other_memory_desk = _desk()
    assert other_memory_desk.get("T-0001") is None


def test_T1_store_refunds_saved_across_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "store.db"
    store = Store(today=TODAY, db_path=str(db_path))
    first = store.issue_refund("QB-1001", "F-102", "damaged")
    assert first == {"ok": True, "refund_id": "RF-0001", "amount": 520}
    ticket = store.create_ticket("Phase 1 ticket", "other", "normal")
    assert ticket == {"ok": True, "ticket_id": "T-0001"}

    reopened = Store(today=TODAY, db_path=str(db_path))
    assert reopened.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1001",
            "sku": "F-102",
            "reason": "damaged",
            "amount": 520,
        }
    ]
    assert reopened.list_tickets() == [
        {
            "ticket_id": "T-0001",
            "summary": "Phase 1 ticket",
            "category": "other",
            "priority": "normal",
            "order_id": None,
        }
    ]
    second = reopened.issue_refund("QB-1001", "F-102", "damaged")
    assert second["ok"] is False
    assert second["error"]
    assert len(reopened.list_refunds()) == 1
    next_refund = reopened.issue_refund("QB-1001", "G-201", "damaged")
    assert next_refund["ok"] is True
    assert next_refund["refund_id"] == "RF-0002"
    assert next_refund["amount"] == 2350

    other = Store(today=TODAY, db_path=str(tmp_path / "other.db"))
    assert other.list_refunds() == []
    assert other.list_tickets() == []

    memory_store = Store(today=TODAY)
    assert memory_store.list_refunds() == []
    assert memory_store.list_tickets() == []
    memory_refund = memory_store.issue_refund("QB-1001", "F-102", "damaged")
    assert memory_refund["ok"] is True
    assert memory_refund["refund_id"] == "RF-0001"
    memory_store.create_ticket("Memory ticket", "other", "normal")
    fresh_memory_store = Store(today=TODAY)
    assert fresh_memory_store.list_refunds() == []
    assert fresh_memory_store.list_tickets() == []


def test_T1_settings_db_path_used_by_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "settings.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    desk = _desk(db_path)
    assert desk.create(
        "C-101", "asked_for_human", "Need human help", order_id="QB-1001"
    )["ok"] is True
    store = Store(today=TODAY, db_path=str(db_path))
    assert store.issue_refund("QB-1001", "F-102", "damaged")["ok"] is True

    from copilot.cli import main

    assert main(["staff", "tickets"]) == 0
    ticket_list = capsys.readouterr().out
    assert "T-0001" in ticket_list

    assert main(["staff", "ticket", "T-0001"]) == 0
    details = capsys.readouterr().out
    assert "T-0001" in details
    assert "C-101" in details
    assert "QB-1001" in details
    assert "Need human help" in details


# --- Ticket fields (T2) ---


def test_T2_created_ticket_fields_and_mask(tmp_path: Path) -> None:
    desk = _desk()
    created = desk.create(
        "C-101",
        "asked_for_human",
        "Customer asked for a human",
        order_id="QB-1001",
        chat_summary="Please call me on 0300-1234567",
    )
    assert created == {
        "ok": True,
        "ticket_id": "T-0001",
        "status": "open",
        "existing": False,
    }
    ticket = desk.get("T-0001")
    assert ticket is not None
    assert set(ticket) == TICKET_KEYS
    assert ticket["ticket_id"] == "T-0001"
    assert ticket["customer_id"] == "C-101"
    assert ticket["order_id"] == "QB-1001"
    assert ticket["category"] == "other"
    assert ticket["priority"] == "normal"
    assert ticket["status"] == "open"
    assert ticket["reason"] == "asked_for_human"
    assert ticket["summary"] == "Customer asked for a human"
    assert ticket["chat_summary"] == "Please call me on [PHONE]"
    assert ticket["staff_reply"] == ""
    assert ticket["internal_note"] == ""
    assert ticket["sku"] is None
    assert ticket["amount"] is None
    assert ticket["refund_reason"] is None
    assert ticket["created_at"]
    assert ticket["updated_at"] == ticket["created_at"]
    datetime.fromisoformat(ticket["created_at"])

    long_summary = "x" * 490 + " 0300-1234567 " + "y" * 600
    masked = desk.create(
        "C-102",
        "not_found",
        "Long chat summary",
        chat_summary=long_summary,
    )
    assert masked["ok"] is True
    masked_ticket = desk.get(masked["ticket_id"])
    assert masked_ticket is not None
    assert "0300-1234567" not in masked_ticket["chat_summary"]
    assert masked_ticket["chat_summary"] == "x" * 490 + " [PHONE] y"
    assert len(masked_ticket["chat_summary"]) == 500

    before = ticket
    assert desk.reply("T-0001", "Your rider is on the way")["ok"] is True
    after_reply = desk.get("T-0001")
    assert after_reply is not None
    assert after_reply["ticket_id"] == before["ticket_id"]
    assert after_reply["created_at"] == before["created_at"]
    assert after_reply["updated_at"] >= before["updated_at"]
    assert desk.set_status("T-0001", "resolved")["ok"] is True
    after_status = desk.get("T-0001")
    assert after_status is not None
    assert after_status["ticket_id"] == before["ticket_id"]
    assert after_status["created_at"] == before["created_at"]
    assert after_status["updated_at"] >= after_reply["updated_at"]


def test_T2_refund_ticket_fields() -> None:
    desk = _desk()
    created = desk.create(
        "C-103",
        "refund_review",
        "Kettle not working",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    assert created["ok"] is True
    ticket = desk.get("T-0001")
    assert ticket is not None
    assert ticket["reason"] == "refund_review"
    assert ticket["priority"] == "high"
    assert ticket["sku"] == "E-401"
    assert ticket["amount"] == 6500
    assert ticket["refund_reason"] == "not_working"


def test_T2_summary_limits_and_order_id() -> None:
    desk = _desk()
    assert desk.create("C-101", "not_found", "x")["ok"] is True
    assert desk.create("C-102", "not_found", "a" * 200)["ok"] is True
    for bad in ("a" * 201, "", "   "):
        result = desk.create("C-103", "not_found", bad)
        assert result["ok"] is False
        assert result["error"]
    assert desk.get("T-0003") is None
    rejected_only = _desk()
    for bad in ("a" * 201, "", "   "):
        assert rejected_only.create("C-101", "not_found", bad)["ok"] is False
    assert rejected_only.for_customer("C-101") == []
    assert rejected_only.create("C-101", "not_found", "Valid")["ticket_id"] == "T-0001"

    normalized_desk = _desk()
    created = normalized_desk.create(
        "C-101", "not_found", "Order issue", order_id="qb1017"
    )
    assert created["ok"] is True
    normalized = normalized_desk.get(created["ticket_id"])
    assert normalized is not None
    assert normalized["order_id"] == "QB-1017"

    unknown = _desk()
    for bad_order in ("QB-9999", "not-an-order"):
        result = unknown.create(
            "C-101", "not_found", "Order issue", order_id=bad_order
        )
        assert result["ok"] is False
        assert result["error"]
    assert unknown.get("T-0001") is None
    assert unknown.for_customer("C-101") == []


# --- Status changes (T3) ---


def test_T3_all_allowed_moves() -> None:
    for target in ("in_progress", "waiting_on_customer", "resolved"):
        desk = _desk()
        ticket_id = _make_ticket(desk)
        assert desk.set_status(ticket_id, target) == {"ok": True}
        ticket = desk.get(ticket_id)
        assert ticket is not None
        assert ticket["status"] == target

    for target in ("waiting_on_customer", "resolved"):
        desk = _desk()
        ticket_id = _make_ticket(desk)
        assert desk.set_status(ticket_id, "in_progress") == {"ok": True}
        assert desk.set_status(ticket_id, target) == {"ok": True}
        ticket = desk.get(ticket_id)
        assert ticket is not None
        assert ticket["status"] == target

    for target in ("in_progress", "resolved"):
        desk = _desk()
        ticket_id = _make_ticket(desk)
        assert desk.set_status(ticket_id, "waiting_on_customer") == {"ok": True}
        assert desk.set_status(ticket_id, target) == {"ok": True}
        ticket = desk.get(ticket_id)
        assert ticket is not None
        assert ticket["status"] == target

    for target in ("closed", "in_progress"):
        desk = _desk()
        ticket_id = _make_ticket(desk)
        assert desk.set_status(ticket_id, "resolved") == {"ok": True}
        assert desk.set_status(ticket_id, target) == {"ok": True}
        ticket = desk.get(ticket_id)
        assert ticket is not None
        assert ticket["status"] == target


def test_T3_blocked_moves_and_unknown() -> None:
    desk = _desk()
    ticket_id = _make_ticket(desk)
    assert desk.set_status(ticket_id, "resolved") == {"ok": True}
    assert desk.set_status(ticket_id, "closed") == {"ok": True}
    for status in (
        "open",
        "in_progress",
        "waiting_on_customer",
        "resolved",
        "closed",
        "done",
    ):
        result = desk.set_status(ticket_id, status)
        assert result["ok"] is False
        assert result["error"]
        ticket = desk.get(ticket_id)
        assert ticket is not None
        assert ticket["status"] == "closed"

    blocked = _desk()
    open_id = _make_ticket(blocked)
    result = blocked.set_status(open_id, "closed")
    assert result["ok"] is False
    assert blocked.get(open_id)["status"] == "open"
    result = blocked.set_status(open_id, "open")
    assert result["ok"] is False
    assert blocked.get(open_id)["status"] == "open"
    result = blocked.set_status(open_id, "done")
    assert result["ok"] is False
    assert blocked.get(open_id)["status"] == "open"

    in_progress = _desk()
    in_progress_id = _make_ticket(in_progress)
    assert in_progress.set_status(in_progress_id, "in_progress") == {"ok": True}
    result = in_progress.set_status(in_progress_id, "open")
    assert result["ok"] is False
    assert in_progress.get(in_progress_id)["status"] == "in_progress"

    resolved = _desk()
    resolved_id = _make_ticket(resolved)
    assert resolved.set_status(resolved_id, "resolved") == {"ok": True}
    result = resolved.set_status(resolved_id, "open")
    assert result["ok"] is False
    assert resolved.get(resolved_id)["status"] == "resolved"

    unknown = _desk()
    result = unknown.set_status("T-9999", "resolved")
    assert result["ok"] is False
    assert result["error"]
    assert unknown.get("T-9999") is None
    assert unknown.for_customer("C-101") == []
    assert _make_ticket(unknown) == "T-0001"


# --- Handover rules (T4, T5) ---


def test_T4_reasons_defaults_and_higher_priority() -> None:
    tickets = _tickets()
    assert tickets.REASONS == {
        "not_found": "normal",
        "asked_for_human": "normal",
        "refund_review": "high",
        "safety": "urgent",
        "legal": "high",
        "chat_flagged": "high",
        "tool_error": "normal",
    }

    desk = _desk()
    for reason, priority in tickets.REASONS.items():
        created = desk.create("C-101", reason, f"Default priority {reason}")
        assert created["ok"] is True
        ticket = desk.get(created["ticket_id"])
        assert ticket is not None
        assert ticket["reason"] == reason
        assert ticket["priority"] == priority

    lower = _desk()
    safety = lower.create("C-101", "safety", "Kettle smoke", priority="low")
    assert safety["ok"] is True
    assert lower.get(safety["ticket_id"])["priority"] == "urgent"

    urgent = _desk()
    refund = urgent.create(
        "C-103", "refund_review", "Kettle not working", priority="urgent"
    )
    assert refund["ok"] is True
    assert urgent.get(refund["ticket_id"])["priority"] == "urgent"

    asked = _desk()
    human = asked.create(
        "C-101", "asked_for_human", "Customer asked for a human", priority="low"
    )
    assert human["ok"] is True
    assert asked.get(human["ticket_id"])["priority"] == "normal"


def test_T4_detect_handover_order_and_words() -> None:
    detect_handover = _tickets().detect_handover

    assert detect_handover("The kettle gave a shock and smoke came out") == "safety"
    assert detect_handover("I will call my lawyer") == "legal"
    assert detect_handover("I want to talk to a real person") == "asked_for_human"
    assert detect_handover("Where is my order?") is None

    assert (
        detect_handover("I want a lawyer because the kettle gave a shock")
        == "safety"
    )
    assert (
        detect_handover("I want to talk to a human, I will call my lawyer")
        == "legal"
    )
    assert (
        detect_handover("kya main manager se baat kar sakta hoon")
        == "asked_for_human"
    )

    safety_words = [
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
    for word in safety_words:
        assert detect_handover(f"Short sentence with {word} in it") == "safety", word

    legal_words = [
        "lawyer",
        "wakeel",
        "court",
        "police",
        "legal",
        "viral",
        "social media",
        "facebook",
        "tiktok",
    ]
    for word in legal_words:
        assert detect_handover(f"Short sentence with {word} in it") == "legal", word
    assert detect_handover("Short sentence with social  media in it") == "legal"


# --- Triage (T6) ---


def test_T6_triage_priority_and_category() -> None:
    desk = _desk()
    model = FakeChatModel(
        replies=[_triage_reply(category="refund", priority="normal")]
    )
    created = _create_with_triage(
        desk,
        model,
        customer_id="C-103",
        reason="refund_review",
        summary="Kettle not working",
        message="My kettle is not working",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    assert created["ok"] is True
    ticket = desk.get(created["ticket_id"])
    assert ticket is not None
    assert ticket["category"] == "refund"
    assert ticket["priority"] == "high"
    assert len(model.received) == 1
    human_texts = [
        str(getattr(message, "content", ""))
        for message in model.received[0]
        if getattr(message, "type", None) == "human"
    ]
    assert human_texts == ["My kettle is not working"]

    cases = [
        ("safety", "urgent", "low", "urgent"),
        ("asked_for_human", "normal", "high", "high"),
        ("not_found", "normal", "urgent", "urgent"),
    ]
    for reason, default_priority, triage_priority, expected in cases:
        case_desk = _desk()
        case_model = FakeChatModel(
            replies=[_triage_reply(priority=triage_priority, category="other")]
        )
        result = _create_with_triage(
            case_desk,
            case_model,
            customer_id="C-101",
            reason=reason,
            summary=f"Priority case {reason}",
            message="My order has a problem",
        )
        assert result["ok"] is True
        case_ticket = case_desk.get(result["ticket_id"])
        assert case_ticket is not None
        assert case_ticket["priority"] == expected
        assert len(case_model.received) == 1


def test_T6_triage_failure_keeps_defaults(tmp_path: Path) -> None:
    desk = _desk()
    log_path = tmp_path / "logs" / "triage-error.jsonl"
    model = FakeChatModel(replies=[RuntimeError("triage model down")])
    created = _create_with_triage(
        desk,
        model,
        customer_id="C-101",
        reason="asked_for_human",
        summary="Customer asked for a human",
        message="I want to talk to a human",
        log_path=log_path,
    )
    assert created["ok"] is True
    ticket = desk.get(created["ticket_id"])
    assert ticket is not None
    assert ticket["category"] == "other"
    assert ticket["priority"] == "normal"
    assert len(model.received) == 1
    logs = _read_logs(log_path)
    assert any(
        line.get("event") == "error"
        and line.get("level") == "ERROR"
        and line.get("customer_id") == "C-101"
        for line in logs
    )

    invalid = _desk()
    invalid_log = tmp_path / "logs" / "triage-invalid.jsonl"
    invalid_model = FakeChatModel(
        replies=[_triage_reply(category="not_a_category")]
    )
    result = _create_with_triage(
        invalid,
        invalid_model,
        customer_id="C-103",
        reason="safety",
        summary="Kettle gave a shock",
        message="The kettle gave a shock",
        log_path=invalid_log,
    )
    assert result["ok"] is True
    invalid_ticket = invalid.get(result["ticket_id"])
    assert invalid_ticket is not None
    assert invalid_ticket["category"] == "other"
    assert invalid_ticket["priority"] == "urgent"
    assert len(invalid_model.received) == 1
    assert any(
        line.get("event") == "error" and line.get("level") == "ERROR"
        for line in _read_logs(invalid_log)
    )


def test_T6_existing_ticket_not_retriaged() -> None:
    desk = _desk()
    model = FakeChatModel(
        replies=[_triage_reply(category="delivery_problem", priority="normal")]
    )
    first = _create_with_triage(
        desk,
        model,
        customer_id="C-101",
        reason="asked_for_human",
        summary="Customer asked for a human",
        message="I want to talk to a real person",
    )
    assert first == {
        "ok": True,
        "ticket_id": "T-0001",
        "status": "open",
        "existing": False,
    }
    second = _create_with_triage(
        desk,
        model,
        customer_id="C-101",
        reason="asked_for_human",
        summary="Customer asked for a human again",
        message="I want to talk to a real person",
    )
    assert second["ok"] is True
    assert second["ticket_id"] == "T-0001"
    assert second["existing"] is True
    assert len(model.received) == 1
    ticket = desk.get("T-0001")
    assert ticket is not None
    assert ticket["category"] == "delivery_problem"
    assert ticket["priority"] == "normal"
    assert ticket["internal_note"].strip()
    assert desk.get("T-0002") is None

    order_desk = _desk()
    order_model = FakeChatModel(
        replies=[
            _triage_reply(
                category="order_status",
                priority="normal",
                order_id="QB-1017",
            )
        ]
    )
    order_created = _create_with_triage(
        order_desk,
        order_model,
        customer_id="C-117",
        reason="not_found",
        summary="Order not arrived",
        message="Mera order QB 1017 abhi tak nahi aaya",
    )
    assert order_created["ok"] is True
    order_ticket = order_desk.get(order_created["ticket_id"])
    assert order_ticket is not None
    assert order_ticket["order_id"] == "QB-1017"
    assert order_ticket["category"] == "order_status"
    assert len(order_model.received) == 1


# --- One open ticket per issue (T7) ---


def test_T7_one_open_ticket_per_issue() -> None:
    desk = _desk()
    first = desk.create("C-103", "asked_for_human", "Customer asked for a human")
    assert first == {
        "ok": True,
        "ticket_id": "T-0001",
        "status": "open",
        "existing": False,
    }
    second = desk.create("C-103", "asked_for_human", "Customer asked for a human")
    assert second["ok"] is True
    assert second["ticket_id"] == "T-0001"
    assert second["status"] == "open"
    assert second["existing"] is True
    assert desk.get("T-0002") is None
    assert len(desk.for_customer("C-103")) == 1
    ticket = desk.get("T-0001")
    assert ticket is not None
    assert ticket["internal_note"].strip()

    order_desk = _desk()
    first_order = order_desk.create(
        "C-101",
        "refund_review",
        "Refund review one",
        order_id="QB-1001",
        refund={"sku": "G-201", "amount": 2350, "refund_reason": "damaged"},
    )
    assert first_order["ok"] is True
    repeated_order = order_desk.create(
        "C-101",
        "refund_review",
        "Refund review two",
        order_id="QB-1001",
        refund={"sku": "G-201", "amount": 2350, "refund_reason": "damaged"},
    )
    assert repeated_order["ok"] is True
    assert repeated_order["ticket_id"] == first_order["ticket_id"]
    assert repeated_order["existing"] is True
    repeated_ticket = order_desk.get(first_order["ticket_id"])
    assert repeated_ticket is not None
    assert repeated_ticket["internal_note"].strip()
    different_order = order_desk.create(
        "C-101", "refund_review", "Refund review other order", order_id="QB-1005"
    )
    assert different_order["ok"] is True
    assert different_order["ticket_id"] != first_order["ticket_id"]
    assert different_order["existing"] is False

    mixed_desk = _desk()
    human = mixed_desk.create("C-101", "asked_for_human", "Need a human")
    assert human["ok"] is True
    human_again = mixed_desk.create("C-101", "asked_for_human", "Need a human again")
    assert human_again["ok"] is True
    assert human_again["ticket_id"] == human["ticket_id"]
    assert human_again["existing"] is True
    refund_ticket = mixed_desk.create(
        "C-101", "refund_review", "Refund review with order", order_id="QB-1001"
    )
    assert refund_ticket["ok"] is True
    assert refund_ticket["ticket_id"] != human["ticket_id"]
    assert refund_ticket["existing"] is False

    resolved_desk = _desk()
    old = resolved_desk.create("C-101", "asked_for_human", "Need a human")
    assert resolved_desk.set_status(old["ticket_id"], "resolved") == {"ok": True}
    new = resolved_desk.create("C-101", "asked_for_human", "Need a human")
    assert new["ok"] is True
    assert new["ticket_id"] == "T-0002"
    assert new["existing"] is False

    shared_desk = _desk()
    first_customer = shared_desk.create(
        "C-101", "asked_for_human", "C-101 needs help"
    )
    other_customer = shared_desk.create(
        "C-103", "asked_for_human", "C-103 needs help"
    )
    assert first_customer["ok"] is True
    assert other_customer["ok"] is True
    assert other_customer["ticket_id"] != first_customer["ticket_id"]
    assert other_customer["existing"] is False
    assert [
        item["ticket_id"] for item in shared_desk.for_customer("C-101")
    ] == [first_customer["ticket_id"]]
    assert [
        item["ticket_id"] for item in shared_desk.for_customer("C-103")
    ] == [other_customer["ticket_id"]]
