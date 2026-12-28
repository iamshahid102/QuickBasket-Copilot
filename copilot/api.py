"""FastAPI backend for the QuickBasket customer assistant (A1, A2, A8-A12)."""

from __future__ import annotations

import secrets
import time
from collections.abc import AsyncIterator
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import APIRouter, Body, Depends, FastAPI, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from copilot import config
from copilot.customer_agent import (
    build_customer_agent,
    chat_once,
    check_login,
    load_customers,
)
from copilot.knowledge import HelpSearch
from copilot.logs import (
    last_log_lines,
    log_event,
    redact_credentials,
    request_password,
    summarize_logs,
)
from copilot.safety import mask_pii
from copilot.staff_chat import (
    NoPendingRefund,
    StaffChat,
    resume_staff_message,
    run_staff_message,
)
from copilot.store import Store
from copilot.tickets import (
    REASONS,
    approve_refund_ticket,
    detect_handover,
    reject_refund_ticket,
)
from copilot.triage import TicketTriage, triage_message

CHAT_ERROR_REPLY = (
    "Sorry, something went wrong on our side. "
    "Please try again, or I can create a ticket for you."
)
RATE_LIMIT_DETAIL = "Too many messages. Please wait a few minutes and try again."
LOGIN_LOCK_DETAIL = "Too many tries. Try again in 10 minutes."
WINDOW_SECONDS = 600
MAX_WRONG_LOGINS = 5


def _safe_fields(value: Any) -> Any:
    """Redact string values without altering the JSON schema."""
    if isinstance(value, str):
        return redact_credentials(value)
    if isinstance(value, list):
        return [_safe_fields(item) for item in value]
    if isinstance(value, dict):
        return {key: _safe_fields(item) for key, item in value.items()}
    return value


class ProtectedResponse(JSONResponse):
    """Prevent credentials in free text from reaching the browser."""

    def render(self, content: Any) -> bytes:
        return super().render(_safe_fields(content))


def _now() -> float:
    """Return current epoch seconds; tests replace this with a fake clock."""
    return time.time()


class LoginRequest(BaseModel):
    """Login body with the customer ID and phone last 4 digits (A1)."""

    customer_id: Any
    last4: Any


class StaffLoginRequest(BaseModel):
    """Handle invalid password types with the same generic login failure."""

    password: Any = None


class TriageRequest(BaseModel):
    """One support message for staff classification."""

    message: str


class ApprovalRequest(BaseModel):
    """Staff decision for the pending refund in one chat."""

    chat_id: str
    decision: str
    reason: str = ""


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


def _default_store() -> Store:
    """Build the SQLite-backed store from backend settings (T1, X3)."""
    return Store(today=config.store_today(), db_path=config._setting("DB_PATH"))


def _append_ticket_sentence(reply: str, ticket: dict[str, Any]) -> str:
    """End the reply with the ticket number, status and 24-hours sentence (T9)."""
    ticket_id = str(ticket.get("ticket_id") or "")
    if not ticket_id:
        return reply
    status = str(ticket.get("status") or "open")
    base = reply.rstrip()
    sentence = (
        f"Ticket {ticket_id} is {status}. Our team replies within 24 hours."
    )
    if (
        ticket_id in base
        and base.endswith("Our team replies within 24 hours.")
    ):
        return base
    return f"{base} {sentence}" if base else sentence


