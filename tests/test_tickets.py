"""Tests for Feature 6: ticket desk, handover and staff desk (T1 to T13)."""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from copilot.store import Store
from tests.fakes import FakeChatModel, tool_call_message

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


def _prepare_cli_workspace(tmp_path: Path, name: str) -> Path:
    """Make a temporary working folder with test data for staff CLI runs."""
    folder = tmp_path / name
    folder.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).resolve().parents[1] / "data"
    shutil.copytree(source, folder / "data")
    return folder


def _ticket_desk(folder: Path) -> Any:
    """Build a temporary SQLite ticket desk for the T12 API check."""
    folder.mkdir(parents=True, exist_ok=True)
    from copilot.tickets import TicketDesk

    return TicketDesk(db_path=str(folder / "tickets.db"))


def _make_app(
    folder: Path,
    *,
    model: Any = None,
    desk: Any = None,
    log_path: Path | None = None,
) -> Any:
    """Build a FastAPI app with fakes for the T12 API log check."""
    from copilot.api import create_app
    from copilot.customer_agent import load_customers
    from copilot.knowledge import HelpSearch
    from tests.fakes import FakeChatModel, fake_embeddings, fake_pinecone

    own_log = log_path if log_path is not None else folder / "logs" / "copilot.jsonl"
    return create_app(
        model=model if model is not None else FakeChatModel(replies=[]),
        store=Store(today=TODAY),
        desk=desk if desk is not None else _ticket_desk(folder),
        search=HelpSearch(fake_pinecone(), fake_embeddings()),
        customers=load_customers(),
        log_path=str(own_log),
        frontend_origin="http://localhost:3000",
        max_messages=1000,
    )


def _login(client: TestClient, customer_id: str = "C-101", last4: str = "4567") -> str:
    """Log one test customer in and return the bearer token."""
    response = client.post(
        "/api/login",
        json={"customer_id": customer_id, "last4": last4},
    )
    assert response.status_code == 200, response.text
    return str(response.json()["token"])


def _auth(token: str) -> dict[str, str]:
    """Return the bearer header for one test token."""
    return {"Authorization": f"Bearer {token}"}


class _StubSearch:
    """Return a fixed not-found help search result for tool/API tests."""

    def __init__(self) -> None:
        self.queries: list[str] = []

    def search(self, query: str) -> dict[str, Any]:
        self.queries.append(query)
        return {"found": False, "results": [], "error": None}


def _run_refund_tool(
    tmp_path: Path,
    *,
    customer_id: str,
    order_id: str,
    sku: str,
    reason: str,
    store: Store | None = None,
    desk: Any = None,
    triage_reply: dict[str, Any] | None = None,
    log_name: str = "refund-tool.jsonl",
) -> tuple[dict[str, Any], Store, Any, Path, FakeChatModel]:
    """Run the customer request_refund tool through the real agent."""
    from copilot.customer_agent import build_customer_agent, chat_once, load_customers

    own_store = store if store is not None else Store(today=TODAY)
    own_desk = desk if desk is not None else _desk()
    log_path = tmp_path / "logs" / log_name
    replies: list[Any] = [
        tool_call_message(
            "request_refund",
            {"order_id": order_id, "sku": sku, "reason": reason},
        )
    ]
    if triage_reply is not None:
        replies.append(dict(triage_reply))
    replies.append("Thanks.")
    model = FakeChatModel(replies=replies)
    agent = build_customer_agent(
        model=model,
        store=own_store,
        desk=own_desk,
        search=_StubSearch(),
        customers=load_customers(),
        log_path=log_path,
    )
    result = chat_once(agent, customer_id, "chat-1", "Please refund this item.")
    assert result["reply"] == "Thanks."
    tool_texts = [
        str(getattr(message, "content", ""))
        for batch in model.received
        for message in batch
        if getattr(message, "type", None) == "tool"
    ]
    assert tool_texts, "request_refund did not return a tool result"
    parsed = json.loads(tool_texts[-1])
    assert isinstance(parsed, dict)
    return parsed, own_store, own_desk, log_path, model


def _data_with_1001_line(tmp_path: Path) -> Path:
    """Copy the test data and make QB-1001 G-201 cost exactly Rs 1,001."""
    source = Path(__file__).resolve().parents[1] / "data"
    folder = tmp_path / "data-1001"
    folder.mkdir(parents=True, exist_ok=True)
    orders = json.loads((source / "orders.json").read_text(encoding="utf-8"))
    for order in orders:
        if order["order_id"] == "QB-1001":
            for item in order["items"]:
                if item["sku"] == "G-201":
                    item["qty"] = 1
                    item["price"] = 1001
    products = json.loads((source / "products.json").read_text(encoding="utf-8"))
    (folder / "orders.json").write_text(json.dumps(orders), encoding="utf-8")
    (folder / "products.json").write_text(json.dumps(products), encoding="utf-8")
    return folder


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


