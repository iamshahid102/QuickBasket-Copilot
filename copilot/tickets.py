"""Ticket desk storage, ticket fields and status moves (T1 to T3, T10, T11)."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from copilot.logs import log_event
from copilot.safety import mask_pii
from copilot.store import normalize_order_id
from copilot.triage import _LEGAL_RE, _SAFETY_RE, triage_message

REASONS = {
    "not_found": "normal",
    "asked_for_human": "normal",
    "refund_review": "high",
    "safety": "urgent",
    "legal": "high",
    "chat_flagged": "high",
    "tool_error": "normal",
}

STATUSES = {"open", "in_progress", "waiting_on_customer", "resolved", "closed"}

MOVES = {
    "open": {"in_progress", "waiting_on_customer", "resolved"},
    "in_progress": {"waiting_on_customer", "resolved"},
    "waiting_on_customer": {"in_progress", "resolved"},
    "resolved": {"closed", "in_progress"},
    "closed": set(),
}

_CATEGORIES = {
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
}
_PRIORITY_RANK = {"low": 0, "normal": 1, "high": 2, "urgent": 3}
_HUMAN_PHRASES = (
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
)
_TICKET_COLUMNS = (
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
)
_SAFE_CUSTOMER_COLUMNS = (
    "ticket_id",
    "status",
    "summary",
    "order_id",
    "staff_reply",
)


def _now() -> str:
    """Return the current time as ISO text with seconds (T2)."""
    return datetime.now().isoformat(timespec="seconds")


def _next_ticket_id(rows: list[sqlite3.Row | dict[str, Any]]) -> str:
    """Return the next T-#### number after the saved tickets."""
    highest = 0
    for row in rows:
        raw = str(row["ticket_id"])
        match = re.fullmatch(r"T-(\d+)", raw)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"T-{highest + 1:04d}"


def _known_order_ids() -> set[str]:
    """Load the canonical order IDs from the given store data."""
    candidates = (
        Path("data/orders.json"),
        Path(__file__).resolve().parents[1] / "data" / "orders.json",
    )
    for path in candidates:
        if not path.is_file():
            continue
        try:
            raw_orders = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        order_ids: set[str] = set()
        for item in raw_orders:
            if not isinstance(item, dict):
                continue
            normalized = normalize_order_id(item.get("order_id"))
            if normalized is not None:
                order_ids.add(normalized)
        return order_ids
    return set()


def _normalize_refund_reason(reason: object) -> str:
    """Normalize a refund reason to lower-case words with underscores."""
    if not isinstance(reason, str):
        return ""
    return re.sub(r"[\s-]+", "_", reason.strip().lower())


def detect_handover(text: object) -> str | None:
    """Return the handover reason for one message, in T4/T5 order."""
    if not isinstance(text, str) or not text.strip():
        return None
    if _SAFETY_RE.search(text):
        return "safety"
    if _LEGAL_RE.search(text):
        return "legal"
    normalized = " ".join(text.split()).lower()
    if any(phrase in normalized for phrase in _HUMAN_PHRASES):
        return "asked_for_human"
    return None


