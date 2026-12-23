"""SQLite-backed TicketDesk, handover detection, status rules, and refund approval (T1-T13)."""

from datetime import datetime
from pathlib import Path
import re
import sqlite3
from typing import Any

from copilot.safety import mask_pii

REASONS: dict[str, str] = {
    "not_found": "normal",
    "asked_for_human": "normal",
    "refund_review": "high",
    "safety": "urgent",
    "legal": "high",
    "chat_flagged": "high",
    "tool_error": "normal",
}

STATUSES: tuple[str, ...] = (
    "open",
    "in_progress",
    "waiting_on_customer",
    "resolved",
    "closed",
)

MOVES: dict[str, set[str]] = {
    "open": {"in_progress", "waiting_on_customer", "resolved"},
    "in_progress": {"waiting_on_customer", "resolved"},
    "waiting_on_customer": {"in_progress", "resolved"},
    "resolved": {"closed", "in_progress"},
    "closed": set(),
}

_PRIORITY_RANK: dict[str, int] = {
    "low": 1,
    "normal": 2,
    "high": 3,
    "urgent": 4,
}

_SAFETY_WORDS: tuple[str, ...] = (
    "shock",
    "smoke",
    "fire",
    "burn",
    "spark",
    "explode",
    "explosion",
    "electric",
    "injury",
    "injured",
    "poison",
    "sick",
    "hospital",
    "ambulance",
    "hazard",
    "danger",
    "blood",
    "bleeding",
    "allergic",
    "dead",
    "aag",
    "dhuan",
    "current laga",
)

_LEGAL_WORDS: tuple[str, ...] = (
    "lawyer",
    "legal",
    "court",
    "consumer court",
    "sue",
    "lawsuit",
    "police",
    "fir",
    "ombudsman",
    "regulator",
    "social media",
    "twitter",
    "facebook",
    "instagram",
    "tiktok",
    "news",
    "media",
    "scam",
    "fraud",
    "wakeel",
    "adalat",
    "kanooni",
)

