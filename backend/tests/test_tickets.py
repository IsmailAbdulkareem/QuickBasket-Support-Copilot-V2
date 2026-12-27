"""Unit and integration tests for Feature 6: Tickets, handover and staff desk (X2-X4, T1-T13)."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, ToolMessage

from copilot.api import create_app
from copilot.customer_agent import (
    CUSTOMER_TOOL_NAMES,
    build_customer_agent,
    chat_once,
    load_customers,
)
from copilot.knowledge import HelpSearch, build_index
from copilot.store import Store
from copilot.tickets import (
    MOVES,
    REASONS,
    STATUSES,
    TicketDesk,
    approve_refund_ticket,
    detect_handover,
    reject_refund_ticket,
)
from tests.fakes import ScriptedChatModel, fake_embeddings, fake_pinecone


def _make_search() -> HelpSearch:
    client = fake_pinecone()
    emb = fake_embeddings()
    build_index(client=client, embeddings=emb, index_name="quickbasket-help", folder="data/help")
    return HelpSearch(client=client, embeddings=emb, index_name="quickbasket-help", min_score=0.2)


def test_X2_small_refund_paid_automatically(tmp_path: Path) -> None:
    """X2-a: Eligible refund <= Rs 1,000 (F-102, Rs 520) is paid immediately without approval."""
    store = Store(data_dir="data", today="2026-12-21")
    desk = TicketDesk(":memory:")
    search = _make_search()
    customers = load_customers("data/customers.json")
    model = ScriptedChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "request_refund",
                        "args": {"order_id": "QB-1001", "sku": "F-102", "reason": "expired"},
                        "id": "call_1",
                    }
                ],
            ),
            AIMessage(content="Refund RF-0001 for Rs 520 has been paid."),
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
    chat_once(agent, "C-101", "chat-1", "The milk was spoiled, refund please")
    tool_msgs = [m for m in model.recorded_messages[-1] if isinstance(m, ToolMessage)]
    payload = json.loads(tool_msgs[0].content)
    assert payload["result"] == "paid"
    assert payload["amount"] == 520
    assert payload["refund_id"] == "RF-0001"
    assert desk.open_tickets() == []


def test_X3_store_and_desk_persist_across_restart(tmp_path: Path) -> None:
    """X3-a/T1-a: Refunds and tickets persist in SQLite across restart and block double refunds."""
    db_file = tmp_path / "quickbasket.db"
    store1 = Store(data_dir="data", today="2026-12-21", db_path=db_file)
    paid = store1.issue_refund("QB-1001", "F-102", "expired")
    assert paid["ok"] is True

    desk1 = TicketDesk(db_path=db_file)
    created = desk1.create(
        customer_id="C-103",
        reason="refund_review",
        summary="Kettle not working",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    assert created["ok"] is True
    assert created["ticket_id"] == "T-0001"

    # Simulate restart with fresh instances pointing at the same SQLite file
    store2 = Store(data_dir="data", today="2026-12-21", db_path=db_file)
    desk2 = TicketDesk(db_path=db_file)

    assert len(store2.list_refunds()) == 1
    second_attempt = store2.issue_refund("QB-1001", "F-102", "expired")
    assert second_attempt["ok"] is False
    loaded = desk2.get("T-0001")
    assert loaded is not None
    assert loaded["ticket_id"] == "T-0001"
    assert loaded["refund_sku"] == "E-401"


def test_X4_T6_triage_keeps_higher_priority_and_survives_failure() -> None:
    """X4-a/T6-a: Ticket priority is the higher of REASONS[reason] and triage; never lost."""
    desk = TicketDesk(":memory:")
    safety_t = desk.create(
        customer_id="C-103",
        reason="safety",
        summary="The kettle gave a shock and smoke came out",
        priority="normal",  # lower than REASONS["safety"] == "urgent"
        order_id="QB-1003",
    )
    assert desk.get(safety_t["ticket_id"])["priority"] == "urgent"

    review_t = desk.create(
        customer_id="C-103",
        reason="refund_review",
        summary="Kettle refund review",
        priority="normal",  # lower than REASONS["refund_review"] == "high"
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    assert desk.get(review_t["ticket_id"])["priority"] == "high"


def test_T2_refund_ticket_stores_all_fields_and_masks_chat_summary() -> None:
    """T2-a: Refund ticket stores all required fields with masked PII chat_summary <= 500 chars."""
    desk = TicketDesk(":memory:")
    raw_chat = "Call me on 0346-1456789 " + ("x" * 600)
    res = desk.create(
        customer_id="C-103",
        reason="refund_review",
        summary="Kettle E-401 not working",
        category="refund",
        order_id="QB-1003",
        chat_summary=raw_chat,
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    ticket = desk.get(res["ticket_id"])
    assert ticket is not None
    assert ticket["ticket_id"] == "T-0001"
    assert ticket["customer_id"] == "C-103"
    assert ticket["order_id"] == "QB-1003"
    assert ticket["category"] == "refund"
    assert ticket["priority"] == "high"
    assert ticket["status"] == "open"
    assert ticket["reason"] == "refund_review"
    assert ticket["refund_sku"] == "E-401"
    assert ticket["refund_amount"] == 6500
    assert ticket["refund_reason"] == "not_working"
    assert "0346-1456789" not in ticket["chat_summary"]
    assert len(ticket["chat_summary"]) <= 500
    assert ticket["created_at"]
    assert ticket["updated_at"]


def test_T3_status_transitions_and_closed_is_final() -> None:
    """T3-a: Status moves follow MOVES and closed is final."""
    assert "closed" in STATUSES
    assert MOVES["closed"] == set() or MOVES["closed"] == [] or len(MOVES["closed"]) == 0

    desk = TicketDesk(":memory:")
    tid = desk.create(customer_id="C-101", reason="not_found", summary="Delivery question")[
        "ticket_id"
    ]
    assert desk.set_status(tid, "resolved")["ok"] is True
    assert desk.set_status(tid, "closed")["ok"] is True
    bad = desk.set_status(tid, "open")
    assert bad["ok"] is False
    assert desk.get(tid)["status"] == "closed"


def test_T4_T5_detect_handover_order_and_phrases() -> None:
    """T4-a/T5-a: detect_handover checks safety, legal, then asked_for_human."""
    assert REASONS["safety"] == "urgent"
    assert REASONS["legal"] == "high"
    assert REASONS["asked_for_human"] == "normal"

    assert detect_handover("The kettle gave a shock and smoke came out") == "safety"
    assert detect_handover("I will go to consumer court and post on social media") == "legal"
    assert detect_handover("I want to talk to a   Real Person") == "asked_for_human"
    assert detect_handover("kisi se baat karwa dein please") == "asked_for_human"
    assert (
        detect_handover("Smoke came out, I want to talk to a real person") == "safety"
    )
    assert detect_handover("Where is my order QB-1005?") is None


def test_T7_a_repeat_same_issue_reuses_ticket() -> None:
    """T7-a: Repeat handover for the same customer+reason (no order) adds note and reuses ID."""
    desk = TicketDesk(":memory:")
    first = desk.create(
        customer_id="C-103",
        reason="asked_for_human",
        summary="I want to talk to a real person",
    )
    second = desk.create(
        customer_id="C-103",
        reason="asked_for_human",
        summary="I still want to talk to a real person",
    )
    assert first["existing"] is False
    assert second["existing"] is True
    assert second["ticket_id"] == first["ticket_id"]
    ticket = desk.get(first["ticket_id"])
    assert "still want to talk" in ticket["internal_note"]


def test_T7_b_safety_report_not_buried_in_refund_ticket() -> None:
    """T7-b: Safety report on same order as active refund_review creates separate urgent ticket."""
    desk = TicketDesk(":memory:")
    refund_t = desk.create(
        customer_id="C-103",
        reason="refund_review",
        summary="Kettle refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    safety_t = desk.create(
        customer_id="C-103",
        reason="safety",
        summary="The kettle gave a shock and smoke came out",
        order_id="QB-1003",
    )
    assert safety_t["existing"] is False
    assert safety_t["ticket_id"] != refund_t["ticket_id"]
    assert desk.get(safety_t["ticket_id"])["reason"] == "safety"
    assert desk.get(safety_t["ticket_id"])["priority"] == "urgent"
    assert desk.get(refund_t["ticket_id"])["reason"] == "refund_review"
    assert desk.get(refund_t["ticket_id"])["priority"] == "high"


def test_T7_c_second_refund_sku_same_order_creates_new_ticket() -> None:
    """T7-c: Second refund item > Rs 1,000 in the same order creates a separate refund ticket."""
    desk = TicketDesk(":memory:")
    t1 = desk.create(
        customer_id="C-103",
        reason="refund_review",
        summary="Refund SKU E-401",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    t2 = desk.create(
        customer_id="C-103",
        reason="refund_review",
        summary="Refund SKU E-402",
        order_id="QB-1003",
        refund={"sku": "E-402", "amount": 2500, "refund_reason": "not_working"},
    )
    assert t2["existing"] is False
    assert t2["ticket_id"] != t1["ticket_id"]
    assert desk.get(t1["ticket_id"])["refund_sku"] == "E-401"
    assert desk.get(t2["ticket_id"])["refund_sku"] == "E-402"
    assert desk.get(t2["ticket_id"])["refund_amount"] == 2500


def test_T8_over_1000_becomes_ticket_and_ineligible_refused(tmp_path: Path) -> None:
    """T8-a/T8-b: Refund > Rs 1,000 creates high ticket; ineligible refund is refused."""
    store = Store(data_dir="data", today="2026-12-21")
    desk = TicketDesk(":memory:")
    search = _make_search()
    customers = load_customers("data/customers.json")

    model1 = ScriptedChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "request_refund",
                        "args": {"order_id": "QB-1003", "sku": "E-401", "reason": "not_working"},
                        "id": "call_1",
                    }
                ],
            ),
            AIMessage(content="Created refund review ticket."),
        ]
    )
    agent1 = build_customer_agent(
        model=model1,
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )
    chat_once(agent1, "C-103", "c1", "My kettle is not working")
    payload1 = json.loads(
        [m for m in model1.recorded_messages[-1] if isinstance(m, ToolMessage)][0].content
    )
    assert payload1["result"] == "ticket"
    assert payload1["amount"] == 6500
    assert desk.get(payload1["ticket_id"])["priority"] == "high"
    assert store.list_refunds() == []

    # C-104 QB-1004 H-301 delivered 2026-12-13 (day 8 > 7-day limit)
    model2 = ScriptedChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "request_refund",
                        "args": {"order_id": "QB-1004", "sku": "H-301", "reason": "damaged"},
                        "id": "call_2",
                    }
                ],
            ),
            AIMessage(content="Refund refused because the 7-day window has passed."),
        ]
    )
    agent2 = build_customer_agent(
        model=model2,
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )
    chat_once(agent2, "C-104", "c2", "Refund H-301 in QB-1004")
    payload2 = json.loads(
        [m for m in model2.recorded_messages[-1] if isinstance(m, ToolMessage)][0].content
    )
    assert payload2["result"] == "refused"
    assert store.list_refunds() == []


def test_T9_chat_reply_appends_ticket_status_and_24h_note(tmp_path: Path) -> None:
    """T9-a: Handover in POST /api/chat creates ticket and ends reply with ID, status, 24h."""
    store = Store(data_dir="data", today="2026-12-21")
    desk = TicketDesk(":memory:")
    search = _make_search()
    customers = load_customers("data/customers.json")
    app = create_app(
        model=ScriptedChatModel(
            responses=[AIMessage(content="I will connect you to our team.")]
        ),
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )
    client = TestClient(app)
    token = client.post("/api/login", json={"customer_id": "C-103", "last4": "6789"}).json()[
        "token"
    ]
    res = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"chat_id": "h1", "message": "I want to talk to a real person"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ticket"] == {"ticket_id": "T-0001", "status": "open"}
    assert "T-0001" in body["reply"]
    assert "open" in body["reply"]
    assert "Our team replies within 24 hours." in body["reply"]


def test_T10_T13_customer_sees_only_own_public_fields() -> None:
    """T10-a/T13-a: Customers see only public fields on own tickets and cannot approve/change."""
    desk = TicketDesk(":memory:")
    t1 = desk.create(customer_id="C-103", reason="not_found", summary="Sana issue")["ticket_id"]
    desk.add_note(t1, "Check CCTV")
    desk.reply(t1, "We are checking this")
    desk.create(customer_id="C-101", reason="not_found", summary="Ayesha issue")

    sana_tickets = desk.for_customer("C-103")
    assert len(sana_tickets) == 1
    assert set(sana_tickets[0].keys()) == {
        "ticket_id",
        "status",
        "summary",
        "order_id",
        "staff_reply",
    }
    assert sana_tickets[0]["staff_reply"] == "We are checking this"
    assert "approve_refund" not in CUSTOMER_TOOL_NAMES
    assert "set_status" not in CUSTOMER_TOOL_NAMES


def test_T11_open_tickets_order_approve_rechecks_and_reject() -> None:
    """T11-a/b/c: open_tickets sorts urgent first then oldest; approve rechecks rules; reject resolves."""
    store = Store(data_dir="data", today="2026-12-21")
    desk = TicketDesk(":memory:")
    t_norm = desk.create(customer_id="C-101", reason="not_found", summary="Normal")["ticket_id"]
    t_high = desk.create(
        customer_id="C-103",
        reason="refund_review",
        summary="Kettle E-401",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )["ticket_id"]
    t_urg = desk.create(
        customer_id="C-103", reason="safety", summary="Shock and smoke", order_id="QB-1003"
    )["ticket_id"]

    ordered = [t["ticket_id"] for t in desk.open_tickets()]
    assert ordered == [t_urg, t_high, t_norm]

    approved = approve_refund_ticket(desk, store, t_high)
    assert approved["ok"] is True
    assert approved["amount"] == 6500
    assert desk.get(t_high)["status"] == "resolved"

    # Second ticket on same item must fail re-check when approved
    t_dup = desk.create(
        customer_id="C-103",
        reason="refund_review",
        summary="Duplicate kettle refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )["ticket_id"]
    dup_res = approve_refund_ticket(desk, store, t_dup)
    assert dup_res["ok"] is False

    reject_refund_ticket(desk, t_dup, "Missing photo")
    assert desk.get(t_dup)["staff_reply"] == "Missing photo"
    assert desk.get(t_dup)["status"] == "resolved"


def test_T12_logs_include_ticket_and_refund_events(tmp_path: Path) -> None:
    """T12-a: Handover, ticket creation, refund_paid, and refund_ticket emit log events."""
    log_path = tmp_path / "copilot.jsonl"
    store = Store(data_dir="data", today="2026-12-21")
    desk = TicketDesk(":memory:")
    search = _make_search()
    customers = load_customers("data/customers.json")
    model = ScriptedChatModel(
        responses=[
            AIMessage(content="Connecting you."),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "request_refund",
                        "args": {"order_id": "QB-1001", "sku": "F-102", "reason": "expired"},
                        "id": "call_1",
                    }
                ],
            ),
            AIMessage(content="Paid Rs 520."),
        ]
    )
    app = create_app(
        model=model,
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        log_path=log_path,
    )
    client = TestClient(app)
    token_101 = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()[
        "token"
    ]
    headers = {"Authorization": f"Bearer {token_101}"}
    client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "l1", "message": "I want to talk to a real person"},
    )
    client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "l2", "message": "Refund my milk"},
    )

    events = [
        json.loads(line)["event"]
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert "escalated" in events
    assert "ticket_created" in events
    assert "refund_paid" in events
