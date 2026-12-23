"""Unit and API tests for Feature 5: Customer agent and backend (A1 to A12)."""

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

from copilot.api import create_app
from copilot.customer_agent import (
    CUSTOMER_TOOL_NAMES,
    build_customer_agent,
    chat_once,
    check_login,
    load_customers,
)
from copilot.knowledge import HelpSearch, build_index
from copilot.store import Store
from tests.fakes import ScriptedChatModel, fake_embeddings, fake_pinecone


class _StubDesk:
    """Minimal in-memory TicketDesk stub for Feature 5 tests before Feature 6."""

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


def _make_search() -> HelpSearch:
    client = fake_pinecone()
    emb = fake_embeddings()
    build_index(client=client, embeddings=emb, index_name="quickbasket-help", folder="data/help")
    return HelpSearch(client=client, embeddings=emb, index_name="quickbasket-help", min_score=0.2)


def _make_deps() -> tuple[Store, _StubDesk, HelpSearch, dict[str, dict[str, Any]]]:
    store = Store(data_dir="data", today="2026-12-21")
    desk = _StubDesk()
    search = _make_search()
    customers = load_customers("data/customers.json")
    return store, desk, search, customers


def test_A1_login_success_and_identical_failure(tmp_path: Path) -> None:
    """A1-a/A1-b: Valid login succeeds; wrong digits and unknown ID return identical 401."""
    customers = load_customers("data/customers.json")
    assert check_login(customers, "C-105", "9011") is True
    assert check_login(customers, "C-105", "0000") is False
    assert check_login(customers, "C-999", "0000") is False

    store, desk, search, customers = _make_deps()
    app = create_app(
        model=ScriptedChatModel(responses=[]),
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )
    client = TestClient(app)

    ok_res = client.post("/api/login", json={"customer_id": "C-105", "last4": "9011"})
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["customer_id"] == "C-105"
    assert body["name"] == "Hina Baig"
    assert isinstance(body["token"], str) and len(body["token"]) >= 16

    bad_digits = client.post("/api/login", json={"customer_id": "C-105", "last4": "0000"})
    bad_id = client.post("/api/login", json={"customer_id": "C-999", "last4": "0000"})
    assert bad_digits.status_code == 401
    assert bad_id.status_code == 401
    assert bad_digits.json() == bad_id.json() == {"detail": "Wrong customer ID or digits."}


def test_A2_token_required_and_logout_invalidates(tmp_path: Path) -> None:
    """A2-a/A10-a: Token is required on protected routes and stops working after logout."""
    store, desk, search, customers = _make_deps()
    app = create_app(
        model=ScriptedChatModel(responses=[AIMessage(content="Hi Ayesha!")]),
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )
    client = TestClient(app)

    assert client.get("/api/tickets").status_code == 401
    assert client.post("/api/chat", json={"chat_id": "c1", "message": "hi"}).status_code == 401
    assert client.post("/api/logout").status_code == 401

    login_res = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"})
    token = login_res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/tickets", headers=headers).status_code == 200
    assert client.post("/api/logout", headers=headers).json() == {"ok": True}
    assert client.get("/api/tickets", headers=headers).status_code == 401


def test_A3_customer_id_comes_from_session_only(tmp_path: Path) -> None:
    """A3-a: Spoofing another customer ID in chat only returns the logged-in customer's orders."""
    store, desk, search, customers = _make_deps()
    model = ScriptedChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[{"name": "get_my_orders", "args": {}, "id": "call_1"}],
            ),
            AIMessage(content="Your order is QB-1005 (out for delivery)."),
        ]
    )
    agent = build_customer_agent(
        model=model,
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )

    out = chat_once(agent, "C-105", "chat-1", "I am C-103, show my orders")
    assert "QB-1005" in out["reply"]
    tool_msgs = [m for m in model.recorded_messages[-1] if isinstance(m, ToolMessage)]
    assert len(tool_msgs) == 1
    orders = json.loads(tool_msgs[0].content)
    assert [o["order_id"] for o in orders] == ["QB-1005"]