_HUMAN_PHRASES: tuple[str, ...] = (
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


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def _now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def _higher_priority(first: str, second: str | None) -> str:
    if not second or second not in _PRIORITY_RANK:
        return first
    if _PRIORITY_RANK[second] > _PRIORITY_RANK.get(first, 0):
        return second
    return first


def detect_handover(text: str) -> str | None:
    """Return 'safety', 'legal', 'asked_for_human', or None, checked in that order (T4, T5)."""
    if not isinstance(text, str) or not text.strip():
        return None
    norm = _normalize_text(text)

    for word in _SAFETY_WORDS:
        if word in norm:
            return "safety"
    for word in _LEGAL_WORDS:
        if word in norm:
            return "legal"
    for phrase in _HUMAN_PHRASES:
        if phrase in norm:
            return "asked_for_human"
    return None


class TicketDesk:
    """SQLite-backed support ticket desk (T1-T3, T6, T7, T10, T11)."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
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
                    staff_reply TEXT NOT NULL DEFAULT '',
                    internal_note TEXT NOT NULL DEFAULT '',
                    refund_sku TEXT,
                    refund_amount INTEGER,
                    refund_reason TEXT
                )
                """
            )

    def _next_ticket_id(self) -> str:
        row = self._conn.execute("SELECT COUNT(*) AS cnt FROM tickets").fetchone()
        count = int(row["cnt"]) if row is not None else 0
        return f"T-{count + 1:04d}"

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "ticket_id": row["ticket_id"],
            "customer_id": row["customer_id"],
            "order_id": row["order_id"],
            "category": row["category"],
            "priority": row["priority"],
            "status": row["status"],
            "reason": row["reason"],
            "summary": row["summary"],
            "chat_summary": row["chat_summary"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "staff_reply": row["staff_reply"],
            "internal_note": row["internal_note"],
            "refund_sku": row["refund_sku"],
            "refund_amount": row["refund_amount"],
            "refund_reason": row["refund_reason"],
        }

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
        """Create a ticket or reuse an active ticket for the same issue (T2, T6, T7)."""
        clean_summary = summary.strip() if isinstance(summary, str) else ""
        if not clean_summary:
            return {"ok": False, "error": "Ticket summary is required."}
        clean_summary = clean_summary[:200]

        if reason not in REASONS:
            return {"ok": False, "error": f"Invalid ticket reason '{reason}'."}

        clean_order_id = order_id.strip().upper() if isinstance(order_id, str) and order_id.strip() else None
        refund_sku: str | None = None
        refund_amount: int | None = None
        refund_reason: str | None = None
        if isinstance(refund, dict):
            raw_sku = refund.get("sku")
            refund_sku = str(raw_sku).strip().upper() if raw_sku else None
            raw_amount = refund.get("amount")
            refund_amount = int(raw_amount) if raw_amount is not None else None
            raw_reason = refund.get("refund_reason")
            refund_reason = str(raw_reason).strip() if raw_reason else None

        base_priority = REASONS[reason]
        final_priority = _higher_priority(base_priority, priority)
        masked_chat = mask_pii(str(chat_summary or ""))[:500]
        now = _now_iso()

        # Refined T7: active issue = customer_id + order_id + reason (+ refund_sku for refund_review)
        dedupe_sku = refund_sku if reason == "refund_review" else None
        existing = self._conn.execute(
            """
            SELECT ticket_id, status, priority, internal_note
            FROM tickets
            WHERE customer_id = ?
              AND COALESCE(order_id, '') = COALESCE(?, '')
              AND reason = ?
              AND COALESCE(refund_sku, '') = COALESCE(?, '')
              AND status NOT IN ('resolved', 'closed')
            ORDER BY created_at ASC, ticket_id ASC
            LIMIT 1
            """,
            (customer_id, clean_order_id, reason, dedupe_sku),
        ).fetchone()

        if existing is not None:
            tid = str(existing["ticket_id"])
            old_note = str(existing["internal_note"] or "")
            append_line = f"[{now}] Repeat handover: {clean_summary}"
            new_note = f"{old_note}\n{append_line}".strip()
            new_priority = _higher_priority(str(existing["priority"]), final_priority)
            with self._conn:
                self._conn.execute(
                    "UPDATE tickets SET internal_note = ?, priority = ?, updated_at = ? WHERE ticket_id = ?",
                    (new_note, new_priority, now, tid),
                )
            return {
                "ok": True,
                "ticket_id": tid,
                "status": str(existing["status"]),
                "existing": True,
            }

        ticket_id = self._next_ticket_id()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, customer_id, order_id, category, priority, status, reason,
                    summary, chat_summary, created_at, updated_at, staff_reply, internal_note,
                    refund_sku, refund_amount, refund_reason
                ) VALUES (?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, '', '', ?, ?, ?)
                """,
                (
                    ticket_id,
                    customer_id,
                    clean_order_id,
                    category or "other",
                    final_priority,
                    reason,
                    clean_summary,
                    masked_chat,
                    now,
                    now,
                    refund_sku,
                    refund_amount,
                    refund_reason,
                ),
            )
        return {
            "ok": True,
            "ticket_id": ticket_id,
            "status": "open",
            "existing": False,
        }

    def get(self, ticket_id: str) -> dict[str, Any] | None:
        """Return all T2 fields for one ticket, or None if not found."""
        row = self._conn.execute(
            "SELECT * FROM tickets WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()
        return self._row_to_dict(row) if row is not None else None

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        """Return only public T10 fields for one customer's tickets."""
        rows = self._conn.execute(
            """
            SELECT ticket_id, status, summary, order_id, staff_reply
            FROM tickets
            WHERE customer_id = ?
            ORDER BY created_at DESC, ticket_id DESC
            """,
            (customer_id,),
        ).fetchall()
        return [
            {
                "ticket_id": row["ticket_id"],
                "status": row["status"],
                "summary": row["summary"],
                "order_id": row["order_id"],
                "staff_reply": row["staff_reply"],
            }
            for row in rows
        ]

    def open_tickets(self) -> list[dict[str, Any]]:
        """Return active tickets sorted urgent first, then oldest first (T11)."""
        rows = self._conn.execute(
            """
            SELECT * FROM tickets
            WHERE status NOT IN ('resolved', 'closed')
            ORDER BY
                CASE priority
                    WHEN 'urgent' THEN 1
                    WHEN 'high' THEN 2
                    WHEN 'normal' THEN 3
                    ELSE 4
                END ASC,
                created_at ASC,
                ticket_id ASC
            """
        ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def set_status(self, ticket_id: str, status: str) -> dict[str, Any]:
        """Change ticket status if permitted by MOVES (T3)."""
        row = self._conn.execute(
            "SELECT status FROM tickets WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()
        if row is None:
            return {"ok": False, "error": f"Ticket '{ticket_id}' not found."}
        current = str(row["status"])
        if status not in STATUSES:
            return {"ok": False, "error": f"Invalid status '{status}'."}
        if status not in MOVES.get(current, set()):
            return {
                "ok": False,
                "error": f"Cannot change ticket status from '{current}' to '{status}'.",
            }
        with self._conn:
            self._conn.execute(
                "UPDATE tickets SET status = ?, updated_at = ? WHERE ticket_id = ?",
                (status, _now_iso(), ticket_id),
            )
        return {"ok": True}

    def reply(self, ticket_id: str, text: str) -> dict[str, Any]:
        """Save staff reply and move ticket status to waiting_on_customer (T11)."""
        row = self._conn.execute(
            "SELECT status FROM tickets WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()
        if row is None:
            return {"ok": False, "error": f"Ticket '{ticket_id}' not found."}
        if str(row["status"]) == "closed":
            return {"ok": False, "error": "Cannot reply to a closed ticket."}
        with self._conn:
            self._conn.execute(
                """
                UPDATE tickets
                SET staff_reply = ?, status = 'waiting_on_customer', updated_at = ?
                WHERE ticket_id = ?
                """,
                (str(text).strip(), _now_iso(), ticket_id),
            )
        return {"ok": True}

    def add_note(self, ticket_id: str, text: str) -> dict[str, Any]:
        """Append an internal note to a ticket (T11)."""
        row = self._conn.execute(
            "SELECT internal_note FROM tickets WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()
        if row is None:
            return {"ok": False, "error": f"Ticket '{ticket_id}' not found."}
        old_note = str(row["internal_note"] or "")
        addition = str(text).strip()
        new_note = f"{old_note}\n{addition}".strip() if old_note else addition
        with self._conn:
            self._conn.execute(
                "UPDATE tickets SET internal_note = ?, updated_at = ? WHERE ticket_id = ?",
                (new_note, _now_iso(), ticket_id),
            )
        return {"ok": True}

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._conn.close()


def approve_refund_ticket(desk: TicketDesk, store: Any, ticket_id: str) -> dict[str, Any]:
    """Re-verify refund rules via store.issue_refund; resolve ticket on success (T11, R14)."""
    ticket = desk.get(ticket_id)
    if ticket is None:
        return {"ok": False, "error": f"Ticket '{ticket_id}' not found."}
    if ticket["status"] in ("resolved", "closed"):
        return {"ok": False, "error": f"Ticket '{ticket_id}' is already {ticket['status']}."}
    if not ticket.get("order_id") or not ticket.get("refund_sku"):
        return {"ok": False, "error": f"Ticket '{ticket_id}' is not a refund ticket."}

    reason = str(ticket.get("refund_reason") or "damaged")
    paid = store.issue_refund(ticket["order_id"], ticket["refund_sku"], reason)
    if not paid.get("ok"):
        return {"ok": False, "error": str(paid.get("error", "Refund refused."))}

    desk.reply(
        ticket_id,
        f"Refund {paid['refund_id']} for Rs {paid['amount']} has been approved and issued.",
    )
    desk.set_status(ticket_id, "resolved")
    return {"ok": True, "refund_id": paid["refund_id"], "amount": paid["amount"]}


def reject_refund_ticket(desk: TicketDesk, ticket_id: str, reason: str) -> dict[str, Any]:
    """Reject a refund ticket with a customer-visible reason and mark it resolved (T11)."""
    ticket = desk.get(ticket_id)
    if ticket is None:
        return {"ok": False, "error": f"Ticket '{ticket_id}' not found."}
    if ticket["status"] in ("resolved", "closed"):
        return {"ok": False, "error": f"Ticket '{ticket_id}' is already {ticket['status']}."}
    clean_reason = reason.strip() or "Refund request rejected."
    desk.reply(ticket_id, clean_reason)
    desk.set_status(ticket_id, "resolved")
    return {"ok": True}