def test_T1_backend_uses_settings_db_path_for_refunds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from copilot.api import create_app

    db_path = tmp_path / "backend-settings.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("STORE_TODAY", TODAY)
    log_path = tmp_path / "logs" / "backend.jsonl"
    model = FakeChatModel(
        replies=[
            tool_call_message(
                "request_refund",
                {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"},
            ),
            "Your refund is paid.",
        ]
    )
    app = create_app(
        model=model,
        desk=_desk(db_path),
        search=_StubSearch(),
        log_path=str(log_path),
        frontend_origin="http://localhost:3000",
        max_messages=1000,
    )
    client = TestClient(app)
    token = _login(client, "C-101", "4567")
    response = client.post(
        "/api/chat",
        headers=_auth(token),
        json={"chat_id": "chat-1", "message": "The milk was spoiled, refund please"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["ticket"] is None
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


# --- Customer refunds (T8) ---


def test_T8_small_refund_paid_at_once(tmp_path: Path) -> None:
    result, store, desk, log_path, _ = _run_refund_tool(
        tmp_path,
        customer_id="C-101",
        order_id="QB-1001",
        sku="F-102",
        reason="damaged",
        log_name="refund-520.jsonl",
    )
    assert result == {
        "result": "paid",
        "refund_id": "RF-0001",
        "amount": 520,
    }
    assert store.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1001",
            "sku": "F-102",
            "reason": "damaged",
            "amount": 520,
        }
    ]
    assert desk.for_customer("C-101") == []
    assert desk.get("T-0001") is None
    logs = _read_logs(log_path)
    assert any(
        line.get("event") == "refund_paid"
        and line.get("level") == "INFO"
        and line.get("refund_id") == "RF-0001"
        and line.get("amount") == 520
        for line in logs
    )


def test_T8_exactly_1000_paid_1001_ticket(tmp_path: Path) -> None:
    paid_1000, store_1000, desk_1000, log_1000, _ = _run_refund_tool(
        tmp_path,
        customer_id="C-109",
        order_id="QB-1009",
        sku="G-206",
        reason="damaged",
        log_name="refund-1000.jsonl",
    )
    assert paid_1000 == {
        "result": "paid",
        "refund_id": "RF-0001",
        "amount": 1000,
    }
    assert store_1000.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1009",
            "sku": "G-206",
            "reason": "damaged",
            "amount": 1000,
        }
    ]
    assert desk_1000.for_customer("C-109") == []
    assert any(
        line.get("event") == "refund_paid" and line.get("amount") == 1000
        for line in _read_logs(log_1000)
    )

    ticket_6500, store_6500, desk_6500, log_6500, _ = _run_refund_tool(
        tmp_path,
        customer_id="C-103",
        order_id="QB-1003",
        sku="E-401",
        reason="not_working",
        triage_reply=_triage_reply(category="refund", priority="normal"),
        log_name="refund-6500.jsonl",
    )
    assert ticket_6500 == {
        "result": "ticket",
        "ticket_id": "T-0001",
        "status": "open",
        "amount": 6500,
    }
    assert store_6500.list_refunds() == []
    saved_6500 = desk_6500.get("T-0001")
    assert saved_6500 is not None
    assert saved_6500["reason"] == "refund_review"
    assert saved_6500["priority"] == "high"
    assert saved_6500["category"] == "refund"
    assert saved_6500["sku"] == "E-401"
    assert saved_6500["amount"] == 6500
    assert saved_6500["refund_reason"] == "not_working"
    assert saved_6500["order_id"] == "QB-1003"
    logs_6500 = _read_logs(log_6500)
    assert any(
        line.get("event") == "refund_ticket"
        and line.get("level") == "INFO"
        and line.get("ticket_id") == "T-0001"
        and line.get("amount") == 6500
        for line in logs_6500
    )
    assert not any(line.get("event") == "refund_paid" for line in logs_6500)

    custom_store = Store(data_dir=_data_with_1001_line(tmp_path), today=TODAY)
    cases = [
        (
            "C-101",
            "QB-1001",
            "G-201",
            "damaged",
            1001,
            custom_store,
            "refund-1001.jsonl",
        ),
        (
            "C-101",
            "QB-1001",
            "G-201",
            "damaged",
            2350,
            Store(today=TODAY),
            "refund-2350.jsonl",
        ),
        (
            "C-102",
            "QB-1002",
            "G-203",
            "damaged",
            1020,
            Store(today=TODAY),
            "refund-1020.jsonl",
        ),
    ]
    for customer_id, order_id, sku, reason, amount, store, log_name in cases:
        result, own_store, desk, log_path, _ = _run_refund_tool(
            tmp_path,
            customer_id=customer_id,
            order_id=order_id,
            sku=sku,
            reason=reason,
            store=store,
            triage_reply=_triage_reply(category="refund", priority="normal"),
            log_name=log_name,
        )
        assert result == {
            "result": "ticket",
            "ticket_id": "T-0001",
            "status": "open",
            "amount": amount,
        }, amount
        assert own_store.list_refunds() == []
        ticket = desk.get("T-0001")
        assert ticket is not None
        assert ticket["reason"] == "refund_review"
        assert ticket["priority"] == "high"
        assert ticket["sku"] == sku
        assert ticket["amount"] == amount
        assert ticket["refund_reason"] == reason
        assert ticket["order_id"] == order_id
        assert any(
            line.get("event") == "refund_ticket"
            and line.get("ticket_id") == "T-0001"
            and line.get("amount") == amount
            for line in _read_logs(log_path)
        ), amount


