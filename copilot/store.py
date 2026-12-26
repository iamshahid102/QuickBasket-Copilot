"""Store data: order IDs, orders, products, refunds and tickets (R1 to R18)."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any, Iterator

from copilot.config import store_today
from copilot.safety import mask_pii

_ORDER_ID_RE = re.compile(r"^#?\s*QB[-\s]?\d{4}$", re.IGNORECASE)

_VALID_REASONS = {"damaged", "wrong_item", "missing", "expired", "not_working", "changed_mind"}
_COMMON_REASONS = {"damaged", "wrong_item", "missing"}
_CATEGORY_REASONS = {
    "expired": {"fresh", "grocery"},
    "not_working": {"electronics"},
    "changed_mind": {"grocery", "household"},
}

_TICKET_CATEGORIES = {
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
}
_TICKET_PRIORITIES = {"low", "normal", "high", "urgent"}


def normalize_order_id(text: object) -> str | None:
    """Turn a typed order ID into 'QB-1001', or None if it is not an order ID (R1)."""
    if not isinstance(text, str):
        return None
    cleaned = text.strip()
    if not _ORDER_ID_RE.match(cleaned):
        return None
    return f"QB-{cleaned[-4:]}"


def _mask_phone(phone: str) -> str:
    """Show the first 4 and last 2 digits of a phone number (R3)."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 6:
        return digits
    return f"{digits[:4]}-*****{digits[-2:]}"


def _next_number(rows: list[dict[str, Any]], key: str, prefix: str) -> str:
    """Return the next saved number after the highest existing one."""
    highest = 0
    for row in rows:
        raw = str(row.get(key, ""))
        match = re.fullmatch(rf"{prefix}-(\d+)", raw)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{prefix}-{highest + 1:04d}"


