"""Store data: order IDs, orders, products, refunds and tickets (R1 to R18)."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from copilot.config import store_today
from copilot.safety import mask_pii

_ORDER_ID_RE = re.compile(r"^#?\s*QB[-\s]?\d{4}$", re.IGNORECASE)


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


class Store:
    """Orders, products, refunds and tickets for one store (R18)."""

    def __init__(self, data_dir: str | Path = "data", today: str | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.today = date.fromisoformat(today) if today is not None else date.fromisoformat(store_today())
        self.tickets: list[dict] = []
        self.refunds: list[dict] = []
        raw_orders = json.loads((self.data_dir / "orders.json").read_text(encoding="utf-8"))
        self._orders = {order["order_id"]: order for order in raw_orders}
        raw_products = json.loads((self.data_dir / "products.json").read_text(encoding="utf-8"))
        self._products = raw_products
        self._products_by_sku = {product["sku"]: product for product in raw_products}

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

    def list_tickets(self) -> list[dict]:
        """Return copies of all tickets (R17, R18)."""
        return [dict(ticket) for ticket in self.tickets]

    def list_refunds(self) -> list[dict]:
        """Return copies of all refunds (R14, R18)."""
        return [dict(refund) for refund in self.refunds]