def test_T8_refusals_create_nothing(tmp_path: Path) -> None:
    result_e, store_e, desk_e, _, _ = _run_refund_tool(
        tmp_path,
        customer_id="C-105",
        order_id="QB-1005",
        sku="G-202",
        reason="damaged",
        log_name="refund-e.jsonl",
    )
    assert result_e["result"] == "refused"
    assert set(result_e) == {"result", "message"}
    assert "not delivered" in str(result_e["message"]).lower()
    assert store_e.list_refunds() == []
    assert desk_e.for_customer("C-105") == []

    for customer_id, order_id, sku, reason, log_name in [
        ("C-103", "QB-1003", "E-401", "changed_mind", "refund-f1.jsonl"),
        ("C-101", "QB-1001", "H-301", "damaged", "refund-f2.jsonl"),
    ]:
        result, store, desk, _, _ = _run_refund_tool(
            tmp_path,
            customer_id=customer_id,
            order_id=order_id,
            sku=sku,
            reason=reason,
            log_name=log_name,
        )
        assert result["result"] == "refused"
        assert set(result) == {"result", "message"}
        assert str(result["message"]).strip()
        assert store.list_refunds() == []
        assert desk.for_customer(customer_id) == []

    result_g, store_g, desk_g, _, _ = _run_refund_tool(
        tmp_path,
        customer_id="C-101",
        order_id="QB-1003",
        sku="E-401",
        reason="not_working",
        log_name="refund-g.jsonl",
    )
    assert result_g["result"] == "refused"
    assert set(result_g) == {"result", "message"}
    assert "no order found" in str(result_g["message"]).lower()
    assert "sana" not in str(result_g["message"]).lower()
    assert store_g.list_refunds() == []
    assert desk_g.for_customer("C-101") == []

    paid, paid_store, paid_desk, _, _ = _run_refund_tool(
        tmp_path,
        customer_id="C-101",
        order_id="QB-1001",
        sku="F-102",
        reason="damaged",
        log_name="refund-h1.jsonl",
    )
    assert paid["result"] == "paid"
    again, again_store, again_desk, _, _ = _run_refund_tool(
        tmp_path,
        customer_id="C-101",
        order_id="QB-1001",
        sku="F-102",
        reason="missing",
        store=paid_store,
        desk=paid_desk,
        log_name="refund-h2.jsonl",
    )
    assert again["result"] == "refused"
    assert "already refunded" in str(again["message"]).lower()
    assert len(again_store.list_refunds()) == 1
    assert again_store.list_refunds()[0]["refund_id"] == "RF-0001"
    assert again_desk.for_customer("C-101") == []

    invalid, invalid_store, invalid_desk, _, _ = _run_refund_tool(
        tmp_path,
        customer_id="C-101",
        order_id="QB-9999",
        sku="F-102",
        reason="damaged",
        log_name="refund-h3.jsonl",
    )
    assert invalid["result"] == "refused"
    assert "no order found" in str(invalid["message"]).lower()
    assert invalid_store.list_refunds() == []
    assert invalid_desk.for_customer("C-101") == []


def test_T8_refund_ticket_visible_to_customer(tmp_path: Path) -> None:
    result, _, desk, _, _ = _run_refund_tool(
        tmp_path,
        customer_id="C-103",
        order_id="QB-1003",
        sku="E-401",
        reason="not_working",
        triage_reply=_triage_reply(category="refund", priority="normal"),
        log_name="refund-i.jsonl",
    )
    assert result["result"] == "ticket"
    items = desk.for_customer("C-103")
    assert len(items) == 1
    item = items[0]
    assert set(item) == {
        "ticket_id",
        "status",
        "summary",
        "order_id",
        "staff_reply",
    }
    assert item["ticket_id"] == "T-0001"
    assert item["status"] == "open"
    assert item["summary"].strip()
    assert item["order_id"] == "QB-1003"
    assert item["staff_reply"] == ""


# --- What the customer sees (T10) ---