class Store:
    """Orders, products, refunds and tickets for one store (R18)."""

    def __init__(
        self,
        data_dir: str | Path = "data",
        today: str | None = None,
        db_path: str | Path | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.today = date.fromisoformat(today) if today is not None else date.fromisoformat(store_today())
        self.db_path = str(db_path) if db_path is not None else None
        self._memory_conn: sqlite3.Connection | None = None
        self.tickets: list[dict] = []
        self.refunds: list[dict] = []
        raw_orders = json.loads((self.data_dir / "orders.json").read_text(encoding="utf-8"))
        self._orders = {order["order_id"]: order for order in raw_orders}
        raw_products = json.loads((self.data_dir / "products.json").read_text(encoding="utf-8"))
        self._products = raw_products
        self._products_by_sku = {product["sku"]: product for product in raw_products}
        if self.db_path is not None:
            self._init_db()
            self._load_db()

    @contextmanager
    def _db_connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a per-call SQLite connection, keeping memory databases alive."""
        if self.db_path is None:
            raise RuntimeError("Store has no database path.")
        if self._memory_conn is not None:
            yield self._memory_conn
            return
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        """Create the refund and Phase 1 ticket tables when missing."""
        if self.db_path == ":memory:":
            self._memory_conn = sqlite3.connect(":memory:")
            self._memory_conn.row_factory = sqlite3.Row
        else:
            parent = Path(self.db_path).expanduser().parent
            if str(parent) not in ("", "."):
                parent.mkdir(parents=True, exist_ok=True)
        with self._db_connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS refunds (
                    refund_id TEXT PRIMARY KEY,
                    order_id TEXT NOT NULL,
                    sku TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    amount INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS phase1_tickets (
                    ticket_id TEXT PRIMARY KEY,
                    summary TEXT NOT NULL,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    order_id TEXT
                )
                """
            )
            conn.commit()

    def _load_db(self) -> None:
        """Load saved refunds and Phase 1 tickets into memory."""
        with self._db_connection() as conn:
            refund_rows = conn.execute(
                "SELECT refund_id, order_id, sku, reason, amount FROM refunds ORDER BY rowid"
            ).fetchall()
            ticket_rows = conn.execute(
                """
                SELECT ticket_id, summary, category, priority, order_id
                FROM phase1_tickets ORDER BY rowid
                """
            ).fetchall()
        self.refunds = [
            {
                "refund_id": row["refund_id"],
                "order_id": row["order_id"],
                "sku": row["sku"],
                "reason": row["reason"],
                "amount": row["amount"],
            }
            for row in refund_rows
        ]
        self.tickets = [
            {
                "ticket_id": row["ticket_id"],
                "summary": row["summary"],
                "category": row["category"],
                "priority": row["priority"],
                "order_id": row["order_id"],
            }
            for row in ticket_rows
        ]

    def _save_refund(self, refund: dict[str, Any]) -> None:
        """Save one new refund when the store has a database path."""
        if self.db_path is None:
            return
        with self._db_connection() as conn:
            conn.execute(
                """
                INSERT INTO refunds (refund_id, order_id, sku, reason, amount)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    refund["refund_id"],
                    refund["order_id"],
                    refund["sku"],
                    refund["reason"],
                    refund["amount"],
                ),
            )
            conn.commit()

    def _save_ticket(self, ticket: dict[str, Any]) -> None:
        """Save one new Phase 1 ticket when the store has a database path."""
        if self.db_path is None:
            return
        with self._db_connection() as conn:
            conn.execute(
                """
                INSERT INTO phase1_tickets (ticket_id, summary, category, priority, order_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    ticket["ticket_id"],
                    ticket["summary"],
                    ticket["category"],
                    ticket["priority"],
                    ticket["order_id"],
                ),
            )
            conn.commit()

    def get_order(self, order_id: object) -> dict | None:
        """Return one order with masked phone and note, or None (R1 to R4)."""
        normalized = normalize_order_id(order_id)
        if normalized is None:
            return None
        raw = self._orders.get(normalized)
        if raw is None:
            return None
        items = []
        for line in raw["items"]:
            product = self._products_by_sku[line["sku"]]
            items.append(
                {
                    "sku": line["sku"],
                    "name": product["name"],
                    "category": product["category"],
                    "qty": line["qty"],
                    "price": line["price"],
                    "line_total": line["qty"] * line["price"],
                }
            )
        return {
            "order_id": raw["order_id"],
            "customer_name": raw["customer_name"],
            "phone": _mask_phone(raw["phone"]),
            "area": raw["area"],
            "note": mask_pii(raw["note"]),
            "status": raw["status"],
            "placed_on": raw["placed_on"],
            "delivered_on": raw["delivered_on"],
            "items": items,
            "delivery_fee": raw["delivery_fee"],
            "total": raw["total"],
        }

    def find_products(self, query: object) -> list[dict]:
        """Find up to 5 products by part of the name or SKU, ignoring capitals (R6)."""
        if not isinstance(query, str):
            return []
        needle = query.strip().lower()
        if not needle:
            return []
        results = []
        for product in self._products:
            if needle in product["name"].lower() or needle in product["sku"].lower():
                results.append(
                    {
                        "sku": product["sku"],
                        "name": product["name"],
                        "category": product["category"],
                        "price": product["price"],
                        "in_stock": product["in_stock"],
                    }
                )
                if len(results) == 5:
                    break
        return results

    def create_ticket(
        self,
        summary: object,
        category: object,
        priority: object,
        order_id: object = None,
    ) -> dict:
        """Check ticket fields and record a ticket, or refuse with no number used (R15 to R17)."""
        if not isinstance(summary, str) or not summary.strip() or len(summary) > 200:
            return {"ok": False, "error": "Summary must be 1 to 200 characters and not only spaces."}
        if not isinstance(category, str) or category not in _TICKET_CATEGORIES:
            return {"ok": False, "error": "Ticket category is not valid."}
        if not isinstance(priority, str) or priority not in _TICKET_PRIORITIES:
            return {"ok": False, "error": "Ticket priority is not valid."}
        normalized_order = None
        if order_id is not None:
            normalized_order = normalize_order_id(order_id)
            if normalized_order is None or normalized_order not in self._orders:
                return {"ok": False, "error": "Order not found."}
        ticket_id = _next_number(self.tickets, "ticket_id", "T")
        ticket = {
            "ticket_id": ticket_id,
            "summary": summary,
            "category": category,
            "priority": priority,
            "order_id": normalized_order,
        }
        self.tickets.append(ticket)
        self._save_ticket(ticket)
        return {"ok": True, "ticket_id": ticket_id}

    def list_tickets(self) -> list[dict]:
        """Return copies of all tickets (R17, R18)."""
        return [dict(ticket) for ticket in self.tickets]

    def list_refunds(self) -> list[dict]:
        """Return copies of all refunds (R14, R18)."""
        return [dict(refund) for refund in self.refunds]

    def _refund_check(self, order_id: object, sku: object, reason: object) -> tuple[int, str | None, str, str, str]:
        """Apply every refund rule in order; return (amount, error, order_id, sku, reason)."""
        normalized_order = normalize_order_id(order_id)
        if normalized_order is None or normalized_order not in self._orders:
            return 0, "Order not found.", "", "", ""
        order = self._orders[normalized_order]

        if order["status"] != "delivered" or not order.get("delivered_on"):
            return 0, "Order is not delivered.", normalized_order, "", ""

        normalized_sku = sku.strip().upper() if isinstance(sku, str) else ""
        line = next((item for item in order["items"] if item["sku"] == normalized_sku), None)
        if line is None:
            return 0, "Item is not in the order.", normalized_order, normalized_sku, ""

        normalized_reason = re.sub(r"[\s-]+", "_", reason.strip().lower()) if isinstance(reason, str) else ""
        if normalized_reason not in _VALID_REASONS:
            return 0, "Refund reason is not valid.", normalized_order, normalized_sku, normalized_reason

        category = self._products_by_sku[normalized_sku]["category"]
        if normalized_reason not in _COMMON_REASONS and category not in _CATEGORY_REASONS[normalized_reason]:
            return 0, "This reason does not fit the product category.", normalized_order, normalized_sku, normalized_reason

        delivered_on = date.fromisoformat(order["delivered_on"])
        limit = 1 if category == "fresh" else 7
        if (self.today - delivered_on).days > limit:
            return 0, "Too late to refund this item.", normalized_order, normalized_sku, normalized_reason

        if any(refund["order_id"] == normalized_order and refund["sku"] == normalized_sku for refund in self.refunds):
            return 0, "This item line was already refunded.", normalized_order, normalized_sku, normalized_reason

        return line["qty"] * line["price"], None, normalized_order, normalized_sku, normalized_reason

    def check_refund(self, order_id: object, sku: object, reason: object) -> dict:
        """Say if an item line can be refunded and for how much (R7 to R13)."""
        amount, error, _, _, _ = self._refund_check(order_id, sku, reason)
        if error is not None:
            return {"eligible": False, "amount": 0, "message": error}
        return {"eligible": True, "amount": amount, "message": "Refund is eligible."}

    def issue_refund(self, order_id: object, sku: object, reason: object) -> dict:
        """Check again and record a refund, or refuse with no number used (R13, R14)."""
        amount, error, normalized_order, normalized_sku, normalized_reason = self._refund_check(order_id, sku, reason)
        if error is not None:
            return {"ok": False, "error": error}
        refund_id = _next_number(self.refunds, "refund_id", "RF")
        refund = {
            "refund_id": refund_id,
            "order_id": normalized_order,
            "sku": normalized_sku,
            "reason": normalized_reason,
            "amount": amount,
        }
        self.refunds.append(refund)
        self._save_refund(refund)
        return {"ok": True, "refund_id": refund_id, "amount": amount}
