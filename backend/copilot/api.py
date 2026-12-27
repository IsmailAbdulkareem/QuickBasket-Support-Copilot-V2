"""FastAPI backend for QuickBasket Phase 1 staff routes and Phase 2 customer assistant (A1, A2, A8 to A12)."""

from datetime import datetime
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from langgraph.types import Command
from langchain_core.messages import AIMessage
from pydantic import BaseModel, Field

from copilot.agent import build_agent
from copilot.config import get_embeddings, get_model, get_vector_client, store_today
from copilot.customer_agent import (
    build_customer_agent,
    chat_once,
    check_login,
    load_customers,
)
from copilot.knowledge import HelpSearch
from copilot.logs import log_event, summarize_logs
from copilot.store import Store
from copilot.tickets import (
    REASONS,
    approve_refund_ticket,
    detect_handover,
    reject_refund_ticket,
)


class _InMemoryFallbackDesk:
    """Minimal in-memory ticket desk fallback until Feature 6 TicketDesk is added."""

    def __init__(self) -> None:
        self._tickets: dict[str, dict[str, Any]] = {}
        self._counter = 0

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
        _ = chat_summary, refund
        self._counter += 1
        ticket_id = f"T-{self._counter:04d}"
        self._tickets[ticket_id] = {
            "ticket_id": ticket_id,
            "customer_id": customer_id,
            "reason": reason,
            "summary": summary,
            "category": category,
            "priority": priority or "normal",
            "order_id": order_id,
            "status": "open",
            "staff_reply": "",
        }
        return {"ok": True, "ticket_id": ticket_id, "status": "open", "existing": False}

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        return [
            {
                "ticket_id": t["ticket_id"],
                "status": t["status"],
                "summary": t["summary"],
                "order_id": t["order_id"],
                "staff_reply": t["staff_reply"],
            }
            for t in self._tickets.values()
            if t["customer_id"] == customer_id
        ]