def test_T10_for_customer_only_safe_fields(tmp_path: Path) -> None:
    safe_keys = {"ticket_id", "status", "summary", "order_id", "staff_reply"}
    desk = _desk()
    first = desk.create(
        "C-101",
        "refund_review",
        "Refund review for C-101",
        order_id="QB-1001",
        chat_summary="Please call me on 0300-1234567",
        refund={"sku": "G-201", "amount": 2350, "refund_reason": "damaged"},
    )
    assert first["ok"] is True
    duplicate = desk.create(
        "C-101",
        "refund_review",
        "Refund review for C-101",
        order_id="QB-1001",
        refund={"sku": "G-201", "amount": 2350, "refund_reason": "damaged"},
    )
    assert duplicate["existing"] is True
    second = desk.create("C-101", "asked_for_human", "C-101 needs a human")
    assert second["ok"] is True
    other = desk.create("C-103", "asked_for_human", "C-103 needs a human")
    assert other["ok"] is True

    hidden = desk.get("T-0001")
    assert hidden is not None
    assert hidden["internal_note"].strip()
    assert hidden["sku"] == "G-201"
    assert hidden["amount"] == 2350
    assert hidden["refund_reason"] == "damaged"
    assert hidden["customer_id"] == "C-101"

    items = desk.for_customer("C-101")
    assert len(items) == 2
    for item in items:
        assert set(item) == safe_keys
        for forbidden in [
            "internal_note",
            "customer_id",
            "created_at",
            "updated_at",
            "chat_summary",
            "sku",
            "amount",
            "refund_reason",
        ]:
            assert forbidden not in item
    by_id = {item["ticket_id"]: item for item in items}
    assert set(by_id) == {"T-0001", "T-0002"}
    assert by_id["T-0001"]["status"] == "open"
    assert by_id["T-0001"]["summary"] == "Refund review for C-101"
    assert by_id["T-0001"]["order_id"] == "QB-1001"
    assert by_id["T-0001"]["staff_reply"] == ""
    assert by_id["T-0002"]["order_id"] is None

    assert desk.reply("T-0001", "Your rider is on the way") == {"ok": True}
    replied = {item["ticket_id"]: item for item in desk.for_customer("C-101")}
    assert replied["T-0001"]["status"] == "waiting_on_customer"
    assert replied["T-0001"]["staff_reply"] == "Your rider is on the way"
    assert set(replied["T-0001"]) == safe_keys

    assert [
        item["ticket_id"] for item in desk.for_customer("C-103")
    ] == ["T-0003"]
    assert set(desk.for_customer("C-103")[0]) == safe_keys

    other_desk = _desk()
    only_other = other_desk.create(
        "C-103", "asked_for_human", "Sana needs a human"
    )
    assert only_other["ok"] is True
    assert other_desk.for_customer("C-101") == []

    from copilot.api import create_app
    from copilot.customer_agent import load_customers

    app = create_app(
        model=FakeChatModel(replies=[]),
        store=Store(today=TODAY),
        desk=other_desk,
        search=_StubSearch(),
        customers=load_customers(),
        log_path=str(tmp_path / "logs" / "t10-api.jsonl"),
        frontend_origin="http://localhost:3000",
        max_messages=1000,
    )
    client = TestClient(app)
    login = client.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "4567"},
    )
    assert login.status_code == 200, login.text
    token = login.json()["token"]
    response = client.get(
        "/api/tickets",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"tickets": []}
    assert "T-0001" not in response.text


# --- Staff desk (T11) ---


def test_T11_open_tickets_sort_and_filter() -> None:
    # T11-a: urgent first, then the rest oldest first (created_at, ticket_id).
    desk = _desk()
    normal = desk.create("C-101", "not_found", "Normal issue")
    high = desk.create("C-103", "legal", "Legal issue")
    urgent = desk.create("C-102", "safety", "Kettle gave a shock")
    other = desk.create("C-109", "tool_error", "Tool failed")
    for created in (normal, high, urgent, other):
        assert created["ok"] is True
    ordered = desk.open_tickets()
    assert [ticket["ticket_id"] for ticket in ordered] == [
        urgent["ticket_id"],
        normal["ticket_id"],
        high["ticket_id"],
        other["ticket_id"],
    ]
    assert [ticket["priority"] for ticket in ordered] == [
        "urgent",
        "normal",
        "high",
        "normal",
    ]

    # T11-b: resolved and closed tickets are not open.
    status_desk = _desk()
    open_id = status_desk.create("C-101", "not_found", "Open")["ticket_id"]
    in_progress_id = status_desk.create("C-103", "not_found", "In progress")[
        "ticket_id"
    ]
    waiting_id = status_desk.create("C-102", "not_found", "Waiting")["ticket_id"]
    resolved_id = status_desk.create("C-109", "not_found", "Resolved")["ticket_id"]
    closed_id = status_desk.create("C-105", "not_found", "Closed")["ticket_id"]
    for ticket_id, status in [
        (in_progress_id, "in_progress"),
        (waiting_id, "waiting_on_customer"),
        (resolved_id, "resolved"),
    ]:
        assert status_desk.set_status(ticket_id, status) == {"ok": True}
    assert status_desk.set_status(closed_id, "resolved") == {"ok": True}
    assert status_desk.set_status(closed_id, "closed") == {"ok": True}

    visible_ids = {ticket["ticket_id"] for ticket in status_desk.open_tickets()}
    assert visible_ids == {open_id, in_progress_id, waiting_id}
    assert resolved_id not in visible_ids
    assert closed_id not in visible_ids


def test_T11_reply_and_status_rules() -> None:
    # T11-c, T11-d: reply on an open ticket moves it to waiting_on_customer.
    desk = _desk()
    open_id = desk.create("C-101", "not_found", "Open ticket")["ticket_id"]
    assert desk.reply(open_id, "Your rider is on the way") == {"ok": True}
    replied = desk.get(open_id)
    assert replied is not None
    assert replied["staff_reply"] == "Your rider is on the way"
    assert replied["status"] == "waiting_on_customer"

    # Reply on a resolved ticket is refused and changes nothing.
    resolved_id = desk.create("C-103", "not_found", "Resolved ticket")["ticket_id"]
    assert desk.set_status(resolved_id, "resolved") == {"ok": True}
    resolved_before = desk.get(resolved_id)
    assert resolved_before is not None
    refused_resolved = desk.reply(resolved_id, "Too late reply")
    assert refused_resolved["ok"] is False
    assert refused_resolved["error"]
    resolved_after = desk.get(resolved_id)
    assert resolved_after is not None
    assert resolved_after["status"] == "resolved"
    assert resolved_after["staff_reply"] == resolved_before["staff_reply"]

    # Reply on a closed ticket is refused and changes nothing.
    closed_id = desk.create("C-102", "not_found", "Closed ticket")["ticket_id"]
    assert desk.set_status(closed_id, "resolved") == {"ok": True}
    assert desk.set_status(closed_id, "closed") == {"ok": True}
    closed_before = desk.get(closed_id)
    assert closed_before is not None
    refused_closed = desk.reply(closed_id, "No reply")
    assert refused_closed["ok"] is False
    assert refused_closed["error"]
    closed_after = desk.get(closed_id)
    assert closed_after is not None
    assert closed_after["status"] == "closed"
    assert closed_after["staff_reply"] == closed_before["staff_reply"]

    # Reply on an unknown ticket is refused and creates nothing.
    unknown = desk.reply("T-9999", "Hello")
    assert unknown["ok"] is False
    assert unknown["error"]
    assert desk.get("T-9999") is None


