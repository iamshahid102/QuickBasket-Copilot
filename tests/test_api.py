"""Tests for the customer backend login, sessions and context (A1-A3)."""

from __future__ import annotations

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


def _make_app(tmp_path: Path, *, model: Any = None) -> Any:
    from copilot.api import create_app
    from copilot.customer_agent import load_customers
    from copilot.knowledge import HelpSearch
    from copilot.store import Store

    return create_app(
        model=model if model is not None else FakeChatModel(replies=[]),
        store=Store(today="2026-12-21"),
        desk=FakeDesk(),
        search=HelpSearch(fake_pinecone(), fake_embeddings()),
        customers=load_customers(),
        log_path=str(tmp_path / "logs" / "copilot.jsonl"),
    )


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