def create_app(
    model: Any = None,
    store: Any = None,
    desk: Any = None,
    search: Any = None,
    customers: dict[str, dict[str, Any]] | None = None,
    log_path: str | Path = "logs/copilot.jsonl",
    frontend_origin: str | None = None,
    max_messages: int | None = None,
    staff_password: str | None = None,
) -> FastAPI:
    """Create a FastAPI app with its own sessions, rate state and agent."""
    own_model = model if model is not None else config.get_model()
    own_store = store if store is not None else _default_store()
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
    staff_sessions: set[str] = set()
    password = config.staff_password() if staff_password is None else staff_password
    message_times: dict[str, list[float]] = {}
    login_failures: dict[str, list[float]] = {}
    locks: dict[str, float] = {}
    agent = build_customer_agent(
        model=own_model,
        store=own_store,
        desk=own_desk,
        search=own_search,
        customers=own_customers,
        log_path=log_path,
    )

    staff_agent = StaffChat(own_model, own_store, log_path)

    async def credential_scope() -> AsyncIterator[None]:
        """Scope log and response masking to this app's request."""
        marker = request_password.set(password)
        try:
            yield
        finally:
            request_password.reset(marker)

    app = FastAPI(
        title="QuickBasket Support Copilot",
        dependencies=[Depends(credential_scope)],
        default_response_class=ProtectedResponse,
    )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        """Keep malformed staff input out of validation responses."""
        if request.url.path.startswith("/api/staff/"):
            return JSONResponse({"detail": "Invalid staff request."}, status_code=422)
        return await request_validation_exception_handler(request, exc)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[own_origin],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.sessions = sessions
    app.state.max_messages = own_max_messages
    app.state.message_times = message_times
    app.state.login_failures = login_failures
    app.state.locks = locks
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

    def require_staff(request: Request) -> str:
        """Authorize only staff sessions issued by this app."""
        token = _bearer_token(request.headers.get("authorization"))
        if token is None or token not in staff_sessions:
            raise HTTPException(status_code=401, detail="Not authenticated.")
        return token

    @app.post("/api/staff/login", response_class=JSONResponse)
    def staff_login(body: StaffLoginRequest) -> dict[str, str]:
        """Authenticate staff without writing credentials to the audit log."""
        ok = (
            bool(password)
            and isinstance(body.password, str)
            and secrets.compare_digest(body.password.encode(), password.encode())
        )
        log_event(log_path, "staff_login", level="INFO" if ok else "WARNING", ok=ok)
        if not password:
            raise HTTPException(status_code=503, detail="Staff login is not configured.")
        if not ok:
            raise HTTPException(status_code=401, detail="Wrong staff password.")
        token = secrets.token_urlsafe(32)
        staff_sessions.add(token)
        return {"token": token, "name": "Support staff"}

    @app.post("/api/staff/logout")
    def staff_logout(token: str = Depends(require_staff)) -> dict[str, bool]:
        """Revoke this staff session without changing customer sessions."""
        staff_sessions.discard(token)
        return {"ok": True}

    @app.post("/api/staff/chat", dependencies=[Depends(require_staff)])
    def staff_chat(body: ChatRequest) -> dict[str, Any]:
        """Run one protected Phase 1 chat turn."""
        result = run_staff_message(staff_agent, body.chat_id, redact_credentials(body.message), log_path)
        return {"chat_id": body.chat_id, **result}

    @app.post("/api/staff/chat/approval", dependencies=[Depends(require_staff)])
    def staff_approval(body: ApprovalRequest) -> dict[str, Any]:
        """Apply a decision only to the selected waiting chat."""
        if body.decision not in {"approve", "reject"}:
            raise HTTPException(400, "Decision must be approve or reject.")
        try:
            result = resume_staff_message(
                staff_agent, body.chat_id, body.decision, redact_credentials(body.reason), log_path
            )
        except NoPendingRefund:
            raise HTTPException(409, "No refund waiting for approval.") from None
        return {"chat_id": body.chat_id, **result}

    @app.get("/api/staff/logs", dependencies=[Depends(require_staff)])
    def staff_logs(last: str = "20") -> dict[str, Any]:
        """Return full log counts and a bounded list of readable records."""
        digits = last.lstrip("0")
        count = int(digits) if digits.isdecimal() and len(digits) <= 3 else 0
        if not 1 <= count <= 200:
            raise HTTPException(400, "last must be an integer from 1 to 200.")
        return {
            "summary": summarize_logs(log_path),
            "lines": last_log_lines(log_path, count, include_error_details=False),
        }

    @app.post("/api/staff/triage", dependencies=[Depends(require_staff)])
    def staff_triage(body: TriageRequest) -> TicketTriage:
        """Classify one message without opening a ticket (SB7)."""
        if not body.message.strip():
            raise HTTPException(400, "Please give a message to triage.")
        try:
            return triage_message(redact_credentials(body.message), own_model)
        except Exception as exc:
            # Validation errors may include private model output.
            log_event(log_path, "error", where="staff triage", error=type(exc).__name__)
            raise HTTPException(503, "Triage is unavailable. Please try again.") from None

    tickets = APIRouter(prefix="/api/staff/tickets", dependencies=[Depends(require_staff)])
    # Keep competing staff decisions from interleaving a refund and its status change.
    ticket_lock = Lock()

    @tickets.get("")
    def staff_tickets() -> dict[str, Any]:
        """Show open tickets in the desk's priority order."""
        return {"tickets": own_desk.open_tickets()}

    @tickets.get("/{ticket_id}")
    def staff_ticket(ticket_id: str) -> dict[str, Any]:
        """Return full ticket details to staff."""
        ticket = own_desk.get(ticket_id)
        if ticket is None:
            raise HTTPException(404, "Ticket not found.")
        return ticket

    def record_change(ticket_id: str, result: dict[str, Any]) -> dict[str, Any]:
        """Audit successful changes without logging reply text or rejection reasons."""
        if not result["ok"]:
            return result
        ticket = own_desk.get(ticket_id)
        fields = {"customer_id": ticket["customer_id"], "ticket_id": ticket_id}
        if "refund_id" in result:
            log_event(
                log_path, "refund_paid", **fields,
                refund_id=result["refund_id"], amount=result["amount"],
            )
        log_event(log_path, "ticket_updated", **fields, status=ticket["status"])
        return result

    @tickets.post("/{ticket_id}/reply")
    def ticket_reply(ticket_id: str, text: str = Body(embed=True)) -> dict[str, Any]:
        """Save a reply and move the ticket to waiting_on_customer."""
        if not text.strip():
            return {"ok": False, "error": "Please give the reply text."}
        with ticket_lock:
            result = record_change(ticket_id, own_desk.reply(ticket_id, redact_credentials(text)))
        if result["ok"]:
            return {"ok": True, "ticket_id": ticket_id, "status": "waiting_on_customer"}
        return result

    @tickets.post("/{ticket_id}/status")
    def ticket_status(ticket_id: str, status: str = Body(embed=True)) -> dict[str, Any]:
        """Apply an allowed desk transition."""
        with ticket_lock:
            result = record_change(ticket_id, own_desk.set_status(ticket_id, status))
        if result["ok"]:
            return {"ok": True, "ticket_id": ticket_id, "status": status}
        return result

    @tickets.post("/{ticket_id}/approve-refund")
    def ticket_approve(ticket_id: str) -> dict[str, Any]:
        """Recheck the refund through the store before resolving the ticket."""
        with ticket_lock:
            result = approve_refund_ticket(own_desk, own_store, ticket_id)
            return record_change(ticket_id, result)

    @tickets.post("/{ticket_id}/reject-refund")
    def ticket_reject(ticket_id: str, reason: str = Body(embed=True)) -> dict[str, Any]:
        """Save the staff reason and resolve without payment."""
        with ticket_lock:
            result = reject_refund_ticket(own_desk, ticket_id, redact_credentials(reason))
            return record_change(ticket_id, result)

    app.include_router(tickets)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Return the public backend health check (A8)."""
        return {"status": "ok"}

    @app.post("/api/login", response_class=JSONResponse)
    def login(body: LoginRequest) -> dict[str, str]:
        """Log in with customer ID and last 4 phone digits (A1, A2, G16)."""
        raw_id = body.customer_id
        shown_id = raw_id.strip() if isinstance(raw_id, str) else raw_id
        lock_key = shown_id if isinstance(shown_id, str) else None
        now = _now()

        if lock_key is not None:
            expiry = locks.get(lock_key)
            if expiry is not None:
                if now < expiry:
                    raise HTTPException(
                        status_code=429,
                        detail=LOGIN_LOCK_DETAIL,
                    )
                locks.pop(lock_key, None)

        if not check_login(own_customers, raw_id, body.last4):
            log_event(
                log_path,
                "login",
                level="WARNING",
                customer_id=shown_id,
                ok=False,
            )
            if lock_key is not None:
                failures = [
                    stamp
                    for stamp in login_failures.get(lock_key, [])
                    if now - stamp <= WINDOW_SECONDS
                ]
                failures.append(now)
                login_failures[lock_key] = failures
                if len(failures) >= MAX_WRONG_LOGINS:
                    locks[lock_key] = now + WINDOW_SECONDS
            raise HTTPException(
                status_code=401,
                detail="Wrong customer ID or digits.",
            )

        customer_id = raw_id.strip()
        if lock_key is not None:
            login_failures.pop(lock_key, None)
            locks.pop(lock_key, None)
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
        """Run one customer message, add the ticket sentence and never crash (A9, A11, G15)."""
        now = _now()
        times = [
            stamp
            for stamp in message_times.get(customer_id, [])
            if now - stamp <= WINDOW_SECONDS
        ]
        if len(times) >= own_max_messages:
            log_event(
                log_path,
                "rate_limited",
                level="WARNING",
                customer_id=customer_id,
            )
            raise HTTPException(status_code=429, detail=RATE_LIMIT_DETAIL)
        times.append(now)
        message_times[customer_id] = times

        handover_reason = detect_handover(body.message)
        handover_ticket: dict[str, str] | None = None
        if handover_reason is not None:
            try:
                summary = mask_pii(body.message).strip()[:200] or "Customer handover"
                created = own_desk.create(
                    customer_id,
                    handover_reason,
                    summary,
                    chat_summary=body.message,
                )
                if isinstance(created, dict) and created.get("ok") and created.get("ticket_id"):
                    ticket_id = str(created["ticket_id"])
                    status = str(created.get("status") or "open")
                    handover_ticket = {"ticket_id": ticket_id, "status": status}
                    log_event(
                        log_path,
                        "escalated",
                        level="INFO",
                        customer_id=customer_id,
                        reason=handover_reason,
                        ticket_id=ticket_id,
                    )
                    if created.get("existing"):
                        log_event(
                            log_path,
                            "ticket_updated",
                            level="INFO",
                            customer_id=customer_id,
                            ticket_id=ticket_id,
                            status=status,
                        )
                    else:
                        row = (
                            own_desk.get(ticket_id)
                            if callable(getattr(own_desk, "get", None))
                            else None
                        )
                        priority = (
                            str(row.get("priority"))
                            if isinstance(row, dict) and row.get("priority")
                            else REASONS.get(handover_reason, "normal")
                        )
                        log_event(
                            log_path,
                            "ticket_created",
                            level="INFO",
                            customer_id=customer_id,
                            ticket_id=ticket_id,
                            reason=handover_reason,
                            priority=priority,
                        )
            except Exception as exc:
                log_event(
                    log_path,
                    "error",
                    level="ERROR",
                    customer_id=customer_id,
                    where="handover ticket",
                    error=f"{type(exc).__name__}: {exc}",
                )

        try:
            result = chat_once(agent, customer_id, body.chat_id, body.message)
        except Exception as exc:
            log_event(
                log_path,
                "error",
                level="ERROR",
                customer_id=customer_id,
                where="customer agent",
                error=f"{type(exc).__name__}: {exc}",
            )
            error_reply = CHAT_ERROR_REPLY
            if handover_ticket is not None:
                error_reply = _append_ticket_sentence(error_reply, handover_ticket)
            return {
                "chat_id": body.chat_id,
                "reply": error_reply,
                "sources": [],
                "ticket": handover_ticket,
            }

        reply = str(result.get("reply") or CHAT_ERROR_REPLY)
        sources = [str(item) for item in (result.get("sources") or [])]
        result_ticket = result.get("ticket")
        ticket = (
            handover_ticket
            if handover_ticket is not None
            else result_ticket if isinstance(result_ticket, dict) else None
        )
        if isinstance(ticket, dict) and ticket.get("ticket_id"):
            reply = _append_ticket_sentence(reply, ticket)
        else:
            ticket = None
        return {
            "chat_id": body.chat_id,
            "reply": reply,
            "sources": sources,
            "ticket": ticket,
        }

    return app