def test_T11_approve_refund_ticket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tickets = _tickets()

    # T11-e: approving pays the refund and resolves the ticket.
    desk = _desk(tmp_path / "approve.db")
    store = Store(today=TODAY, db_path=str(tmp_path / "approve-store.db"))
    created = desk.create(
        "C-103",
        "refund_review",
        "Refund review for QB-1003 item E-401",
        category="refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    assert created["ok"] is True
    assert created["ticket_id"] == "T-0001"
    result = tickets.approve_refund_ticket(desk, store, "T-0001")
    assert result == {"ok": True, "refund_id": "RF-0001", "amount": 6500}
    assert store.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1003",
            "sku": "E-401",
            "reason": "not_working",
            "amount": 6500,
        }
    ]
    approved = desk.get("T-0001")
    assert approved is not None
    assert approved["status"] == "resolved"

    # T11-e log check through the staff CLI that calls approve_refund_ticket.
    folder = _prepare_cli_workspace(tmp_path, "approve-cli")
    db_path = folder / "approve-cli.db"
    cli_desk = _desk(db_path)
    cli_created = cli_desk.create(
        "C-103",
        "refund_review",
        "Refund review for QB-1003 item E-401",
        category="refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    assert cli_created["ok"] is True
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("STORE_TODAY", TODAY)
    monkeypatch.chdir(folder)
    from copilot.cli import main

    assert main(["staff", "approve", "T-0001"]) == 0
    capsys.readouterr()
    log_path = folder / "logs" / "copilot.jsonl"
    approve_logs = _read_logs(log_path)
    assert any(
        line.get("event") == "refund_paid"
        and line.get("level") == "INFO"
        and line.get("refund_id") == "RF-0001"
        and line.get("amount") == 6500
        for line in approve_logs
    )
    assert _desk(db_path).get("T-0001")["status"] == "resolved"
    assert Store(today=TODAY, data_dir=folder / "data", db_path=str(db_path)).list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1003",
            "sku": "E-401",
            "reason": "not_working",
            "amount": 6500,
        }
    ]

    # T11-f: a line refunded directly first makes approval fail and pay nothing.
    stale_desk = _desk(tmp_path / "stale-direct.db")
    stale_store = Store(today=TODAY, db_path=str(tmp_path / "stale-store.db"))
    stale_created = stale_desk.create(
        "C-109",
        "refund_review",
        "Refund review for QB-1009 item G-204",
        category="refund",
        order_id="QB-1009",
        refund={"sku": "G-204", "amount": 1650, "refund_reason": "changed_mind"},
    )
    assert stale_created["ok"] is True
    direct = stale_store.issue_refund("QB-1009", "G-204", "changed_mind")
    assert direct == {"ok": True, "refund_id": "RF-0001", "amount": 1650}
    stale_result = tickets.approve_refund_ticket(stale_desk, stale_store, "T-0001")
    assert stale_result["ok"] is False
    assert stale_result["error"]
    assert "already refunded" in str(stale_result["error"]).lower()
    assert len(stale_store.list_refunds()) == 1
    stale_ticket = stale_desk.get("T-0001")
    assert stale_ticket is not None
    assert stale_ticket["status"] == "open"

    # T11-f log check through the staff CLI: no refund_paid is written.
    stale_folder = _prepare_cli_workspace(tmp_path, "stale-cli")
    stale_db = stale_folder / "stale-cli.db"
    stale_cli_desk = _desk(stale_db)
    stale_cli_store = Store(
        today=TODAY, data_dir=stale_folder / "data", db_path=str(stale_db)
    )
    created_stale = stale_cli_desk.create(
        "C-109",
        "refund_review",
        "Refund review for QB-1009 item G-204",
        category="refund",
        order_id="QB-1009",
        refund={"sku": "G-204", "amount": 1650, "refund_reason": "changed_mind"},
    )
    assert created_stale["ok"] is True
    first_refund = stale_cli_store.issue_refund("QB-1009", "G-204", "changed_mind")
    assert first_refund == {"ok": True, "refund_id": "RF-0001", "amount": 1650}
    monkeypatch.setenv("DB_PATH", str(stale_db))
    monkeypatch.chdir(stale_folder)
    stale_code = main(["staff", "approve", "T-0001"])
    stale_output = capsys.readouterr()
    stale_text = stale_output.out + stale_output.err
    assert stale_code != 0
    assert "already refunded" in stale_text.lower()
    assert _desk(stale_db).get("T-0001")["status"] == "open"
    reopened_store = Store(
        today=TODAY, data_dir=stale_folder / "data", db_path=str(stale_db)
    )
    assert len(reopened_store.list_refunds()) == 1
    stale_log = stale_folder / "logs" / "copilot.jsonl"
    if stale_log.is_file():
        assert not any(
            line.get("event") == "refund_paid"
            for line in _read_logs(stale_log)
        )

    # T11-h: non-refund tickets and unknown IDs are refused without payment.
    non_refund_desk = _desk()
    non_refund_desk.create("C-101", "asked_for_human", "Need a human")
    no_money_store = Store(today=TODAY)
    refused = tickets.approve_refund_ticket(
        non_refund_desk, no_money_store, "T-0001"
    )
    assert refused["ok"] is False
    assert refused["error"]
    assert no_money_store.list_refunds() == []
    assert non_refund_desk.get("T-0001")["status"] == "open"
    unknown = tickets.approve_refund_ticket(
        non_refund_desk, no_money_store, "T-9999"
    )
    assert unknown["ok"] is False
    assert unknown["error"]
    assert no_money_store.list_refunds() == []


