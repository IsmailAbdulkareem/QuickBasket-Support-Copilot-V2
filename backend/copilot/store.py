"""Plain-Python store, order, product, refund, and ticket rules for QuickBasket."""

from datetime import date
import json
from pathlib import Path
import re
import sqlite3

from copilot.config import store_today
from copilot.safety import mask_pii

_ORDER_ID_RE = re.compile(r"^\s*#?\s*qb[-\s]?(\d{4})\s*$", re.IGNORECASE)

_ALLOWED_CATEGORIES = {
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
}
_ALLOWED_PRIORITIES = {"low", "normal", "high", "urgent"}

_REFUND_REASON_CATEGORIES: dict[str, set[str]] = {
    "damaged": {"fresh", "grocery", "household", "electronics"},
    "wrong_item": {"fresh", "grocery", "household", "electronics"},
    "missing": {"fresh", "grocery", "household", "electronics"},
    "expired": {"fresh", "grocery"},
    "not_working": {"electronics"},
    "changed_mind": {"grocery", "household"},
}


def normalize_order_id(text: str) -> str | None:
    """Normalize an order ID variant (e.g. 'qb1001', '#QB 1001') to 'QB-1001'."""
    if not isinstance(text, str):
        return None
    match = _ORDER_ID_RE.match(text)
    if not match:
        return None
    return f"QB-{match.group(1)}"


def _normalize_reason(reason: str) -> str:
    """Normalize a refund reason by lowercasing and replacing spaces/hyphens with underscores."""
    if not isinstance(reason, str):
        return ""
    return re.sub(r"[\s-]+", "_", reason.strip().lower())


def _mask_phone(phone: str) -> str:
    """Mask a customer phone number, keeping only the first 4 and last 2 digits."""
    if not phone:
        return ""
    digit_indices = [idx for idx, ch in enumerate(phone) if ch.isdigit()]
    if len(digit_indices) < 6:
        return "*" * len(phone)

    chars = list(phone)
    for idx in digit_indices[4:-2]:
        chars[idx] = "*"
    return "".join(chars)