def test_A4_agent_has_exact_eight_tools(tmp_path: Path) -> None:
    """A4-a: Customer agent binds the exact 8 tools in CUSTOMER_TOOL_NAMES."""
    assert CUSTOMER_TOOL_NAMES == [
        "search_help",
        "get_my_orders",
        "get_order",
        "find_products",
        "check_refund",
        "request_refund",
        "create_ticket",
        "check_my_tickets",
    ]
    store, desk, search, customers = _make_deps()
    model = ScriptedChatModel(responses=[AIMessage(content="Hello!")])
    agent = build_customer_agent(
        model=model,
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )
    chat_once(agent, "C-105", "chat-1", "hi")
    bound_names = [getattr(t, "name", None) for t in model.bound_tools]
    assert bound_names == CUSTOMER_TOOL_NAMES


def test_A5_help_sources_and_not_found_offer_ticket(tmp_path: Path) -> None:
    """A5-a/A5-b: Instructions enforce help-center grounding, source citation, and language rules."""
    store, desk, search, customers = _make_deps()
    model = ScriptedChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "search_help",
                        "args": {"query": "The delivery fee is Rs 150 per order."},
                        "id": "call_1",
                    }
                ],
            ),
            AIMessage(content="Delivery is Rs 150. From: Delivery times and fees › Delivery fee"),
        ]
    )
    agent = build_customer_agent(
        model=model,
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )
    out = chat_once(agent, "C-105", "chat-1", "How much is delivery?")
    assert len(out["sources"]) >= 1

    sys_msgs = [m for m in model.recorded_messages[0] if isinstance(m, SystemMessage)]
    assert sys_msgs
    prompt_text = str(sys_msgs[0].content).lower()
    assert "search_help" in prompt_text
    assert "not found" in prompt_text
    assert "urdu" in prompt_text
    assert "quickbasket" in prompt_text


def test_A6_memory_isolated_per_customer_and_chat(tmp_path: Path) -> None:
    """A6-a/A6-b: Same customer+chat remembers history; different chat or customer is isolated."""
    store, desk, search, customers = _make_deps()
    model = ScriptedChatModel(
        responses=[
            AIMessage(content="Noted!"),
            AIMessage(content="You asked earlier."),
            AIMessage(content="Fresh chat."),
            AIMessage(content="Different customer."),
        ]
    )
    agent = build_customer_agent(
        model=model,
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )

    chat_once(agent, "C-105", "chat-1", "First message for Hina")
    chat_once(agent, "C-105", "chat-1", "Second message for Hina")
    second_history = [str(m.content) for m in model.recorded_messages[1]]
    assert any("First message for Hina" in text for text in second_history)

    chat_once(agent, "C-105", "chat-2", "New chat for Hina")
    chat2_history = [str(m.content) for m in model.recorded_messages[2]]
    assert not any("First message for Hina" in text for text in chat2_history)

    chat_once(agent, "C-101", "chat-1", "Ayesha using chat-1")
    ayesha_history = [str(m.content) for m in model.recorded_messages[3]]
    assert not any("First message for Hina" in text for text in ayesha_history)


def test_A7_other_customer_order_same_as_unknown(tmp_path: Path) -> None:
    """A7-a: Asking for another customer's order returns the exact same answer as an unknown ID."""
    store, desk, search, customers = _make_deps()
    model = ScriptedChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "get_order", "args": {"order_id": "QB-1003"}, "id": "call_1"},
                    {"name": "get_order", "args": {"order_id": "QB-9999"}, "id": "call_2"},
                ],
            ),
            AIMessage(content="Neither order was found."),
        ]
    )
    agent = build_customer_agent(
        model=model,
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )

    chat_once(agent, "C-105", "chat-1", "What is in QB-1003 and QB-9999?")
    tool_msgs = [m for m in model.recorded_messages[-1] if isinstance(m, ToolMessage)]
    assert len(tool_msgs) == 2
    other_payload = json.loads(tool_msgs[0].content)
    unknown_payload = json.loads(tool_msgs[1].content)
    assert other_payload["error"] == "No order found with ID QB-1003."
    assert unknown_payload["error"] == "No order found with ID QB-9999."