class TicketDesk:
    """SQLite ticket desk with per-desk state (T1, T2, T3, T10, T11)."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self._memory_conn: sqlite3.Connection | None = None
        if self.db_path == ":memory:":
            self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._memory_conn.row_factory = sqlite3.Row
        else:
            parent = Path(self.db_path).expanduser().parent
            if str(parent) not in ("", "."):
                parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL,
                    order_id TEXT,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    chat_summary TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    staff_reply TEXT NOT NULL,
                    internal_note TEXT NOT NULL,
                    sku TEXT,
                    amount INTEGER,
                    refund_reason TEXT
                )
                """
            )
            conn.commit()
        self._order_ids = _known_order_ids()

    def _duplicate_row(
        self,
        conn: sqlite3.Connection,
        customer_id: str,
        reason: str,
        normalized_order: str | None,
    ) -> sqlite3.Row | None:
        """Find this customer's open ticket for the same order or reason (T7)."""
        if normalized_order is not None:
            return conn.execute(
                """
                SELECT * FROM tickets
                WHERE customer_id = ? AND order_id = ?
                  AND status NOT IN ('resolved', 'closed')
                ORDER BY ticket_id
                LIMIT 1
                """,
                (customer_id, normalized_order),
            ).fetchone()
        return conn.execute(
            """
            SELECT * FROM tickets
            WHERE customer_id = ? AND order_id IS NULL AND reason = ?
              AND status NOT IN ('resolved', 'closed')
            ORDER BY ticket_id
            LIMIT 1
            """,
            (customer_id, reason),
        ).fetchone()

    def find_open_duplicate(
        self, customer_id: object, reason: object, order_id: object = None
    ) -> dict[str, Any] | None:
        """Return the open ticket a new request would reuse, if any (T7)."""
        if not isinstance(customer_id, str) or not customer_id.strip():
            return None
        if not isinstance(reason, str) or reason not in REASONS:
            return None
        normalized_order: str | None = None
        if order_id is not None:
            normalized_order = normalize_order_id(order_id)
            if normalized_order is None or normalized_order not in self._order_ids:
                return None
        with self._connection() as conn:
            row = self._duplicate_row(
                conn, customer_id, reason, normalized_order
            )
        return self._row_to_ticket(row) if row is not None else None

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a connection, keeping one open for an in-memory desk."""
        if self._memory_conn is not None:
            yield self._memory_conn
            return
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def create(
        self,
        customer_id: str,
        reason: str,
        summary: str,
        category: str = "other",
        priority: str | None = None,
        order_id: str | None = None,
        chat_summary: str = "",
        refund: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Validate and save a new open ticket (T2, T4 priority defaults)."""
        if not isinstance(customer_id, str) or not customer_id.strip():
            return {"ok": False, "error": "Customer ID is required."}
        if not isinstance(reason, str) or reason not in REASONS:
            return {"ok": False, "error": "Ticket reason is not valid."}
        if not isinstance(summary, str) or not summary.strip() or len(summary) > 200:
            return {
                "ok": False,
                "error": "Summary must be 1 to 200 characters and not only spaces.",
            }
        if not isinstance(category, str) or category not in _CATEGORIES:
            return {"ok": False, "error": "Ticket category is not valid."}

        default_priority = REASONS[reason]
        if priority is None:
            chosen_priority = default_priority
        elif not isinstance(priority, str) or priority not in _PRIORITY_RANK:
            return {"ok": False, "error": "Ticket priority is not valid."}
        elif _PRIORITY_RANK[priority] >= _PRIORITY_RANK[default_priority]:
            chosen_priority = priority
        else:
            chosen_priority = default_priority

        normalized_order: str | None = None
        if order_id is not None:
            normalized_order = normalize_order_id(order_id)
            if normalized_order is None or normalized_order not in self._order_ids:
                return {"ok": False, "error": "Order not found."}

        masked_chat = mask_pii(chat_summary if isinstance(chat_summary, str) else "")[:500]

        sku: str | None = None
        amount: int | None = None
        refund_reason: str | None = None
        if refund is not None:
            if not isinstance(refund, dict):
                return {"ok": False, "error": "Refund details are not valid."}
            raw_sku = refund.get("sku")
            raw_amount = refund.get("amount")
            raw_reason = refund.get("refund_reason")
            if not isinstance(raw_sku, str) or not raw_sku.strip():
                return {"ok": False, "error": "Refund SKU is required."}
            if isinstance(raw_amount, bool) or not isinstance(raw_amount, int) or raw_amount <= 0:
                return {"ok": False, "error": "Refund amount must be a positive whole number."}
            normalized_reason = _normalize_refund_reason(raw_reason)
            if not normalized_reason:
                return {"ok": False, "error": "Refund reason is required."}
            sku = raw_sku.strip().upper()
            amount = raw_amount
            refund_reason = normalized_reason

        with self._connection() as conn:
            duplicate = self._duplicate_row(
                conn, customer_id, reason, normalized_order
            )
            if duplicate is not None:
                current_note = str(duplicate["internal_note"] or "")
                added_note = f"Repeat request: {mask_pii(summary)}"
                note = (
                    f"{current_note}\n{added_note}"
                    if current_note
                    else added_note
                )
                conn.execute(
                    "UPDATE tickets SET internal_note = ?, updated_at = ? WHERE ticket_id = ?",
                    (note, _now(), duplicate["ticket_id"]),
                )
                conn.commit()
                return {
                    "ok": True,
                    "ticket_id": duplicate["ticket_id"],
                    "status": duplicate["status"],
                    "existing": True,
                }
            rows = conn.execute("SELECT ticket_id FROM tickets").fetchall()
            ticket_id = _next_ticket_id(rows)
            now = _now()
            conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, customer_id, order_id, category, priority,
                    status, reason, summary, chat_summary, created_at,
                    updated_at, staff_reply, internal_note, sku, amount,
                    refund_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ticket_id,
                    customer_id,
                    normalized_order,
                    category,
                    chosen_priority,
                    "open",
                    reason,
                    summary,
                    masked_chat,
                    now,
                    now,
                    "",
                    "",
                    sku,
                    amount,
                    refund_reason,
                ),
            )
            conn.commit()
        return {
            "ok": True,
            "ticket_id": ticket_id,
            "status": "open",
            "existing": False,
        }

    def _row_to_ticket(self, row: sqlite3.Row) -> dict[str, Any]:
        """Turn one SQLite row into the full T2 ticket dict."""
        return {column: row[column] for column in _TICKET_COLUMNS}

    def get(self, ticket_id: object) -> dict[str, Any] | None:
        """Return every T2 field for one ticket, or None (T2)."""
        if not isinstance(ticket_id, str):
            return None
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)
            ).fetchone()
        if row is None:
            return None
        return self._row_to_ticket(row)

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        """Return only the five safe ticket fields for one customer (T10)."""
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT ticket_id, status, summary, order_id, staff_reply
                FROM tickets
                WHERE customer_id = ?
                ORDER BY ticket_id
                """,
                (customer_id,),
            ).fetchall()
        return [
            {column: row[column] for column in _SAFE_CUSTOMER_COLUMNS}
            for row in rows
        ]

    def open_tickets(self) -> list[dict[str, Any]]:
        """Return all tickets that are not resolved or closed (T11)."""
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT * FROM tickets WHERE status NOT IN ('resolved', 'closed')"
            ).fetchall()
        tickets = [self._row_to_ticket(row) for row in rows]
        tickets.sort(
            key=lambda ticket: (
                0 if ticket["priority"] == "urgent" else 1,
                ticket["created_at"],
                ticket["ticket_id"],
            )
        )
        return tickets

    def set_status(self, ticket_id: str, status: str) -> dict[str, Any]:
        """Change a ticket status only along a T3 allowed move."""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT status FROM tickets WHERE ticket_id = ?", (ticket_id,)
            ).fetchone()
            if row is None:
                return {"ok": False, "error": "Ticket not found."}
            current = str(row["status"])
            if not isinstance(status, str) or status not in STATUSES:
                return {"ok": False, "error": "Ticket status is not valid."}
            if status not in MOVES.get(current, set()):
                return {
                    "ok": False,
                    "error": (
                        f"Cannot change ticket status from {current} to {status}."
                    ),
                }
            conn.execute(
                "UPDATE tickets SET status = ?, updated_at = ? WHERE ticket_id = ?",
                (status, _now(), ticket_id),
            )
            conn.commit()
        return {"ok": True}

    def reply(self, ticket_id: str, text: str) -> dict[str, Any]:
        """Save a staff reply and move the ticket to waiting_on_customer (T11)."""
        if not isinstance(text, str):
            return {"ok": False, "error": "Staff reply must be text."}
        with self._connection() as conn:
            row = conn.execute(
                "SELECT status FROM tickets WHERE ticket_id = ?", (ticket_id,)
            ).fetchone()
            if row is None:
                return {"ok": False, "error": "Ticket not found."}
            current = str(row["status"])
            if current in {"resolved", "closed"}:
                return {
                    "ok": False,
                    "error": (
                        f"Cannot reply to a ticket with status {current}."
                    ),
                }
            conn.execute(
                """
                UPDATE tickets
                SET staff_reply = ?, status = 'waiting_on_customer', updated_at = ?
                WHERE ticket_id = ?
                """,
                (text, _now(), ticket_id),
            )
            conn.commit()
        return {"ok": True}

    def add_note(self, ticket_id: str, text: str) -> dict[str, Any]:
        """Add a line to the internal note of one ticket (T7, T11)."""
        if not isinstance(text, str):
            return {"ok": False, "error": "Internal note must be text."}
        with self._connection() as conn:
            row = conn.execute(
                "SELECT internal_note FROM tickets WHERE ticket_id = ?", (ticket_id,)
            ).fetchone()
            if row is None:
                return {"ok": False, "error": "Ticket not found."}
            current = str(row["internal_note"] or "")
            note = f"{current}\n{text}" if current else text
            conn.execute(
                "UPDATE tickets SET internal_note = ?, updated_at = ? WHERE ticket_id = ?",
                (note, _now(), ticket_id),
            )
            conn.commit()
        return {"ok": True}


def approve_refund_ticket(
    desk: TicketDesk, store: Any, ticket_id: str
) -> dict[str, Any]:
    """Re-check every refund rule and pay one refund ticket (T11).

    Returns the refund id and amount and marks the ticket resolved only when
    the store pays the refund. A non-refund or already closed ticket is
    refused and nothing is paid.
    """
    ticket = desk.get(ticket_id)
    if ticket is None:
        return {"ok": False, "error": "Ticket not found."}
    if ticket.get("reason") != "refund_review" or not (
        ticket.get("order_id")
        and ticket.get("sku")
        and ticket.get("refund_reason")
    ):
        return {"ok": False, "error": "Ticket is not a refund ticket."}
    status = str(ticket.get("status") or "")
    if status in {"resolved", "closed"}:
        return {"ok": False, "error": f"Ticket is already {status}."}

    result = store.issue_refund(
        ticket["order_id"], ticket["sku"], ticket["refund_reason"]
    )
    if not result.get("ok"):
        return {"ok": False, "error": result.get("error", "Refund refused.")}

    changed = desk.set_status(ticket_id, "resolved")
    if not changed.get("ok"):
        return {
            "ok": False,
            "error": changed.get("error", "Ticket status could not be changed."),
        }
    return {
        "ok": True,
        "refund_id": result["refund_id"],
        "amount": result["amount"],
    }


def reject_refund_ticket(
    desk: TicketDesk, ticket_id: str, reason: str
) -> dict[str, Any]:
    """Reject one refund ticket with a reason and resolve it (T11)."""
    if not isinstance(reason, str) or not reason.strip():
        return {"ok": False, "error": "Please give a reason for rejecting the refund."}
    ticket = desk.get(ticket_id)
    if ticket is None:
        return {"ok": False, "error": "Ticket not found."}
    if ticket.get("reason") != "refund_review":
        return {"ok": False, "error": "Ticket is not a refund ticket."}
    status = str(ticket.get("status") or "")
    if status in {"resolved", "closed"}:
        return {"ok": False, "error": f"Ticket is already {status}."}

    replied = desk.reply(ticket_id, reason.strip())
    if not replied.get("ok"):
        return {"ok": False, "error": replied.get("error", "Reply could not be saved.")}
    changed = desk.set_status(ticket_id, "resolved")
    if not changed.get("ok"):
        return {
            "ok": False,
            "error": changed.get("error", "Ticket status could not be changed."),
        }
    return {"ok": True}


def create_with_triage(
    desk: TicketDesk,
    model: Any,
    customer_id: str,
    reason: str,
    summary: str,
    message: str,
    category: str = "other",
    priority: str | None = None,
    order_id: str | None = None,
    chat_summary: str = "",
    refund: dict[str, Any] | None = None,
    log_path: str | Path | None = None,
) -> dict[str, Any]:
    """Create or reuse one ticket, calling triage once for a new ticket (T6, T7)."""
    create_args: dict[str, Any] = {
        "customer_id": customer_id,
        "reason": reason,
        "summary": summary,
        "category": category,
        "priority": priority,
        "order_id": order_id,
        "chat_summary": chat_summary,
        "refund": refund,
    }
    if desk.find_open_duplicate(customer_id, reason, order_id) is not None:
        return desk.create(**create_args)

    triage = None
    try:
        triage = triage_message(message if isinstance(message, str) else "", model)
    except Exception as exc:
        if log_path is not None:
            log_event(
                log_path,
                "error",
                level="ERROR",
                customer_id=customer_id,
                where="ticket triage",
                error=f"{type(exc).__name__}: {exc}",
            )

    if triage is None:
        return desk.create(**create_args)

    chosen_category = category
    if category in (None, "other"):
        chosen_category = triage.category

    if priority is None:
        chosen_priority: object = triage.priority
    elif isinstance(priority, str) and priority in _PRIORITY_RANK:
        if _PRIORITY_RANK[triage.priority] > _PRIORITY_RANK[priority]:
            chosen_priority = triage.priority
        else:
            chosen_priority = priority
    else:
        chosen_priority = priority

    chosen_order = order_id
    if chosen_order is None and triage.order_id:
        normalized_triage_order = normalize_order_id(triage.order_id)
        if (
            normalized_triage_order is not None
            and normalized_triage_order in desk._order_ids
        ):
            chosen_order = normalized_triage_order

    return desk.create(
        customer_id=customer_id,
        reason=reason,
        summary=summary,
        category=chosen_category,
        priority=chosen_priority,
        order_id=chosen_order,
        chat_summary=chat_summary,
        refund=refund,
    )