class Store:
    """Isolated QuickBasket store holding read-only catalog/orders and per-instance refunds/tickets."""

    def __init__(
        self,
        data_dir: str | Path = "data",
        today: str | None = None,
        db_path: str | Path | None = None,
    ) -> None:
        base_dir = Path(data_dir)
        today_str = today if today is not None else store_today()
        self._today = date.fromisoformat(today_str)

        with (base_dir / "orders.json").open("r", encoding="utf-8") as fh:
            orders_list: list[dict] = json.load(fh)
        with (base_dir / "products.json").open("r", encoding="utf-8") as fh:
            products_list: list[dict] = json.load(fh)

        self._orders: dict[str, dict] = {order["order_id"]: order for order in orders_list}
        self._products: dict[str, dict] = {product["sku"]: product for product in products_list}
        self._refunds: list[dict] = []
        self._tickets: list[dict] = []
        self._db_conn: sqlite3.Connection | None = None
        if db_path is not None:
            db_str = str(db_path)
            if db_str != ":memory:":
                Path(db_str).parent.mkdir(parents=True, exist_ok=True)
            self._db_conn = sqlite3.connect(db_str, check_same_thread=False)
            self._db_conn.row_factory = sqlite3.Row
            self._init_db()
            self._load_from_db()

    def _init_db(self) -> None:
        assert self._db_conn is not None
        with self._db_conn:
            self._db_conn.execute(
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
            self._db_conn.execute(
                """
                CREATE TABLE IF NOT EXISTS store_tickets (
                    ticket_id TEXT PRIMARY KEY,
                    summary TEXT NOT NULL,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    order_id TEXT
                )
                """
            )

    def _load_from_db(self) -> None:
        assert self._db_conn is not None
        refund_rows = self._db_conn.execute(
            "SELECT refund_id, order_id, sku, reason, amount FROM refunds ORDER BY rowid ASC"
        ).fetchall()
        self._refunds = [dict(row) for row in refund_rows]

        ticket_rows = self._db_conn.execute(
            "SELECT ticket_id, summary, category, priority, order_id FROM store_tickets ORDER BY rowid ASC"
        ).fetchall()
        self._tickets = [dict(row) for row in ticket_rows]

    def get_order(self, order_id: str) -> dict | None:
        """Return a masked copy of an order with enriched item details, or None if not found."""
        norm_id = normalize_order_id(order_id)
        if norm_id is None:
            return None
        raw = self._orders.get(norm_id)
        if raw is None:
            return None

        items: list[dict] = []
        for item in raw.get("items", []):
            sku = item["sku"]
            product = self._products.get(sku, {})
            qty = int(item["qty"])
            price = int(item["price"])
            items.append(
                {
                    "sku": sku,
                    "name": product.get("name", ""),
                    "category": product.get("category", ""),
                    "qty": qty,
                    "price": price,
                    "line_total": qty * price,
                }
            )

        return {
            "order_id": raw["order_id"],
            "customer_name": raw["customer_name"],
            "phone": _mask_phone(raw.get("phone", "")),
            "area": raw["area"],
            "note": mask_pii(raw.get("note", "")),
            "status": raw["status"],
            "placed_on": raw["placed_on"],
            "delivered_on": raw.get("delivered_on"),
            "items": items,
            "delivery_fee": int(raw["delivery_fee"]),
            "total": int(raw["total"]),
        }

    def find_products(self, query: str) -> list[dict]:
        """Search products by case-insensitive substring of name or SKU (max 5 results)."""
        if not isinstance(query, str):
            return []
        term = query.strip().lower()
        if not term:
            return []

        matches: list[dict] = []
        for product in self._products.values():
            if term in product["name"].lower() or term in product["sku"].lower():
                matches.append(
                    {
                        "sku": product["sku"],
                        "name": product["name"],
                        "category": product["category"],
                        "price": int(product["price"]),
                        "in_stock": bool(product["in_stock"]),
                    }
                )
                if len(matches) >= 5:
                    break
        return matches

    def check_refund(self, order_id: str, sku: str, reason: str) -> dict:
        """Check whether an item line is eligible for a refund under all store rules."""
        order = self.get_order(order_id)
        if order is None:
            return {"eligible": False, "amount": 0, "message": "Order not found."}

        if order["status"] != "delivered":
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Order {order['order_id']} has status '{order['status']}' and is not delivered.",
            }

        target_sku = sku.strip().upper() if isinstance(sku, str) else ""
        matched_item = next(
            (item for item in order["items"] if item["sku"].upper() == target_sku),
            None,
        )
        if matched_item is None:
            return {
                "eligible": False,
                "amount": 0,
                "message": f"SKU '{sku}' was not found in order {order['order_id']}.",
            }

        norm_reason = _normalize_reason(reason)
        allowed_categories = _REFUND_REASON_CATEGORIES.get(norm_reason)
        if allowed_categories is None:
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Refund reason '{reason}' is not accepted.",
            }

        category = matched_item["category"]
        if category not in allowed_categories:
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Reason '{norm_reason}' is not eligible for '{category}' items.",
            }

        delivered_on_raw = order.get("delivered_on")
        if not isinstance(delivered_on_raw, str):
            return {
                "eligible": False,
                "amount": 0,
                "message": "Order delivery date is missing.",
            }
        try:
            delivered_date = date.fromisoformat(delivered_on_raw)
        except ValueError:
            return {
                "eligible": False,
                "amount": 0,
                "message": "Order delivery date is invalid.",
            }

        days_since_delivery = (self._today - delivered_date).days
        max_days = 1 if category == "fresh" else 7
        if days_since_delivery < 0 or days_since_delivery > max_days:
            return {
                "eligible": False,
                "amount": 0,
                "message": (
                    f"Refund window expired ({days_since_delivery} days since delivery; "
                    f"limit is {max_days} days for '{category}')."
                ),
            }

        canonical_sku = matched_item["sku"]
        already_refunded = any(
            r["order_id"] == order["order_id"] and r["sku"] == canonical_sku
            for r in self._refunds
        )
        if already_refunded:
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Item {canonical_sku} on order {order['order_id']} has already been refunded.",
            }

        amount = int(matched_item["line_total"])
        return {
            "eligible": True,
            "amount": amount,
            "message": f"Eligible for refund of Rs {amount}.",
        }

    def issue_refund(self, order_id: str, sku: str, reason: str) -> dict:
        """Re-verify all refund rules and record a refund if eligible."""
        check = self.check_refund(order_id, sku, reason)
        if not check["eligible"]:
            return {"ok": False, "error": check["message"]}

        order = self.get_order(order_id)
        assert order is not None
        target_sku = sku.strip().upper()
        matched_item = next(
            item for item in order["items"] if item["sku"].upper() == target_sku
        )

        refund_id = f"RF-{len(self._refunds) + 1:04d}"
        record = {
            "refund_id": refund_id,
            "order_id": order["order_id"],
            "sku": matched_item["sku"],
            "reason": _normalize_reason(reason),
            "amount": int(check["amount"]),
        }
        self._refunds.append(record)
        if self._db_conn is not None:
            with self._db_conn:
                self._db_conn.execute(
                    "INSERT INTO refunds (refund_id, order_id, sku, reason, amount) VALUES (?, ?, ?, ?, ?)",
                    (
                        record["refund_id"],
                        record["order_id"],
                        record["sku"],
                        record["reason"],
                        record["amount"],
                    ),
                )
        return {"ok": True, "refund_id": refund_id, "amount": int(check["amount"])}

    def create_ticket(
        self,
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> dict:
        """Validate and create a support ticket in this store instance."""
        clean_summary = summary.strip() if isinstance(summary, str) else ""
        if not (1 <= len(clean_summary) <= 200):
            return {"ok": False, "error": "Ticket summary must be 1 to 200 characters."}

        if category not in _ALLOWED_CATEGORIES:
            return {"ok": False, "error": f"Invalid ticket category '{category}'."}

        if priority not in _ALLOWED_PRIORITIES:
            return {"ok": False, "error": f"Invalid ticket priority '{priority}'."}

        norm_order_id: str | None = None
        if order_id is not None and str(order_id).strip():
            norm_order_id = normalize_order_id(str(order_id))
            if norm_order_id is None or norm_order_id not in self._orders:
                return {"ok": False, "error": f"Order '{order_id}' not found."}

        ticket_id = f"T-{len(self._tickets) + 1:04d}"
        ticket_rec = {
            "ticket_id": ticket_id,
            "summary": clean_summary,
            "category": category,
            "priority": priority,
            "order_id": norm_order_id,
        }
        self._tickets.append(ticket_rec)
        if self._db_conn is not None:
            with self._db_conn:
                self._db_conn.execute(
                    "INSERT INTO store_tickets (ticket_id, summary, category, priority, order_id) VALUES (?, ?, ?, ?, ?)",
                    (
                        ticket_rec["ticket_id"],
                        ticket_rec["summary"],
                        ticket_rec["category"],
                        ticket_rec["priority"],
                        ticket_rec["order_id"],
                    ),
                )
        return {"ok": True, "ticket_id": ticket_id}

    def list_tickets(self) -> list[dict]:
        """Return a copy of all tickets created in this store."""
        return [dict(ticket) for ticket in self._tickets]

    def list_refunds(self) -> list[dict]:
        """Return a copy of all refunds issued in this store."""
        return [dict(refund) for refund in self._refunds]
