"""FastAPI HTTP backend for QuickBasket Support Copilot (Bonus 3)."""

from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langgraph.types import Command
from pydantic import BaseModel, Field

from copilot.agent import build_agent
from copilot.config import get_model
from copilot.logs import log_event, summarize_logs
from copilot.store import Store


class ChatRequest(BaseModel):
    """Payload for POST /chat."""

    thread_id: str = Field(min_length=1)
    message: str


class ApproveRequest(BaseModel):
    """Payload for POST /approve."""

    thread_id: str = Field(min_length=1)
    decision: Literal["approve", "reject"]
    reason: str = ""


def _format_agent_result(
    result: dict[str, Any],
    thread_id: str,
    pending_by_thread: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Convert a LangGraph invoke result into an API response dict and update pending state."""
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
    model: BaseChatModel | None = None,
    store: Store | None = None,
    log_path: str | Path = "logs/copilot.jsonl",
) -> FastAPI:
    """Create an isolated FastAPI application wired to a Store and agent."""
    active_store = store if store is not None else Store()
    active_model = model if model is not None else get_model()
    active_log = Path(log_path)
    agent = build_agent(model=active_model, store=active_store, log_path=active_log)
    pending_by_thread: dict[str, list[dict[str, Any]]] = {}

    app = FastAPI(title="QuickBasket Support Copilot API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.post("/chat")
    def post_chat(req: ChatRequest) -> dict[str, Any]:
        """Send a customer message on a thread and return reply or approval request."""
        try:
            result = agent.invoke(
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
            result = agent.invoke(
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
        """Return all tickets created in this API's store."""
        return active_store.list_tickets()

    @app.get("/refunds")
    def get_refunds() -> list[dict[str, Any]]:
        """Return all refunds issued in this API's store."""
        return active_store.list_refunds()

    @app.get("/logs/summary")
    def get_logs_summary() -> dict[str, int]:
        """Return the JSON Lines log summary."""
        return summarize_logs(active_log)

    return app