def test_T11_reject_refund_ticket(tmp_path: Path) -> None:
    # T11-g: rejecting needs a reason, resolves the ticket and pays nothing.
    tickets = _tickets()
    db_path = tmp_path / "reject.db"
    desk = _desk(db_path)
    store = Store(today=TODAY, db_path=str(db_path))
    created = desk.create(
        "C-103",
        "refund_review",
        "Refund review for QB-1003 item E-401",
        category="refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    assert created["ok"] is True
    assert created["ticket_id"] == "T-0001"

    for missing_reason in ("", "   "):
        refused = tickets.reject_refund_ticket(desk, "T-0001", missing_reason)
        assert refused["ok"] is False
        assert refused["error"]
        assert desk.get("T-0001")["status"] == "open"

    unknown = tickets.reject_refund_ticket(desk, "T-9999", "Item was used")
    assert unknown["ok"] is False
    assert unknown["error"]

    result = tickets.reject_refund_ticket(desk, "T-0001", "Item was used")
    assert result == {"ok": True}
    rejected = desk.get("T-0001")
    assert rejected is not None
    assert rejected["status"] == "resolved"
    assert "Item was used" in rejected["staff_reply"]
    assert store.list_refunds() == []
    assert Store(today=TODAY, db_path=str(db_path)).list_refunds() == []


def test_T11_staff_cli_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _prepare_cli_workspace(tmp_path, "staff-cli")
    db_path = folder / "settings.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("STORE_TODAY", TODAY)
    monkeypatch.chdir(folder)
    from copilot.cli import main

    def run(args: list[str]) -> tuple[int, str]:
        code = main(args)
        captured = capsys.readouterr()
        return code, captured.out + captured.err

    desk = _desk(db_path)
    refund_ticket = desk.create(
        "C-103",
        "refund_review",
        "Refund review for QB-1003 item E-401",
        category="refund",
        priority="high",
        order_id="QB-1003",
        chat_summary="Please call me on 0300-1234567",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    assert refund_ticket["ok"] is True
    assert desk.add_note("T-0001", "Customer asked for refund review") == {
        "ok": True
    }
    urgent_ticket = desk.create("C-101", "safety", "Kettle gave a shock and smoke")
    normal_ticket = desk.create("C-102", "not_found", "Where is my parcel")
    resolved_ticket = desk.create("C-109", "asked_for_human", "Resolved ticket")
    status_ticket = desk.create("C-105", "tool_error", "Status change test")
    other_refund = desk.create(
        "C-101",
        "refund_review",
        "Refund review for QB-1001 item G-201",
        category="refund",
        priority="high",
        order_id="QB-1001",
        refund={"sku": "G-201", "amount": 2350, "refund_reason": "damaged"},
    )
    reject_ticket = desk.create(
        "C-109",
        "refund_review",
        "Refund review for QB-1009 item G-204",
        category="refund",
        priority="high",
        order_id="QB-1009",
        refund={"sku": "G-204", "amount": 1650, "refund_reason": "changed_mind"},
    )
    assert desk.set_status(resolved_ticket["ticket_id"], "resolved") == {"ok": True}
    for created in (urgent_ticket, normal_ticket, other_refund, reject_ticket):
        assert created["ok"] is True

    # T11-d: open tickets are listed urgent first, then oldest first.
    code, output = run(["staff", "tickets"])
    assert code == 0
    assert resolved_ticket["ticket_id"] not in output
    list_lines = output.splitlines()

    def line_of(ticket_id: str) -> int:
        for index, line in enumerate(list_lines):
            if ticket_id in line:
                return index
        raise AssertionError(f"{ticket_id} missing from staff tickets output: {output}")

    assert line_of(urgent_ticket["ticket_id"]) < line_of("T-0001")
    assert line_of("T-0001") < line_of(normal_ticket["ticket_id"])
    assert line_of(normal_ticket["ticket_id"]) < line_of(status_ticket["ticket_id"])
    assert line_of(status_ticket["ticket_id"]) < line_of(other_refund["ticket_id"])
    assert line_of(other_refund["ticket_id"]) < line_of(reject_ticket["ticket_id"])

    # T11-d: one ticket shows every T2 field, with phone data masked.
    detail_ticket = _desk(db_path).get("T-0001")
    assert detail_ticket is not None
    code, details = run(["staff", "ticket", "T-0001"])
    assert code == 0
    for expected in [
        "T-0001",
        "C-103",
        "QB-1003",
        "refund",
        "high",
        "open",
        "refund_review",
        "Refund review for QB-1003 item E-401",
        "Please call me on [PHONE]",
        "Customer asked for refund review",
        "E-401",
        "6500",
        "not_working",
        detail_ticket["created_at"],
        detail_ticket["updated_at"],
    ]:
        assert expected in details, (expected, details)
    assert "0300-1234567" not in details
    assert "staff reply" in details.lower()
    assert "internal note" in details.lower()

    # T11-d: staff reply moves the ticket and logs ticket_updated.
    code, _ = run(
        ["staff", "reply", normal_ticket["ticket_id"], "Your rider is on the way"]
    )
    assert code == 0
    replied = _desk(db_path).get(normal_ticket["ticket_id"])
    assert replied is not None
    assert replied["status"] == "waiting_on_customer"
    assert replied["staff_reply"] == "Your rider is on the way"
    log_path = folder / "logs" / "copilot.jsonl"
    logs = _read_logs(log_path)
    assert any(
        line.get("event") == "ticket_updated"
        and line.get("level") == "INFO"
        and line.get("ticket_id") == normal_ticket["ticket_id"]
        and line.get("status") == "waiting_on_customer"
        for line in logs
    )

    # T11-d: status change is saved and logged; invalid status is refused clearly.
    code, _ = run(["staff", "status", "T-0005", "resolved"])
    assert code == 0
    assert _desk(db_path).get("T-0005")["status"] == "resolved"
    logs = _read_logs(log_path)
    assert any(
        line.get("event") == "ticket_updated"
        and line.get("level") == "INFO"
        and line.get("ticket_id") == "T-0005"
        and line.get("status") == "resolved"
        for line in logs
    )
    code, invalid_output = run(["staff", "status", "T-0001", "done"])
    assert code != 0
    assert "status" in invalid_output.lower()
    assert "done" in invalid_output.lower()
    assert _desk(db_path).get("T-0001")["status"] == "open"

    # T11-i: approve and reject also run against DB_PATH and log correctly.
    code, _ = run(["staff", "approve", "T-0001"])
    assert code == 0
    assert _desk(db_path).get("T-0001")["status"] == "resolved"
    logs = _read_logs(log_path)
    assert any(
        line.get("event") == "refund_paid"
        and line.get("level") == "INFO"
        and line.get("refund_id") == "RF-0001"
        and line.get("amount") == 6500
        and line.get("customer_id") == "C-103"
        for line in logs
    )

    code, _ = run(["staff", "reject", reject_ticket["ticket_id"], "Item was used"])
    assert code == 0
    rejected = _desk(db_path).get(reject_ticket["ticket_id"])
    assert rejected is not None
    assert rejected["status"] == "resolved"
    assert "Item was used" in rejected["staff_reply"]
    store_after = Store(today=TODAY, db_path=str(db_path))
    assert store_after.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1003",
            "sku": "E-401",
            "reason": "not_working",
            "amount": 6500,
        }
    ]
    logs = _read_logs(log_path)
    assert not any(
        line.get("event") == "refund_paid" and line.get("amount") == 1650
        for line in logs
    )
    assert any(
        line.get("event") == "ticket_updated"
        and line.get("ticket_id") == reject_ticket["ticket_id"]
        and line.get("status") == "resolved"
        for line in logs
    )

    code, reject_error = run(["staff", "reject", other_refund["ticket_id"], ""])
    assert code != 0
    assert "reason" in reject_error.lower()
    assert _desk(db_path).get(other_refund["ticket_id"])["status"] == "open"


