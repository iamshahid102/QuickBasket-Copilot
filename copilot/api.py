"""FastAPI backend for the QuickBasket customer assistant (A1, A2, A8-A12)."""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from copilot import config
from copilot.customer_agent import (
    build_customer_agent,
    check_login,
    load_customers,
)
from copilot.knowledge import HelpSearch
from copilot.logs import log_event
from copilot.store import Store


class LoginRequest(BaseModel):
    """Login body with the customer ID and phone last 4 digits (A1)."""

    customer_id: Any
    last4: Any


class ChatRequest(BaseModel):
    """Chat body for one customer message (A8, A9)."""

    chat_id: str
    message: str


def _bearer_token(authorization: str | None) -> str | None:
    """Return the token from an Authorization: Bearer header, if valid."""
    if not authorization:
        return None
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer":
        return None
    token = token.strip()
    return token or None


def _default_search() -> HelpSearch:
    """Build the help search from backend settings."""
    return HelpSearch(
        config.get_vector_client(),
        config.get_embeddings(),
        index=config._setting("PINECONE_INDEX"),
        namespace=config._setting("PINECONE_NAMESPACE"),
        min_score=float(config._setting("MIN_SCORE")),
    )


def _default_desk() -> Any:
    """Build the SQLite ticket desk from backend settings."""
    from copilot.tickets import TicketDesk

    return TicketDesk(db_path=config._setting("DB_PATH"))


def create_app(
    model: Any = None,
    store: Any = None,
    desk: Any = None,
    search: Any = None,
    customers: dict[str, dict[str, Any]] | None = None,
    log_path: str | Path = "logs/copilot.jsonl",
    frontend_origin: str | None = None,
    max_messages: int | None = None,
) -> FastAPI:
    """Create a FastAPI app with its own sessions, rate state and agent."""
    own_model = model if model is not None else config.get_model()
    own_store = store if store is not None else Store(today=config.store_today())
    own_desk = desk if desk is not None else _default_desk()
    own_search = search if search is not None else _default_search()
    own_customers = customers if customers is not None else load_customers()
    own_origin = (
        frontend_origin
        if frontend_origin is not None
        else config._setting("FRONTEND_ORIGIN")
    )
    own_max_messages = (
        max_messages
        if max_messages is not None
        else config._int_setting("MAX_MESSAGES_PER_10_MIN")
    )

    sessions: dict[str, str] = {}
    agent = build_customer_agent(
        model=own_model,
        store=own_store,
        desk=own_desk,
        search=own_search,
        customers=own_customers,
        log_path=log_path,
    )

    app = FastAPI(title="QuickBasket Customer Assistant")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[own_origin],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.sessions = sessions
    app.state.max_messages = own_max_messages
    app.state.agent = agent

    def require_token(request: Request) -> str:
        """Return the app's valid session token from the request header (A2)."""
        token = _bearer_token(request.headers.get("authorization"))
        if token is None or token not in sessions:
            raise HTTPException(status_code=401, detail="Not authenticated.")
        return token

    def current_customer(token: str = Depends(require_token)) -> str:
        """Return the logged-in customer ID for a valid bearer token (A2, A3)."""
        return sessions[token]

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Return the public backend health check (A8)."""
        return {"status": "ok"}

    @app.post("/api/login")
    def login(body: LoginRequest) -> dict[str, str]:
        """Log in with customer ID and last 4 phone digits (A1, A2)."""
        raw_id = body.customer_id
        shown_id = raw_id.strip() if isinstance(raw_id, str) else raw_id
        if not check_login(own_customers, raw_id, body.last4):
            log_event(
                log_path,
                "login",
                level="WARNING",
                customer_id=shown_id,
                ok=False,
            )
            raise HTTPException(
                status_code=401,
                detail="Wrong customer ID or digits.",
            )

        customer_id = raw_id.strip()
        token = secrets.token_urlsafe(32)
        sessions[token] = customer_id
        customer = own_customers[customer_id]
        log_event(
            log_path,
            "login",
            level="INFO",
            customer_id=customer_id,
            ok=True,
        )
        return {
            "token": token,
            "customer_id": customer_id,
            "name": str(customer.get("name", "")),
        }

    @app.post("/api/logout")
    def logout(token: str = Depends(require_token)) -> dict[str, bool]:
        """Stop the current bearer token from working (A2)."""
        sessions.pop(token, None)
        return {"ok": True}

    @app.get("/api/tickets")
    def tickets(
        customer_id: str = Depends(current_customer),
    ) -> dict[str, Any]:
        """List only the logged-in customer's tickets (A8)."""
        return {"tickets": own_desk.for_customer(customer_id)}

    @app.post("/api/chat")
    def chat(
        body: ChatRequest,
        customer_id: str = Depends(current_customer),
    ) -> dict[str, Any]:
        """Send one customer chat message (A8, A9; completed in Task 7)."""
        raise HTTPException(status_code=501, detail="Chat is not available yet.")

    return app