class _ChatHistoryStore:
    """SQLite-backed customer chat message history isolated by customer_id (W7-b/c/d)."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_id TEXT NOT NULL,
                    chat_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    text TEXT NOT NULL,
                    sources_json TEXT NOT NULL DEFAULT '[]',
                    ticket_json TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )

    def add(
        self,
        customer_id: str,
        chat_id: str,
        role: str,
        text: str,
        sources: list[str] | None = None,
        ticket: dict[str, Any] | None = None,
    ) -> None:
        now = datetime.now().replace(microsecond=0).isoformat()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO chat_messages (
                    customer_id, chat_id, role, text, sources_json, ticket_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    customer_id,
                    chat_id,
                    role,
                    text,
                    json.dumps(sources or [], ensure_ascii=False),
                    json.dumps(ticket, ensure_ascii=False) if ticket else None,
                    now,
                ),
            )

    def list_chats(self, customer_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT
                chat_id,
                COUNT(*) AS message_count,
                MAX(id) AS last_id,
                MAX(created_at) AS updated_at,
                (
                    SELECT m2.text FROM chat_messages m2
                    WHERE m2.customer_id = chat_messages.customer_id
                      AND m2.chat_id = chat_messages.chat_id
                      AND m2.role = 'user'
                    ORDER BY m2.id ASC
                    LIMIT 1
                ) AS title
            FROM chat_messages
            WHERE customer_id = ?
            GROUP BY chat_id
            ORDER BY last_id DESC
            """,
            (customer_id,),
        ).fetchall()
        return [
            {
                "chat_id": str(row["chat_id"]),
                "title": str(row["title"] or "Chat")[:80],
                "message_count": int(row["message_count"]),
                "updated_at": str(row["updated_at"] or ""),
            }
            for row in rows
        ]

    def get_messages(self, customer_id: str, chat_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT id, role, text, sources_json, ticket_json, created_at
            FROM chat_messages
            WHERE customer_id = ? AND chat_id = ?
            ORDER BY id ASC
            """,
            (customer_id, chat_id),
        ).fetchall()
        return [
            {
                "id": str(row["id"]),
                "role": str(row["role"]),
                "text": str(row["text"]),
                "sources": json.loads(row["sources_json"] or "[]"),
                "ticket": json.loads(row["ticket_json"]) if row["ticket_json"] else None,
                "created_at": str(row["created_at"]),
                "failed": False,
            }
            for row in rows
        ]

    def get_messages_for_ticket(self, ticket_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT id, role, text, ticket_json, created_at
            FROM chat_messages
            WHERE ticket_json IS NOT NULL
              AND json_extract(ticket_json, '$.ticket_id') = ?
              AND role IN ('user', 'staff')
            ORDER BY id ASC
            """,
            (ticket_id,),
        ).fetchall()
        return [
            {
                "id": str(row["id"]),
                "role": str(row["role"]),
                "text": str(row["text"]),
                "created_at": str(row["created_at"]),
            }
            for row in rows
        ]

    def find_chat_id_for_ticket(self, customer_id: str, ticket_id: str) -> str | None:
        row = self._conn.execute(
            """
            SELECT chat_id
            FROM chat_messages
            WHERE customer_id = ?
              AND ticket_json IS NOT NULL
              AND json_extract(ticket_json, '$.ticket_id') = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (customer_id, ticket_id),
        ).fetchone()
        return str(row["chat_id"]) if row is not None else None


def _default_desk() -> Any:
    """Use SQLite TicketDesk when available, otherwise an in-memory fallback."""
    try:
        from copilot.tickets import TicketDesk

        db_path = os.getenv("DB_PATH", "db/quickbasket.db")
        return TicketDesk(db_path=db_path)
    except ImportError:
        return _InMemoryFallbackDesk()


class ChatRequest(BaseModel):
    """Payload for Phase 1 POST /chat."""

    thread_id: str = Field(min_length=1)
    message: str


class ApproveRequest(BaseModel):
    """Payload for Phase 1 POST /approve."""

    thread_id: str = Field(min_length=1)
    decision: Literal["approve", "reject"]
    reason: str = ""


class TicketReplyRequest(BaseModel):
    """Payload for staff replying to a customer ticket."""

    text: str = Field(min_length=1)


class TicketStatusRequest(BaseModel):
    """Payload for staff updating a ticket status."""

    status: str = Field(min_length=1)


class TicketRejectRequest(BaseModel):
    """Payload for staff rejecting a refund ticket."""

    reason: str = ""


class LoginRequest(BaseModel):
    """Customer login payload (A1)."""

    customer_id: str
    last4: str


class CustomerChatRequest(BaseModel):
    """Customer chat payload (A8, A9)."""

    chat_id: str
    message: str


def _format_agent_result(
    result: dict[str, Any],
    thread_id: str,
    pending_by_thread: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Convert a Phase 1 LangGraph invoke result into an API response dict."""
    interrupts = result.get("__interrupt__") or []
    if interrupts:
        pending: list[dict[str, Any]] = []
        for item in interrupts:
            value = getattr(item, "value", item) or {}
            for req in value.get("action_requests", []) if isinstance(value, dict) else []:
                pending.append(
                    {
                        "name": str(req.get("name", "issue_refund")),
                        "args": dict(req.get("args") or req.get("arguments") or {}),
                    }
                )
        pending_by_thread[thread_id] = pending
        return {"status": "approval_required", "thread_id": thread_id, "pending": pending}

    pending_by_thread.pop(thread_id, None)
    reply = ""
    for msg in reversed(result.get("messages", [])):
        if isinstance(msg, AIMessage) and msg.content:
            reply = str(msg.content)
            break
    return {"status": "ok", "thread_id": thread_id, "reply": reply}


def create_app(
    model: Any = None,
    store: Store | None = None,
    desk: Any = None,
    search: HelpSearch | None = None,
    customers: dict[str, dict[str, Any]] | None = None,
    log_path: str | Path = "logs/copilot.jsonl",
    frontend_origin: str | None = None,
    max_messages: int | None = None,
) -> FastAPI:
    """Build the FastAPI backend supporting both Phase 1 staff routes and Phase 2 customer routes."""
    llm = model if model is not None else get_model()
    db_path = os.getenv("DB_PATH", "db/quickbasket.db")
    store_obj = (
        store if store is not None else Store(data_dir="data", today=store_today(), db_path=db_path)
    )
    if desk is not None:
        desk_obj = desk
    elif store is not None and getattr(store, "_db_conn", None) is None:
        desk_obj = _InMemoryFallbackDesk()
    else:
        desk_obj = _default_desk()
    history_db_path = getattr(desk_obj, "db_path", ":memory:")
    chat_history = _ChatHistoryStore(db_path=history_db_path)
    customers_map = customers if customers is not None else load_customers("data/customers.json")
    active_log = Path(log_path)
    origin = (
        frontend_origin
        if frontend_origin is not None
        else os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")
    ).rstrip("/")
    chat_limit = (
        max_messages if max_messages is not None else int(os.getenv("MAX_MESSAGES_PER_10_MIN", "20"))
    )
    window_seconds = 600.0
    max_login_failures = 5
    chat_hits: dict[str, list[float]] = {}
    login_fails: dict[str, list[float]] = {}
    locked_until: dict[str, float] = {}

    def _prune(timestamps: list[float], now: float) -> list[float]:
        cutoff = now - window_seconds
        return [ts for ts in timestamps if ts > cutoff]

    def _check_rate_limit(customer_id: str) -> bool:
        now = time.time()
        hits = _prune(chat_hits.get(customer_id, []), now)
        if len(hits) >= chat_limit:
            chat_hits[customer_id] = hits
            return False
        hits.append(now)
        chat_hits[customer_id] = hits
        return True

    def _is_login_locked(customer_id: str) -> bool:
        now = time.time()
        until = locked_until.get(customer_id, 0.0)
        if until > now:
            return True
        if until:
            locked_until.pop(customer_id, None)
        return False

    def _record_login_failure(customer_id: str) -> bool:
        now = time.time()
        fails = _prune(login_fails.get(customer_id, []), now)
        fails.append(now)
        if len(fails) >= max_login_failures:
            locked_until[customer_id] = now + window_seconds
            login_fails.pop(customer_id, None)
            return True
        login_fails[customer_id] = fails
        return False

    staff_agent = build_agent(model=llm, store=store_obj, log_path=active_log)
    pending_by_thread: dict[str, list[dict[str, Any]]] = {}

    customer_agent_holder: dict[str, Any] = {"agent": None}

    def _get_customer_agent() -> Any:
        if customer_agent_holder["agent"] is None:
            search_obj = (
                search
                if search is not None
                else HelpSearch(
                    get_vector_client(),
                    get_embeddings(),
                    index_name=os.getenv("PINECONE_INDEX", "quickbasket-help"),
                    min_score=float(os.getenv("MIN_SCORE", "0.6")),
                )
            )
            customer_agent_holder["agent"] = build_customer_agent(
                model=llm,
                store=store_obj,
                desk=desk_obj,
                search=search_obj,
                customers=customers_map,
                log_path=active_log,
            )
        return customer_agent_holder["agent"]

    sessions: dict[str, dict[str, str]] = {}
    bearer_scheme = HTTPBearer(auto_error=False)

    app = FastAPI(title="QuickBasket Customer Assistant API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _require_session(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    ) -> tuple[str, dict[str, str]]:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated.",
            )
        token = credentials.credentials
        session = sessions.get(token)
        if session is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated.",
            )
        return token, session

    # --- Phase 2 Customer API routes ---

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Health check endpoint (A8)."""
        return {"status": "ok"}

    @app.post("/api/login")
    def login(body: LoginRequest) -> dict[str, str]:
        """Authenticate customer by ID + last 4 phone digits and issue a Bearer token (A1, A2, G16)."""
        cid = body.customer_id.strip().upper()
        key_id = cid or "UNKNOWN"
        if _is_login_locked(key_id):
            log_event(
                active_log,
                "login",
                level="WARNING",
                customer_id=cid or "unknown",
                ok=False,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many wrong login attempts. Please wait 10 minutes and try again.",
            )
        if not check_login(customers_map, cid, body.last4):
            _record_login_failure(key_id)
            log_event(
                active_log,
                "login",
                level="WARNING",
                customer_id=cid or "unknown",
                ok=False,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Wrong customer ID or digits.",
            )

        login_fails.pop(key_id, None)
        token = secrets.token_urlsafe(32)
        name = str(customers_map[cid].get("name", ""))
        sessions[token] = {"customer_id": cid, "name": name}
        log_event(
            active_log,
            "login",
            level="INFO",
            customer_id=cid,
            ok=True,
        )
        return {"token": token, "customer_id": cid, "name": name}

    @app.post("/api/logout")
    def logout(auth: tuple[str, dict[str, str]] = Depends(_require_session)) -> dict[str, bool]:
        """Invalidate the caller's session token (A2, A8)."""
        token, _ = auth
        sessions.pop(token, None)
        return {"ok": True}

    def _active_staff_takeover(customer_id: str) -> dict[str, Any] | None:
        if not hasattr(desk_obj, "open_tickets"):
            return None
        for t in desk_obj.open_tickets():
            if (
                t.get("customer_id") == customer_id
                and t.get("reason") == "asked_for_human"
                and t.get("status") in ("in_progress", "waiting_on_customer")
            ):
                return t
        return None

    @app.post("/api/chat")
    def api_chat(
        body: CustomerChatRequest,
        auth: tuple[str, dict[str, str]] = Depends(_require_session),
    ) -> dict[str, Any]:
        """Send one chat message for the authenticated customer (A3, A8, A9, A11, G15, W6-b)."""
        _, session = auth
        customer_id = session["customer_id"]
        if not _check_rate_limit(customer_id):
            log_event(
                active_log,
                "rate_limited",
                level="WARNING",
                customer_id=customer_id,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Message limit reached (20 messages per 10 minutes). Please wait a few minutes and try again.",
            )
        try:
            handover_ticket: dict[str, str] | None = None
            handover_reason = detect_handover(body.message)

            # W6-b: While staff are actively handling an asked_for_human ticket, pause AI
            # and route all messages straight to staff (unless safety/legal triggers a new ticket).
            if handover_reason not in ("safety", "legal"):
                takeover = _active_staff_takeover(customer_id)
                if takeover is not None:
                    tid = str(takeover["ticket_id"])
                    tstatus = str(takeover.get("status", "waiting_on_customer"))
                    ticket_ref = {"ticket_id": tid, "status": tstatus}
                    chat_history.add(
                        customer_id,
                        body.chat_id,
                        "user",
                        body.message,
                        ticket=ticket_ref,
                    )
                    log_event(
                        active_log,
                        "message_in",
                        thread_id=f"{customer_id}:{body.chat_id}",
                        customer_id=customer_id,
                        text=body.message,
                        chars=len(body.message),
                    )
                    return {
                        "chat_id": body.chat_id,
                        "reply": (
                            f"Sent to our team on Ticket {tid} ({tstatus}). "
                            "Please wait here for a staff reply."
                        ),
                        "sources": [],
                        "ticket": ticket_ref,
                    }

            if handover_reason is not None:
                created = desk_obj.create(
                    customer_id=customer_id,
                    reason=handover_reason,
                    summary=body.message.strip()[:200] or handover_reason,
                    chat_summary=body.message,
                )
                if created.get("ok"):
                    tid = str(created["ticket_id"])
                    tstatus = str(created.get("status", "open"))
                    handover_ticket = {"ticket_id": tid, "status": tstatus}
                    log_event(
                        active_log,
                        "escalated",
                        customer_id=customer_id,
                        reason=handover_reason,
                        ticket_id=tid,
                    )
                    if not created.get("existing"):
                        log_event(
                            active_log,
                            "ticket_created",
                            customer_id=customer_id,
                            ticket_id=tid,
                            reason=handover_reason,
                            priority=REASONS.get(handover_reason, "normal"),
                        )

            out = chat_once(_get_customer_agent(), customer_id, body.chat_id, body.message)
            reply = out["reply"]
            ticket = handover_ticket or out["ticket"]
            if ticket and ticket.get("ticket_id"):
                tid = ticket["ticket_id"]
                tstatus = ticket.get("status", "open")
                if tid not in reply or "24 hours" not in reply:
                    reply = (
                        f"{reply}\n\nTicket {tid} ({tstatus}). "
                        "Our team replies within 24 hours."
                    ).strip()
            chat_history.add(customer_id, body.chat_id, "user", body.message, ticket=ticket)
            chat_history.add(
                customer_id,
                body.chat_id,
                "assistant",
                reply,
                sources=out["sources"],
                ticket=ticket,
            )
            return {
                "chat_id": body.chat_id,
                "reply": reply,
                "sources": out["sources"],
                "ticket": ticket,
            }
        except Exception as exc:
            log_event(
                active_log,
                "error",
                level="ERROR",
                customer_id=customer_id,
                where="api_chat",
                error=str(exc),
            )
            return {
                "chat_id": body.chat_id,
                "reply": (
                    "Sorry, something went wrong while handling your request. "
                    "Would you like me to create a support ticket for our team?"
                ),
                "sources": [],
                "ticket": None,
            }

    @app.get("/api/tickets")
    def api_tickets(
        auth: tuple[str, dict[str, str]] = Depends(_require_session),
    ) -> dict[str, list[dict[str, Any]]]:
        """Return tickets belonging to the logged-in customer (A8, T10)."""
        _, session = auth
        return {"tickets": desk_obj.for_customer(session["customer_id"])}

    @app.get("/api/chats")
    def api_chats(
        auth: tuple[str, dict[str, str]] = Depends(_require_session),
    ) -> dict[str, list[dict[str, Any]]]:
        """List all saved chats belonging to the logged-in customer (W7-c, W7-d)."""
        _, session = auth
        return {"chats": chat_history.list_chats(session["customer_id"])}

    @app.get("/api/chats/{chat_id}")
    def api_chat_messages(
        chat_id: str,
        auth: tuple[str, dict[str, str]] = Depends(_require_session),
    ) -> dict[str, Any]:
        """Return saved messages for one chat belonging to the logged-in customer (W7-b, W7-d)."""
        _, session = auth
        return {
            "chat_id": chat_id,
            "messages": chat_history.get_messages(session["customer_id"], chat_id),
        }

    # --- Phase 1 Staff API routes (preserved for backward compatibility) ---

    @app.post("/chat")
    def post_chat(req: ChatRequest) -> dict[str, Any]:
        """Send a staff-copilot message on a thread and return reply or approval request."""
        try:
            result = staff_agent.invoke(
                {"messages": [{"role": "user", "content": req.message}]},
                config={"configurable": {"thread_id": req.thread_id}},
            )
            return _format_agent_result(result, req.thread_id, pending_by_thread)
        except Exception as exc:
            log_event(
                active_log,
                "error",
                level="ERROR",
                thread_id=req.thread_id,
                where="post_chat",
                error=str(exc),
            )
            return {
                "status": "ok",
                "thread_id": req.thread_id,
                "reply": "Sorry, I encountered a temporary error. Please try again in a moment.",
            }

    @app.post("/approve")
    def post_approve(req: ApproveRequest) -> dict[str, Any]:
        """Approve or reject a pending refund on a thread and resume the chat."""
        reason = req.reason.strip() or "No reason provided"
        log_event(
            active_log,
            "approval",
            thread_id=req.thread_id,
            tool="issue_refund",
            decision=req.decision,
            reason=reason,
        )
        decision_payload: dict[str, Any] = (
            {"type": "approve"}
            if req.decision == "approve"
            else {"type": "reject", "message": reason}
        )
        try:
            result = staff_agent.invoke(
                Command(resume={"decisions": [decision_payload]}),
                config={"configurable": {"thread_id": req.thread_id}},
            )
            return _format_agent_result(result, req.thread_id, pending_by_thread)
        except Exception as exc:
            pending_by_thread.pop(req.thread_id, None)
            log_event(
                active_log,
                "error",
                level="ERROR",
                thread_id=req.thread_id,
                where="post_approve",
                error=str(exc),
            )
            return {
                "status": "ok",
                "thread_id": req.thread_id,
                "reply": "Sorry, the model hit a temporary error after your decision. Please try again.",
            }

    @app.get("/pending")
    def get_pending() -> list[dict[str, Any]]:
        """Return all threads currently paused waiting for staff refund approval."""
        return [
            {"thread_id": tid, "pending": items}
            for tid, items in pending_by_thread.items()
        ]

    @app.get("/tickets")
    def get_tickets() -> list[dict[str, Any]]:
        """Return tickets from both the Phase 1 store and Phase 2 TicketDesk with live threads."""
        combined: list[dict[str, Any]] = list(store_obj.list_tickets())
        seen_ids = {str(t.get("ticket_id")) for t in combined}
        if hasattr(desk_obj, "open_tickets"):
            for t in desk_obj.open_tickets():
                tid = str(t.get("ticket_id"))
                if tid not in seen_ids:
                    entry = dict(t)
                    entry["messages"] = chat_history.get_messages_for_ticket(tid)
                    combined.append(entry)
                    seen_ids.add(tid)
        return combined

    @app.post("/tickets/{ticket_id}/reply")
    def reply_to_ticket(ticket_id: str, body: TicketReplyRequest) -> dict[str, Any]:
        """Save a staff reply on a TicketDesk ticket (status -> waiting_on_customer)."""
        if not hasattr(desk_obj, "reply"):
            raise HTTPException(status_code=400, detail="Ticket replies are unavailable.")
        res = desk_obj.reply(ticket_id, body.text)
        if not res.get("ok"):
            raise HTTPException(status_code=400, detail=str(res.get("error", "Reply failed.")))
        ticket = desk_obj.get(ticket_id) if hasattr(desk_obj, "get") else None
        cid = str((ticket or {}).get("customer_id", ""))
        if cid:
            target_chat_id = chat_history.find_chat_id_for_ticket(cid, ticket_id) or ticket_id
            chat_history.add(
                cid,
                target_chat_id,
                "staff",
                body.text.strip(),
                ticket={"ticket_id": ticket_id, "status": "waiting_on_customer"},
            )
        log_event(
            active_log,
            "ticket_updated",
            customer_id=cid or None,
            ticket_id=ticket_id,
            status=(ticket or {}).get("status", "waiting_on_customer"),
        )
        return {"ok": True, "ticket_id": ticket_id, "status": "waiting_on_customer"}

    @app.post("/tickets/{ticket_id}/status")
    def update_ticket_status(ticket_id: str, body: TicketStatusRequest) -> dict[str, Any]:
        """Update a TicketDesk ticket status following T3 transitions."""
        if not hasattr(desk_obj, "set_status"):
            raise HTTPException(status_code=400, detail="Ticket status updates are unavailable.")
        res = desk_obj.set_status(ticket_id, body.status)
        if not res.get("ok"):
            raise HTTPException(status_code=400, detail=str(res.get("error", "Invalid status.")))
        ticket = desk_obj.get(ticket_id) if hasattr(desk_obj, "get") else None
        log_event(
            active_log,
            "ticket_updated",
            customer_id=(ticket or {}).get("customer_id"),
            ticket_id=ticket_id,
            status=body.status,
        )
        return {"ok": True, "ticket_id": ticket_id, "status": body.status}

    @app.post("/tickets/{ticket_id}/approve")
    def approve_ticket_refund(ticket_id: str) -> dict[str, Any]:
        """Approve a Phase 2 refund_review ticket (re-checks refund rules)."""
        res = approve_refund_ticket(desk_obj, store_obj, ticket_id)
        if not res.get("ok"):
            raise HTTPException(status_code=400, detail=str(res.get("error", "Approval failed.")))
        ticket = desk_obj.get(ticket_id) if hasattr(desk_obj, "get") else None
        log_event(
            active_log,
            "refund_paid",
            customer_id=(ticket or {}).get("customer_id"),
            refund_id=res.get("refund_id"),
            amount=res.get("amount"),
        )
        return res

    @app.post("/tickets/{ticket_id}/reject")
    def reject_ticket_refund(ticket_id: str, body: TicketRejectRequest) -> dict[str, Any]:
        """Reject a Phase 2 refund_review ticket with a customer-visible reason."""
        res = reject_refund_ticket(desk_obj, ticket_id, body.reason)
        if not res.get("ok"):
            raise HTTPException(status_code=400, detail=str(res.get("error", "Rejection failed.")))
        ticket = desk_obj.get(ticket_id) if hasattr(desk_obj, "get") else None
        log_event(
            active_log,
            "ticket_updated",
            customer_id=(ticket or {}).get("customer_id"),
            ticket_id=ticket_id,
            status="resolved",
        )
        return res

    @app.get("/refunds")
    def get_refunds() -> list[dict[str, Any]]:
        """Return all refunds issued in this API's store."""
        return store_obj.list_refunds()

    @app.get("/logs/summary")
    def get_logs_summary() -> dict[str, int]:
        """Return the JSON Lines log summary."""
        return summarize_logs(active_log)

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    if frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    return app