# --- Logs (T12) ---


def test_T12_ticket_and_refund_log_events(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-google-key-not-real")
    monkeypatch.setenv("PINECONE_API_KEY", "fake-pinecone-key-not-real")

    # T12-d: small refund paid at once logs refund_paid with refund_id and amount.
    paid_result, _, paid_desk, paid_log, _ = _run_refund_tool(
        tmp_path,
        customer_id="C-101",
        order_id="QB-1001",
        sku="F-102",
        reason="damaged",
        log_name="t12-paid.jsonl",
    )
    assert paid_result == {
        "result": "paid",
        "refund_id": "RF-0001",
        "amount": 520,
    }
    assert paid_desk.for_customer("C-101") == []
    paid_logs = _read_logs(paid_log)
    assert any(
        line.get("event") == "refund_paid"
        and line.get("level") == "INFO"
        and line.get("refund_id") == "RF-0001"
        and line.get("amount") == 520
        and line.get("customer_id") == "C-101"
        for line in paid_logs
    )
    assert not any(
        line.get("event") in {"refund_ticket", "ticket_created"}
        for line in paid_logs
    )

    # T12-a, T12-d: a tool-created refund ticket logs ticket_created and refund_ticket.
    ticket_result, _, _, ticket_log, _ = _run_refund_tool(
        tmp_path,
        customer_id="C-103",
        order_id="QB-1003",
        sku="E-401",
        reason="not_working",
        triage_reply=_triage_reply(category="refund", priority="normal"),
        log_name="t12-ticket.jsonl",
    )
    assert ticket_result == {
        "result": "ticket",
        "ticket_id": "T-0001",
        "status": "open",
        "amount": 6500,
    }
    ticket_logs = _read_logs(ticket_log)
    assert any(
        line.get("event") == "ticket_created"
        and line.get("level") == "INFO"
        and line.get("ticket_id") == "T-0001"
        and line.get("reason") == "refund_review"
        and line.get("priority") == "high"
        and line.get("customer_id") == "C-103"
        for line in ticket_logs
    )
    assert any(
        line.get("event") == "refund_ticket"
        and line.get("level") == "INFO"
        and line.get("ticket_id") == "T-0001"
        and line.get("amount") == 6500
        and line.get("customer_id") == "C-103"
        for line in ticket_logs
    )
    assert not any(line.get("event") == "refund_paid" for line in ticket_logs)
    ticket_raw = ticket_log.read_text(encoding="utf-8")
    assert "fake-google-key-not-real" not in ticket_raw
    assert "fake-pinecone-key-not-real" not in ticket_raw
    for line in ticket_logs:
        if line.get("event") in {
            "ticket_created",
            "ticket_updated",
            "escalated",
            "refund_paid",
            "refund_ticket",
        }:
            assert line.get("customer_id") == "C-103"

    # T12-a, T12-c, T12-e: handover through the API logs escalated and ticket_created.
    folder = tmp_path / "t12-api"
    desk = _ticket_desk(folder)
    log_path = folder / "logs" / "copilot.jsonl"
    model = FakeChatModel(replies=["I can connect you with our team."])
    client = TestClient(
        _make_app(folder, model=model, desk=desk, log_path=log_path)
    )
    token = _login(client, "C-101", "4567")
    response = client.post(
        "/api/chat",
        headers=_auth(token),
        json={
            "chat_id": "chat-1",
            "message": "I want to talk to a real person, call me on 0300-1234567",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["ticket"] == {"ticket_id": "T-0001", "status": "open"}
    api_logs = _read_logs(log_path)
    assert any(
        line.get("event") == "escalated"
        and line.get("level") == "INFO"
        and line.get("reason") == "asked_for_human"
        and line.get("ticket_id") == "T-0001"
        and line.get("customer_id") == "C-101"
        for line in api_logs
    )
    assert any(
        line.get("event") == "ticket_created"
        and line.get("level") == "INFO"
        and line.get("ticket_id") == "T-0001"
        and line.get("reason") == "asked_for_human"
        and line.get("priority") == "normal"
        and line.get("customer_id") == "C-101"
        for line in api_logs
    )
    for line in api_logs:
        if line.get("event") in {
            "ticket_created",
            "ticket_updated",
            "escalated",
            "refund_paid",
            "refund_ticket",
        }:
            assert line.get("customer_id") == "C-101"
    api_raw = log_path.read_text(encoding="utf-8")
    assert token not in api_raw
    assert "fake-google-key-not-real" not in api_raw
    assert "fake-pinecone-key-not-real" not in api_raw
    assert "0300-1234567" not in api_raw
    assert "[PHONE]" in api_raw

    # T12-b: staff reply and status change log ticket_updated with customer_id.
    cli_folder = _prepare_cli_workspace(tmp_path, "t12-cli")
    db_path = cli_folder / "staff.db"
    cli_desk = _desk(db_path)
    created = cli_desk.create("C-102", "not_found", "Need help with my parcel")
    assert created["ok"] is True
    ticket_id = created["ticket_id"]
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("STORE_TODAY", TODAY)
    monkeypatch.chdir(cli_folder)
    from copilot.cli import main

    assert main(["staff", "reply", ticket_id, "Your rider is on the way"]) == 0
    cli_log_path = cli_folder / "logs" / "copilot.jsonl"
    reply_logs = _read_logs(cli_log_path)
    assert any(
        line.get("event") == "ticket_updated"
        and line.get("level") == "INFO"
        and line.get("ticket_id") == ticket_id
        and line.get("status") == "waiting_on_customer"
        and line.get("customer_id") == "C-102"
        for line in reply_logs
    )

    assert main(["staff", "status", ticket_id, "resolved"]) == 0
    status_logs = _read_logs(cli_log_path)
    assert any(
        line.get("event") == "ticket_updated"
        and line.get("level") == "INFO"
        and line.get("ticket_id") == ticket_id
        and line.get("status") == "resolved"
        and line.get("customer_id") == "C-102"
        for line in status_logs
    )
    cli_raw = cli_log_path.read_text(encoding="utf-8")
    assert token not in cli_raw
    assert "fake-google-key-not-real" not in cli_raw
    assert "fake-pinecone-key-not-real" not in cli_raw
    for line in status_logs:
        if line.get("event") in {
            "ticket_created",
            "ticket_updated",
            "escalated",
            "refund_paid",
            "refund_ticket",
        }:
            assert line.get("customer_id") == "C-102"