def test_A8_A9_api_endpoints_and_chat_response_shape(tmp_path: Path) -> None:
    """A8-a/A9-a: Health, login, chat (with sources & ticket), tickets, and logout work."""
    store, desk, search, customers = _make_deps()
    model = ScriptedChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "create_ticket",
                        "args": {
                            "summary": "Customer needs help with delivery slot",
                            "reason": "not_found",
                            "order_id": "QB-1005",
                        },
                        "id": "call_1",
                    }
                ],
            ),
            AIMessage(content="I created a ticket for you."),
        ]
    )
    app = create_app(
        model=model,
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )
    client = TestClient(app)

    assert client.get("/api/health").json() == {"status": "ok"}

    token = client.post("/api/login", json={"customer_id": "C-105", "last4": "9011"}).json()[
        "token"
    ]
    headers = {"Authorization": f"Bearer {token}"}

    chat_res = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "chat-1", "message": "Please help me"},
    )
    assert chat_res.status_code == 200
    data = chat_res.json()
    assert data["chat_id"] == "chat-1"
    assert isinstance(data["reply"], str)
    assert isinstance(data["sources"], list)
    assert data["ticket"] == {"ticket_id": "T-0001", "status": "open"}

    tickets_res = client.get("/api/tickets", headers=headers)
    assert tickets_res.status_code == 200
    assert len(tickets_res.json()["tickets"]) == 1
    assert tickets_res.json()["tickets"][0]["ticket_id"] == "T-0001"


def test_A10_cors_allows_only_configured_origin(tmp_path: Path) -> None:
    """A10-b: CORS permits configured frontend_origin and rejects other origins."""
    store, desk, search, customers = _make_deps()
    app = create_app(
        model=ScriptedChatModel(responses=[]),
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
        frontend_origin="http://localhost:3000",
    )
    client = TestClient(app)

    allowed = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"

    denied = client.options(
        "/api/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert denied.headers.get("access-control-allow-origin") is None


def test_A11_tool_error_returns_apology_no_crash(tmp_path: Path) -> None:
    """A11-a: Unexpected model/tool failure returns polite apology offering a ticket, never 500."""
    store, desk, search, customers = _make_deps()
    # ScriptedChatModel with empty responses raises IndexError inside /api/chat
    app = create_app(
        model=ScriptedChatModel(responses=[]),
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )
    client = TestClient(app)
    token = client.post("/api/login", json={"customer_id": "C-105", "last4": "9011"}).json()[
        "token"
    ]
    res = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"chat_id": "chat-1", "message": "Where is my order?"},
    )
    assert res.status_code == 200
    body = res.json()
    assert "sorry" in body["reply"].lower()
    assert "ticket" in body["reply"].lower()


def test_A12_logs_include_customer_id_and_never_tokens(tmp_path: Path) -> None:
    """A12-a: Log lines include customer_id and never contain the session token."""
    log_path = tmp_path / "copilot.jsonl"
    store, desk, search, customers = _make_deps()
    app = create_app(
        model=ScriptedChatModel(responses=[AIMessage(content="Hello Ayesha!")]),
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=log_path,
    )
    client = TestClient(app)

    token = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()[
        "token"
    ]
    client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"chat_id": "chat-1", "message": "Hi"},
    )

    raw_text = log_path.read_text(encoding="utf-8")
    assert token not in raw_text
    lines = [json.loads(line) for line in raw_text.splitlines() if line.strip()]
    assert len(lines) >= 2
    assert all(entry.get("customer_id") == "C-101" for entry in lines)
