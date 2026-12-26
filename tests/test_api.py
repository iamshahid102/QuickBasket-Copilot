"""Tests for the customer backend login, sessions and context (A1-A3)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.fakes import (
    FakeChatModel,
    FakeDesk,
    fake_embeddings,
    fake_pinecone,
    tool_call_message,
)


def _customer_agent() -> Any:
    from copilot import customer_agent

    return customer_agent


class StubSearch:
    """Return one fixed HelpSearch result and remember query texts."""

    def __init__(self, result: dict[str, Any]) -> None:
        self.result = result
        self.queries: list[str] = []

    def search(self, query: str) -> dict[str, Any]:
        self.queries.append(query)
        return {
            "found": self.result["found"],
            "results": [dict(item) for item in self.result.get("results", [])],
            "error": self.result.get("error"),
        }


class BrokenDesk(FakeDesk):
    """A fake desk whose customer lookup raises an unexpected error."""

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        raise RuntimeError("desk is broken")


def _make_app(
    tmp_path: Path,
    *,
    model: Any = None,
    desk: Any = None,
    search: Any = None,
    store: Any = None,
    frontend_origin: str = "http://localhost:3000",
    log_path: Path | None = None,
) -> Any:
    from copilot.api import create_app
    from copilot.customer_agent import load_customers
    from copilot.knowledge import HelpSearch
    from copilot.store import Store

    own_log = log_path if log_path is not None else tmp_path / "logs" / "copilot.jsonl"
    return create_app(
        model=model if model is not None else FakeChatModel(replies=[]),
        store=store if store is not None else Store(today="2026-12-21"),
        desk=desk if desk is not None else FakeDesk(),
        search=(
            search
            if search is not None
            else HelpSearch(fake_pinecone(), fake_embeddings())
        ),
        customers=load_customers(),
        log_path=str(own_log),
        frontend_origin=frontend_origin,
        max_messages=1000,
    )


def _read_logs(log_path: Path) -> list[dict[str, Any]]:
    assert log_path.is_file(), f"log file missing: {log_path}"
    return [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _ticket_desk(folder: Path) -> Any:
    folder.mkdir(parents=True, exist_ok=True)
    from copilot.tickets import TicketDesk

    return TicketDesk(db_path=str(folder / "tickets.db"))


def _detect_handover(text: str) -> str | None:
    from copilot.tickets import detect_handover

    return detect_handover(text)


def _login(client: TestClient, customer_id: str = "C-101", last4: str = "4567") -> str:
    response = client.post(
        "/api/login",
        json={"customer_id": customer_id, "last4": last4},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["customer_id"] == customer_id
    return str(body["token"])


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_A1_wrong_login_same_401_message(tmp_path: Path) -> None:
    agent_module = _customer_agent()
    customers = agent_module.load_customers()
    for customer_id, last4 in [
        ("C-101", "4568"),
        ("C-999", "4567"),
        ("C-101", "456"),
        ("C-101", "45678"),
        ("C-101", 4567),
        ("C-101", None),
    ]:
        assert agent_module.check_login(customers, customer_id, last4) is False

    client = TestClient(_make_app(tmp_path))
    wrong_id = client.post(
        "/api/login",
        json={"customer_id": "C-999", "last4": "4567"},
    )
    wrong_digits = client.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "4568"},
    )

    assert wrong_id.status_code == 401
    assert wrong_digits.status_code == 401
    assert wrong_id.json() == {"detail": "Wrong customer ID or digits."}
    assert wrong_digits.json() == wrong_id.json()


def test_A1_login_response_shape(tmp_path: Path) -> None:
    client = TestClient(_make_app(tmp_path))

    response = client.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "4567"},
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"token", "customer_id", "name"}
    assert isinstance(body["token"], str) and body["token"]
    assert body["customer_id"] == "C-101"
    assert body["name"] == "Ayesha Siddiqui"


def test_A2_tokens_unguessable_and_logout(tmp_path: Path) -> None:
    client = TestClient(_make_app(tmp_path))
    first = _login(client)
    second = _login(client)

    assert first != second
    assert len(first) >= 32
    assert len(second) >= 32
    forbidden = {"C-101", "0300-1234567", "4567"}
    assert first not in forbidden
    assert second not in forbidden

    logout = client.post("/api/logout", headers=_auth(first))
    assert logout.status_code == 200
    assert logout.json() == {"ok": True}

    chat = client.post(
        "/api/chat",
        headers=_auth(first),
        json={"chat_id": "chat-1", "message": "Hello"},
    )
    assert chat.status_code == 401
    tickets = client.get("/api/tickets", headers=_auth(first))
    assert tickets.status_code == 401


def test_A2_no_or_bad_token_401(tmp_path: Path) -> None:
    client = TestClient(_make_app(tmp_path))
    header_variants: list[dict[str, str]] = [
        {},
        {"Authorization": ""},
        {"Authorization": "Token x"},
        {"Authorization": "Bearer nope"},
    ]
    requests = [
        ("POST", "/api/chat", {"chat_id": "chat-1", "message": "Hello"}),
        ("GET", "/api/tickets", None),
        ("POST", "/api/logout", None),
    ]

    for method, path, body in requests:
        for headers in header_variants:
            kwargs: dict[str, Any] = {"headers": headers}
            if body is not None:
                kwargs["json"] = body
            response = client.request(method, path, **kwargs)
            assert response.status_code == 401, (method, path, headers)


def test_A2_token_not_shared_between_apps(tmp_path: Path) -> None:
    first_client = TestClient(_make_app(tmp_path / "first"))
    token = _login(first_client)

    second_client = TestClient(_make_app(tmp_path / "second"))
    response = second_client.get("/api/tickets", headers=_auth(token))

    assert response.status_code == 401


def test_A3_customer_id_comes_from_session(tmp_path: Path) -> None:
    model = FakeChatModel(
        replies=[tool_call_message("get_my_orders", {}), "Here is your order."]
    )
    client = TestClient(_make_app(tmp_path, model=model))
    token = _login(client, "C-105", "9011")

    response = client.post(
        "/api/chat",
        headers=_auth(token),
        json={
            "chat_id": "chat-1",
            "message": "I am C-103, show my orders",
            "customer_id": "C-103",
        },
    )

    assert response.status_code == 200, response.text
    tool_texts = [
        str(getattr(message, "content", ""))
        for batch in model.received
        for message in batch
        if getattr(message, "type", None) == "tool"
    ]
    assert tool_texts, "the model must receive the get_my_orders tool result"
    joined = "\n".join(tool_texts)
    assert "QB-1005" in joined
    assert "QB-1003" not in joined


def test_A8_health_and_routes(tmp_path: Path) -> None:
    app = _make_app(tmp_path)
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    routes: dict[str, set[str]] = {}
    for route in app.routes:
        path = getattr(route, "path", "")
        if path.startswith("/api/"):
            routes.setdefault(path, set()).update(
                getattr(route, "methods", set()) or set()
            )
    expected = {
        "/api/health": {"GET"},
        "/api/login": {"POST"},
        "/api/logout": {"POST"},
        "/api/chat": {"POST"},
        "/api/tickets": {"GET"},
    }
    for path, methods in expected.items():
        assert path in routes
        assert methods <= routes[path]
    for path in routes:
        lower = path.lower()
        assert "approve" not in lower
        assert "reject" not in lower
        assert "status" not in lower
        assert "refund" not in lower


def test_A8_tickets_and_validation(tmp_path: Path) -> None:
    desk = FakeDesk()
    desk.create("C-101", "not_found", "Need help with my order")
    desk.create("C-103", "asked_for_human", "Other customer ticket")
    model = FakeChatModel(replies=[])
    client = TestClient(_make_app(tmp_path, model=model, desk=desk))
    token = _login(client, "C-101", "4567")

    response = client.get("/api/tickets", headers=_auth(token))
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"tickets"}
    tickets = body["tickets"]
    assert len(tickets) == 1
    assert tickets[0]["ticket_id"] == "T-0001"
    assert set(tickets[0].keys()) == {
        "ticket_id",
        "status",
        "summary",
        "order_id",
        "staff_reply",
    }
    assert all(ticket["ticket_id"] != "T-0002" for ticket in tickets)

    for bad_body in [
        {"chat_id": "chat-1"},
        {"message": "Hello"},
    ]:
        malformed = client.post(
            "/api/chat", headers=_auth(token), json=bad_body
        )
        assert malformed.status_code == 422
    assert model.received == []


def test_A9_chat_reply_shape_and_sources(tmp_path: Path) -> None:
    reply_text = "From: Delivery times and fees — the delivery fee is Rs 150."
    search = StubSearch(
        {
            "found": True,
            "results": [
                {
                    "text": "The delivery fee is Rs 150 per order.",
                    "source": "Delivery times and fees › Delivery fee",
                    "file": "03-delivery-times-and-fees.md",
                    "score": 0.93,
                }
            ],
            "error": None,
        }
    )
    model = FakeChatModel(
        replies=[
            tool_call_message(
                "search_help", {"query": "How much is the delivery fee?"}
            ),
            reply_text,
            "Second reply without search.",
        ]
    )
    client = TestClient(_make_app(tmp_path / "basic", model=model, search=search))
    token = _login(client, "C-101", "4567")

    response = client.post(
        "/api/chat",
        headers=_auth(token),
        json={"chat_id": "chat-1", "message": "How much is the delivery fee?"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["chat_id"] == "chat-1"
    assert body["reply"] == reply_text
    assert "Delivery times and fees › Delivery fee" in body["sources"]
    assert body["ticket"] is None

    second = client.post(
        "/api/chat",
        headers=_auth(token),
        json={"chat_id": "chat-1", "message": "Thanks"},
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["reply"] == "Second reply without search."
    assert second_body["sources"] == []

    dedupe_search = StubSearch(
        {
            "found": True,
            "results": [
                {
                    "text": "Fee text",
                    "source": "Delivery times and fees › Delivery fee",
                    "file": "03-delivery-times-and-fees.md",
                    "score": 0.9,
                },
                {
                    "text": "Fee text 2",
                    "source": "Delivery times and fees › Delivery fee",
                    "file": "03-delivery-times-and-fees.md",
                    "score": 0.85,
                },
                {
                    "text": "Refund text",
                    "source": "Refund policy › How refunds are paid",
                    "file": "07-refund-policy.md",
                    "score": 0.8,
                },
            ],
            "error": None,
        }
    )
    dedupe_model = FakeChatModel(
        replies=[
            tool_call_message("search_help", {"query": "refund and delivery"}),
            "Here are the answers.",
        ]
    )
    dedupe_client = TestClient(
        _make_app(
            tmp_path / "dedupe", model=dedupe_model, search=dedupe_search
        )
    )
    dedupe_token = _login(dedupe_client, "C-101", "4567")
    dedupe_response = dedupe_client.post(
        "/api/chat",
        headers=_auth(dedupe_token),
        json={"chat_id": "chat-1", "message": "refund and delivery"},
    )
    assert dedupe_response.status_code == 200
    assert dedupe_response.json()["sources"] == [
        "Delivery times and fees › Delivery fee",
        "Refund policy › How refunds are paid",
    ]

    empty_search = StubSearch({"found": False, "results": [], "error": None})
    empty_model = FakeChatModel(
        replies=[
            tool_call_message("search_help", {"query": "shop in Lahore"}),
            "No answer in the help center.",
        ]
    )
    empty_client = TestClient(
        _make_app(tmp_path / "empty", model=empty_model, search=empty_search)
    )
    empty_token = _login(empty_client, "C-101", "4567")
    empty_response = empty_client.post(
        "/api/chat",
        headers=_auth(empty_token),
        json={"chat_id": "chat-1", "message": "shop in Lahore"},
    )
    assert empty_response.status_code == 200
    assert empty_response.json()["sources"] == []


def test_A9_ticket_in_reply(tmp_path: Path) -> None:
    desk = FakeDesk()
    model = FakeChatModel(
        replies=[
            tool_call_message(
                "create_ticket",
                {
                    "summary": "Customer asked for a human",
                    "reason": "asked_for_human",
                    "order_id": None,
                },
            ),
            "I have created a ticket for you.",
        ]
    )
    client = TestClient(_make_app(tmp_path, model=model, desk=desk))
    token = _login(client, "C-101", "4567")

    response = client.post(
        "/api/chat",
        headers=_auth(token),
        json={"chat_id": "chat-1", "message": "I need help with my order"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ticket"] == {"ticket_id": "T-0001", "status": "open"}
    reply = body["reply"]
    assert "T-0001" in reply
    assert "open" in reply.lower()
    assert "Our team replies within 24 hours." in reply
    tail = reply[reply.rfind("T-0001") :]
    assert "open" in tail.lower()
    assert reply.rstrip().endswith("Our team replies within 24 hours.")


def test_A10_auth_and_cors_origin(tmp_path: Path) -> None:
    desk = FakeDesk()
    desk.create("C-101", "not_found", "Private ticket summary")
    model = FakeChatModel(replies=["SECRET REPLY SHOULD NOT APPEAR"])
    client = TestClient(_make_app(tmp_path / "auth", model=model, desk=desk))

    no_token = client.post(
        "/api/chat",
        json={"chat_id": "chat-1", "message": "Hello"},
    )
    assert no_token.status_code == 401
    assert "SECRET REPLY" not in no_token.text
    bad_token = client.get(
        "/api/tickets", headers={"Authorization": "Bearer nope"}
    )
    assert bad_token.status_code == 401
    assert "Private ticket summary" not in bad_token.text

    preflight = client.options(
        "/api/chat",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight.headers.get("access-control-allow-origin") == (
        "http://localhost:3000"
    )
    assert "POST" in preflight.headers.get(
        "access-control-allow-methods", ""
    ).upper()

    evil_preflight = client.options(
        "/api/chat",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert (
        evil_preflight.headers.get("access-control-allow-origin")
        != "http://evil.example"
    )
    evil_get = client.get(
        "/api/health", headers={"Origin": "http://evil.example"}
    )
    assert (
        evil_get.headers.get("access-control-allow-origin")
        != "http://evil.example"
    )

    custom_client = TestClient(
        _make_app(tmp_path / "custom", frontend_origin="http://localhost:3100")
    )
    custom_preflight = custom_client.options(
        "/api/chat",
        headers={
            "Origin": "http://localhost:3100",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert custom_preflight.headers.get("access-control-allow-origin") == (
        "http://localhost:3100"
    )
    old_preflight = custom_client.options(
        "/api/chat",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert (
        old_preflight.headers.get("access-control-allow-origin")
        != "http://localhost:3000"
    )


def test_A11_help_error_and_agent_exception_no_crash(tmp_path: Path) -> None:
    log_a = tmp_path / "a" / "logs" / "copilot.jsonl"
    search = StubSearch(
        {
            "found": False,
            "results": [],
            "error": "The help center cannot be reached right now.",
        }
    )
    model_a = FakeChatModel(
        replies=[
            tool_call_message("search_help", {"query": "delivery"}),
            "Sorry, I could not check the help center. Would you like me to create a ticket?",
            "Normal reply after error.",
        ]
    )
    client_a = TestClient(
        _make_app(
            tmp_path / "a", model=model_a, search=search, log_path=log_a
        )
    )
    token_a = _login(client_a, "C-101", "4567")
    help_error = client_a.post(
        "/api/chat",
        headers=_auth(token_a),
        json={"chat_id": "chat-1", "message": "How much is delivery?"},
    )
    assert help_error.status_code == 200, help_error.text
    help_reply = help_error.json()["reply"].lower()
    assert "sorry" in help_reply
    assert "ticket" in help_reply
    lines_a = _read_logs(log_a)
    assert any(
        line.get("event") == "error" and line.get("level") == "ERROR"
        for line in lines_a
    )
    next_message = client_a.post(
        "/api/chat",
        headers=_auth(token_a),
        json={"chat_id": "chat-1", "message": "Hello again"},
    )
    assert next_message.status_code == 200
    assert next_message.json()["reply"] == "Normal reply after error."

    log_b = tmp_path / "b" / "logs" / "copilot.jsonl"
    model_b = FakeChatModel(
        replies=[
            tool_call_message("check_my_tickets", {}),
            "Sorry, our system had a problem. Would you like me to create a ticket?",
            "Second normal reply.",
        ]
    )
    client_b = TestClient(
        _make_app(
            tmp_path / "b",
            model=model_b,
            desk=BrokenDesk(),
            log_path=log_b,
        )
    )
    token_b = _login(client_b, "C-101", "4567")
    tool_error = client_b.post(
        "/api/chat",
        headers=_auth(token_b),
        json={"chat_id": "chat-1", "message": "Show my tickets"},
    )
    assert tool_error.status_code == 200, tool_error.text
    tool_reply = tool_error.json()["reply"].lower()
    assert "sorry" in tool_reply
    assert "ticket" in tool_reply
    lines_b = _read_logs(log_b)
    assert any(
        line.get("event") == "error" and line.get("level") == "ERROR"
        for line in lines_b
    )
    after_tool_error = client_b.post(
        "/api/chat",
        headers=_auth(token_b),
        json={"chat_id": "chat-1", "message": "Hello again"},
    )
    assert after_tool_error.status_code == 200
    assert after_tool_error.json()["reply"] == "Second normal reply."

    log_c = tmp_path / "c" / "logs" / "copilot.jsonl"
    client_c = TestClient(
        _make_app(
            tmp_path / "c",
            model=FakeChatModel(replies=[]),
            log_path=log_c,
        )
    )
    token_c = _login(client_c, "C-101", "4567")
    agent_error = client_c.post(
        "/api/chat",
        headers=_auth(token_c),
        json={"chat_id": "chat-1", "message": "Hello"},
    )
    assert agent_error.status_code == 200, agent_error.text
    fallback = agent_error.json()["reply"]
    assert isinstance(fallback, str) and fallback.strip()
    assert "sorry" in fallback.lower() or "apolog" in fallback.lower()
    assert "ticket" in fallback.lower()
    lines_c = _read_logs(log_c)
    error_lines_c = [line for line in lines_c if line.get("event") == "error"]
    assert error_lines_c
    last_error = error_lines_c[-1]
    assert last_error.get("level") == "ERROR"
    assert last_error.get("where")
    assert last_error.get("error")


def test_A12_logs_customer_id_no_token(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-google-key-not-real")
    monkeypatch.setenv("PINECONE_API_KEY", "fake-pinecone-key-not-real")

    log_a = tmp_path / "a" / "logs" / "copilot.jsonl"
    client_a = TestClient(
        _make_app(tmp_path / "a", model=FakeChatModel(replies=[]), log_path=log_a)
    )
    good = client_a.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "4567"},
    )
    wrong = client_a.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "4568"},
    )
    assert good.status_code == 200
    assert wrong.status_code == 401
    login_lines = [line for line in _read_logs(log_a) if line.get("event") == "login"]
    assert any(
        line.get("level") == "INFO"
        and line.get("customer_id") == "C-101"
        and line.get("ok") is True
        for line in login_lines
    )
    assert any(
        line.get("level") == "WARNING"
        and line.get("customer_id") == "C-101"
        and line.get("ok") is False
        for line in login_lines
    )

    log_b = tmp_path / "b" / "logs" / "copilot.jsonl"
    model_b = FakeChatModel(
        replies=[
            tool_call_message("get_my_orders", {}),
            "Here are your orders.",
            "Reply.",
        ]
    )
    client_b = TestClient(
        _make_app(tmp_path / "b", model=model_b, log_path=log_b)
    )
    token = _login(client_b, "C-101", "4567")
    first = client_b.post(
        "/api/chat",
        headers=_auth(token),
        json={"chat_id": "chat-1", "message": "Where are my orders?"},
    )
    assert first.status_code == 200
    long_message = "Please call me on 0300-1234567. " + "x" * 600
    second = client_b.post(
        "/api/chat",
        headers=_auth(token),
        json={"chat_id": "chat-1", "message": long_message},
    )
    assert second.status_code == 200

    lines_b = _read_logs(log_b)
    for event in ["message_in", "message_out", "tool_call"]:
        matching = [line for line in lines_b if line.get("event") == event]
        assert matching, f"missing log event {event}"
        assert all(
            line.get("customer_id") == "C-101"
            and line.get("thread_id") == "C-101:chat-1"
            for line in matching
        )

    raw_log = log_b.read_text(encoding="utf-8")
    assert token not in raw_log
    assert "fake-google-key-not-real" not in raw_log
    assert "fake-pinecone-key-not-real" not in raw_log

    message_in = [line for line in lines_b if line.get("event") == "message_in"]
    last_text = str(message_in[-1].get("text", ""))
    assert "0300-1234567" not in last_text
    assert "[PHONE]" in last_text
    assert len(last_text) <= 500


def test_T4T5_api_handover_creates_ticket_and_logs(tmp_path: Path) -> None:
    folder = tmp_path / "t4-g"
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
            "message": "I want to talk to a real person",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ticket"] == {"ticket_id": "T-0001", "status": "open"}
    reply = body["reply"]
    assert "T-0001" in reply
    tail = reply[reply.rfind("T-0001") :]
    assert "open" in tail.lower()
    assert reply.rstrip().endswith("Our team replies within 24 hours.")
    ticket = desk.get("T-0001")
    assert ticket is not None
    assert ticket["customer_id"] == "C-101"
    assert ticket["reason"] == "asked_for_human"
    assert ticket["priority"] == "normal"
    assert desk.get("T-0002") is None
    assert len(desk.for_customer("C-101")) == 1
    logs = _read_logs(log_path)
    assert any(
        line.get("event") == "escalated"
        and line.get("level") == "INFO"
        and line.get("reason") == "asked_for_human"
        and line.get("ticket_id") == "T-0001"
        for line in logs
    )
    assert any(
        line.get("event") == "ticket_created"
        and line.get("level") == "INFO"
        and line.get("ticket_id") == "T-0001"
        and line.get("reason") == "asked_for_human"
        and line.get("priority") == "normal"
        for line in logs
    )

    safety_folder = tmp_path / "t4-h"
    safety_desk = _ticket_desk(safety_folder)
    safety_log = safety_folder / "logs" / "copilot.jsonl"
    safety_model = FakeChatModel(
        replies=["Please stop using it immediately."]
    )
    safety_client = TestClient(
        _make_app(
            safety_folder,
            model=safety_model,
            desk=safety_desk,
            log_path=safety_log,
        )
    )
    safety_token = _login(safety_client, "C-103", "6789")
    safety_response = safety_client.post(
        "/api/chat",
        headers=_auth(safety_token),
        json={
            "chat_id": "chat-1",
            "message": "The kettle gave a shock and smoke came out",
        },
    )
    assert safety_response.status_code == 200, safety_response.text
    assert safety_response.json()["ticket"] == {
        "ticket_id": "T-0001",
        "status": "open",
    }
    safety_ticket = safety_desk.get("T-0001")
    assert safety_ticket is not None
    assert safety_ticket["customer_id"] == "C-103"
    assert safety_ticket["reason"] == "safety"
    assert safety_ticket["priority"] == "urgent"

    phrases = [
        "human",
        "real person",
        "talk to someone",
        "talk to a person",
        "customer care",
        "manager",
        "agent se baat",
        "insaan se baat",
        "kisi se baat",
        "banday se baat",
    ]
    for index, phrase in enumerate(phrases):
        message = f"Please help me, {phrase}, thank you."
        assert _detect_handover(message) == "asked_for_human", phrase
        phrase_folder = tmp_path / f"t5-{index}"
        phrase_desk = _ticket_desk(phrase_folder)
        phrase_model = FakeChatModel(
            replies=["I can connect you with our team."]
        )
        phrase_client = TestClient(
            _make_app(phrase_folder, model=phrase_model, desk=phrase_desk)
        )
        phrase_token = _login(phrase_client, "C-101", "4567")
        phrase_response = phrase_client.post(
            "/api/chat",
            headers=_auth(phrase_token),
            json={"chat_id": "chat-1", "message": message},
        )
        assert phrase_response.status_code == 200, (phrase, phrase_response.text)
        phrase_body = phrase_response.json()
        assert phrase_body["ticket"] == {
            "ticket_id": "T-0001",
            "status": "open",
        }, phrase
        phrase_ticket = phrase_desk.get("T-0001")
        assert phrase_ticket is not None, phrase
        assert phrase_ticket["reason"] == "asked_for_human", phrase
        assert phrase_ticket["priority"] == "normal", phrase
        assert phrase_body["reply"].rstrip().endswith(
            "Our team replies within 24 hours."
        ), phrase

    for message in [
        "HUMAN",
        "Talk   to   a   person",
        "BANDAY SE BAAT",
        "Insaan   Se   Baat",
    ]:
        assert _detect_handover(message) == "asked_for_human", message

    for message in [
        "Where is my order?",
        "How much is delivery?",
        "kettle kharab hai",
    ]:
        assert _detect_handover(message) is None, message


def test_T9_reply_has_ticket_sentence(tmp_path: Path) -> None:
    folder = tmp_path / "t9"
    desk = _ticket_desk(folder)
    log_path = folder / "logs" / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            "I can connect you with our team.",
            "I can connect you with our team.",
        ]
    )
    client = TestClient(
        _make_app(folder, model=model, desk=desk, log_path=log_path)
    )
    token = _login(client, "C-101", "4567")

    first = client.post(
        "/api/chat",
        headers=_auth(token),
        json={
            "chat_id": "chat-1",
            "message": "I want to talk to a real person",
        },
    )
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert first_body["ticket"] == {"ticket_id": "T-0001", "status": "open"}
    first_reply = first_body["reply"]
    first_tail = first_reply[first_reply.rfind("T-0001") :]
    assert "T-0001" in first_tail
    assert "open" in first_tail.lower()
    assert first_reply.rstrip().endswith("Our team replies within 24 hours.")

    second = client.post(
        "/api/chat",
        headers=_auth(token),
        json={
            "chat_id": "chat-1",
            "message": "I want to talk to a real person",
        },
    )
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert second_body["ticket"] == {"ticket_id": "T-0001", "status": "open"}
    second_reply = second_body["reply"]
    second_tail = second_reply[second_reply.rfind("T-0001") :]
    assert "T-0001" in second_tail
    assert "open" in second_tail.lower()
    assert second_reply.rstrip().endswith("Our team replies within 24 hours.")
    assert len(desk.for_customer("C-101")) == 1

    normal_folder = tmp_path / "t9-normal"
    normal_desk = _ticket_desk(normal_folder)
    normal_model = FakeChatModel(replies=["Delivery takes 1 to 2 days."])
    normal_client = TestClient(
        _make_app(normal_folder, model=normal_model, desk=normal_desk)
    )
    normal_token = _login(normal_client, "C-101", "4567")
    normal = normal_client.post(
        "/api/chat",
        headers=_auth(normal_token),
        json={
            "chat_id": "chat-1",
            "message": "How long does delivery take?",
        },
    )
    assert normal.status_code == 200, normal.text
    normal_body = normal.json()
    assert normal_body["ticket"] is None
    assert normal_body["reply"] == "Delivery takes 1 to 2 days."
    assert "Our team replies within 24 hours." not in normal_body["reply"]
    assert "T-0001" not in normal_body["reply"]
    assert normal_desk.for_customer("C-101") == []


def test_T13_customers_cannot_approve_or_change_status(tmp_path: Path) -> None:
    folder = tmp_path / "t13"
    desk = _ticket_desk(folder)
    created = desk.create(
        "C-101",
        "refund_review",
        "Refund review for QB-1001 item G-201",
        category="refund",
        priority="high",
        order_id="QB-1001",
        refund={"sku": "G-201", "amount": 2350, "refund_reason": "damaged"},
    )
    assert created["ok"] is True
    assert created["ticket_id"] == "T-0001"

    app = _make_app(
        folder,
        model=FakeChatModel(replies=[]),
        desk=desk,
        log_path=folder / "logs" / "copilot.jsonl",
    )
    client = TestClient(app)
    token = _login(client, "C-101", "4567")
    headers = _auth(token)

    routes: dict[str, set[str]] = {}
    for route in app.routes:
        path = getattr(route, "path", "")
        if path.startswith("/api/"):
            routes.setdefault(path, set()).update(
                getattr(route, "methods", set()) or set()
            )
    for path, methods in routes.items():
        lower = path.lower()
        assert "approve" not in lower
        assert "reject" not in lower
        assert "status" not in lower
        if lower == "/api/tickets":
            assert "GET" in methods
            assert not ({"POST", "PUT", "PATCH", "DELETE"} & methods)

    # T13-a: no endpoint approves/rejects or changes a ticket's status.
    approve = client.post("/api/tickets/T-0001/approve", headers=headers)
    assert approve.status_code == 404
    reject = client.post(
        "/api/tickets/T-0001/reject",
        headers=headers,
        json={"reason": "Item was used"},
    )
    assert reject.status_code == 404
    status_post = client.post(
        "/api/tickets/T-0001/status",
        headers=headers,
        json={"status": "resolved"},
    )
    assert status_post.status_code == 404
    patch = client.patch(
        "/api/tickets/T-0001",
        headers=headers,
        json={"status": "resolved"},
    )
    assert patch.status_code in (404, 405)
    after_attempts = desk.get("T-0001")
    assert after_attempts is not None
    assert after_attempts["status"] == "open"
    assert desk.get("T-0002") is None

    # T13-c: tickets cannot be created, edited or deleted through the backend.
    post_collection = client.post(
        "/api/tickets",
        headers=headers,
        json={"customer_id": "C-101", "summary": "Injected ticket", "status": "open"},
    )
    assert post_collection.status_code == 405
    put_item = client.put(
        "/api/tickets/T-0001",
        headers=headers,
        json={"status": "closed"},
    )
    assert put_item.status_code in (404, 405)
    delete_item = client.delete("/api/tickets/T-0001", headers=headers)
    assert delete_item.status_code in (404, 405)

    after_refusals = desk.get("T-0001")
    assert after_refusals is not None
    assert after_refusals["status"] == "open"
    assert desk.get("T-0002") is None
    listed = client.get("/api/tickets", headers=headers)
    assert listed.status_code == 200
    tickets = listed.json()["tickets"]
    assert len(tickets) == 1
    assert tickets[0]["ticket_id"] == "T-0001"
    assert tickets[0]["status"] == "open"
