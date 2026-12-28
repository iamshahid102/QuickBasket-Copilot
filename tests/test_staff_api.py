"""Staff authentication and role boundaries on the shared backend."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from copilot import config
from copilot.api import create_app
from copilot.knowledge import HelpSearch
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import FakeChatModel, fake_embeddings, fake_pinecone


def client_for(path: Path, password: str | None = "test-staff") -> TestClient:
    """Build an isolated offline app."""
    return TestClient(create_app(
        model=FakeChatModel(replies=[]),
        store=Store(today="2026-12-21"),
        desk=TicketDesk(":memory:"),
        search=HelpSearch(fake_pinecone(), fake_embeddings()),
        frontend_origin="http://localhost:3000",
        max_messages=20,
        log_path=path,
        staff_password=password,
    ))


def test_SB1_staff_login_and_missing_password(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "events.jsonl"
    monkeypatch.setenv("STAFF_PASSWORD", "")
    assert config.staff_password() == ""
    disabled = client_for(path, None)
    url = "/api/staff/login"
    body = {"password": "test-staff"}
    response = disabled.post(url, json=body)
    assert response.status_code == 503
    assert response.json() == {"detail": "Staff login is not configured."}

    monkeypatch.setenv("STAFF_PASSWORD", "test-staff")
    client = client_for(path, None)
    for wrong in ("bad-password", "", 123, None, ["test-staff"]):
        response = client.post(url, json={"password": wrong})
        assert response.status_code == 401
        assert response.json() == {"detail": "Wrong staff password."}

    response = client.post(url, json=body)
    assert response.status_code == 200
    token = response.json()["token"]
    assert len(token) >= 32
    assert response.json() == {"token": token, "name": "Support staff"}
    raw = path.read_text(encoding="utf-8")
    assert all(secret not in raw for secret in ("test-staff", "bad-password", token))
    events = [json.loads(line) for line in raw.splitlines()]
    assert [row["ok"] for row in events] == [False] * 6 + [True]
    for row in events:
        assert row["event"] == "staff_login"
        assert row["level"] == ("INFO" if row["ok"] else "WARNING")


def test_SB2_staff_token_isolation_and_logout(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    client = client_for(path)
    customer = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"})
    customer_token = customer.json()["token"]
    staff = client.post("/api/staff/login", json={"password": "test-staff"})
    token = staff.json()["token"]
    assert token != customer_token
    headers = {"Authorization": f"Bearer {token}"}
    logout = "/api/staff/logout"
    assert client_for(path).post(logout, headers=headers).status_code == 401

    # Walk the registered routes so later ticket and approval actions are covered too.
    routes = client.get("/openapi.json").json()["paths"]
    assert logout in routes
    for url, methods in routes.items():
        if url in {"/api/login", "/api/staff/login", "/api/health"}:
            continue
        is_staff = url.startswith("/api/staff/")
        wrong = customer_token if is_staff else token
        for method in methods:
            for value in (None, "invalid", wrong):
                forged = {"X-Role": "staff" if is_staff else "customer"}
                if value:
                    forged["Authorization"] = f"Bearer {value}"
                response = client.request(
                    method, url.replace("{ticket_id}", "T-0001"), headers=forged, json={}
                )
                assert response.status_code == 401, url
                assert set(response.json()) == {"detail"}

    assert client.post(logout, headers=headers).json() == {"ok": True}
    assert client.post(logout, headers=headers).status_code == 401
    customer_headers = {"Authorization": f"Bearer {customer_token}"}
    assert client.get("/api/tickets", headers=customer_headers).status_code == 200
