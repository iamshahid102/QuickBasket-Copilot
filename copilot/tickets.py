"""Ticket desk storage, ticket fields and status moves (T1 to T3, T10, T11)."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from copilot.safety import mask_pii
from copilot.store import normalize_order_id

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


class TicketDesk:
    """SQLite ticket desk with per-desk state (T1, T2, T3, T10, T11)."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self._memory_conn: sqlite3.Connection | None = None
        if self.db_path == ":memory:":
            self._memory_conn = sqlite3.connect(":memory:")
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
