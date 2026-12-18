"""Store data: order IDs, orders, products, refunds and tickets (R1 to R18)."""

from __future__ import annotations

import re

_ORDER_ID_RE = re.compile(r"^#?\s*QB[-\s]?\d{4}$", re.IGNORECASE)


def normalize_order_id(text: object) -> str | None:
    """Turn a typed order ID into 'QB-1001', or None if it is not an order ID (R1)."""
    if not isinstance(text, str):
        return None
    cleaned = text.strip()
    if not _ORDER_ID_RE.match(cleaned):
        return None
    return f"QB-{cleaned[-4:]}"


class Store:
    """Orders, products, refunds and tickets. Built in the next tasks."""
