"""Checks for Feature 7: Customer web chat inside existing frontend/ folder (W1 to W8)."""

from pathlib import Path
import re

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from copilot.api import create_app
from copilot.customer_agent import load_customers
from copilot.knowledge import HelpSearch, build_index
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import ScriptedChatModel, fake_embeddings, fake_pinecone

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT.parent / "frontend"


def _make_client(tmp_path: Path) -> TestClient:
    cl = fake_pinecone()
    emb = fake_embeddings()
    build_index(cl, emb)
    search = HelpSearch(cl, emb, min_score=0.2)
    app = create_app(
        model=ScriptedChatModel(responses=[]),
        store=Store(data_dir="data", today="2026-12-21"),
        desk=TicketDesk(":memory:"),
        search=search,
        customers=load_customers("data/customers.json"),
        log_path=tmp_path / "copilot.jsonl",
    )
    return TestClient(app)


def test_W8_frontend_served_and_no_secrets(tmp_path: Path) -> None:
    """W8-a: FastAPI serves frontend/ at / and /staff.html; no web/ duplicate and zero secrets."""
    assert not (ROOT.parent / "web").exists(), "Use existing frontend/ folder instead of web/"
    client = _make_client(tmp_path)

    customer_resp = client.get("/")
    assert customer_resp.status_code == 200
    assert "QuickBasket Support" in customer_resp.text

    staff_resp = client.get("/staff.html")
    assert staff_resp.status_code == 200
    assert "QuickBasket Staff" in staff_resp.text

    secret_patterns = [
        r"GOOGLE_API_KEY",
        r"PINECONE_API_KEY",
        r"GROQ_API_KEY",
        r"AIza[0-9A-Za-z_-]{20,}",
        r"gsk_[0-9A-Za-z]{20,}",
        r"pcsk_[0-9A-Za-z]{20,}",
        r"QB-SECRET-7731",
    ]
    for path in (FRONTEND_DIR / "index.html", FRONTEND_DIR / "staff.html"):
        content = path.read_text(encoding="utf-8")
        for pat in secret_patterns:
            assert re.search(pat, content) is None, f"Secret pattern {pat} found in {path.name}"


def test_W1_W7_customer_page_contains_required_controls() -> None:
    """W1-W7 (incl. W2-b/c/d): Customer page includes login, typing…, 30s timeout, retry, controls."""
    html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")

    for required in [
        "Customer ID",
        "Last 4 digits",
        "typing…",
        "My tickets",
        "Talk to a person",
        "New Chat",
        "Log out",
        "30000",
        "AbortController",
        "Not answered",
        "Try again",
        "/api/login",
        "/api/chat",
        "/api/tickets",
        "/api/logout",
        "@media (max-width: 520px)",
    ]:
        assert required in html


def test_desk_tickets_appear_in_staff_tickets_endpoint(tmp_path: Path) -> None:
    """Tickets created in TicketDesk show up in GET /tickets for staff.html."""
    cl = fake_pinecone()
    emb = fake_embeddings()
    build_index(cl, emb)
    desk = TicketDesk(":memory:")
    desk.create(customer_id="C-101", reason="asked_for_human", summary="Need staff help")
    app = create_app(
        model=ScriptedChatModel(responses=[]),
        store=Store(data_dir="data", today="2026-12-21"),
        desk=desk,
        search=HelpSearch(cl, emb, min_score=0.2),
        customers=load_customers("data/customers.json"),
        log_path=tmp_path / "copilot.jsonl",
    )
    client = TestClient(app)
    rows = client.get("/tickets").json()
    assert len(rows) == 1
    assert rows[0]["ticket_id"] == "T-0001"
    assert rows[0]["summary"] == "Need staff help"

    # Staff reply endpoint updates TicketDesk and becomes visible to the customer.
    reply_resp = client.post("/tickets/T-0001/reply", json={"text": "Hi, I am checking this now."})
    assert reply_resp.status_code == 200
    assert reply_resp.json()["status"] == "waiting_on_customer"

    tok = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()["token"]
    my_tickets = client.get("/api/tickets", headers={"Authorization": f"Bearer {tok}"}).json()[
        "tickets"
    ]
    assert my_tickets[0]["staff_reply"] == "Hi, I am checking this now."
    assert my_tickets[0]["status"] == "waiting_on_customer"
    assert "internal_note" not in my_tickets[0]


def test_W7_b_c_d_persistent_chat_history_and_isolation(tmp_path: Path) -> None:
    """W7-b/c/d: Chat history persists in SQLite across restart and is strictly per customer."""
    db_file = tmp_path / "qb_chat.db"
    cl = fake_pinecone()
    emb = fake_embeddings()
    build_index(cl, emb)
    search = HelpSearch(cl, emb, min_score=0.2)
    customers = load_customers("data/customers.json")

    app1 = create_app(
        model=ScriptedChatModel(
            responses=[
                AIMessage(content="Order QB-1001 was delivered."),
                AIMessage(content="Sure, happy to help with a new chat!"),
            ]
        ),
        store=Store(data_dir="data", today="2026-12-21", db_path=db_file),
        desk=TicketDesk(db_path=db_file),
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )
    c1 = TestClient(app1)
    tok1 = c1.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()["token"]
    h1 = {"Authorization": f"Bearer {tok1}"}

    c1.post("/api/chat", headers=h1, json={"chat_id": "chat-a", "message": "Where is QB-1001?"})
    c1.post("/api/chat", headers=h1, json={"chat_id": "chat-b", "message": "Second chat hello"})

    # Simulate restart with a fresh FastAPI app reading the same SQLite DB
    app2 = create_app(
        model=ScriptedChatModel(responses=[]),
        store=Store(data_dir="data", today="2026-12-21", db_path=db_file),
        desk=TicketDesk(db_path=db_file),
        search=search,
        customers=customers,
        log_path=tmp_path / "copilot.jsonl",
    )
    c2 = TestClient(app2)

    assert c2.get("/api/chats").status_code == 401
    tok1_new = c2.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()["token"]
    h1_new = {"Authorization": f"Bearer {tok1_new}"}

    chats_res = c2.get("/api/chats", headers=h1_new)
    assert chats_res.status_code == 200
    chat_ids = [ch["chat_id"] for ch in chats_res.json()["chats"]]
    assert set(chat_ids) == {"chat-a", "chat-b"}

    detail_res = c2.get("/api/chats/chat-a", headers=h1_new)
    assert detail_res.status_code == 200
    msgs = detail_res.json()["messages"]
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user" and msgs[0]["text"] == "Where is QB-1001?"
    assert msgs[1]["role"] == "assistant" and "QB-1001" in msgs[1]["text"]

    # W7-d: Another customer (C-103) must never see C-101's chats
    tok3 = c2.post("/api/login", json={"customer_id": "C-103", "last4": "6789"}).json()["token"]
    h3 = {"Authorization": f"Bearer {tok3}"}
    assert c2.get("/api/chats", headers=h3).json()["chats"] == []
    assert c2.get("/api/chats/chat-a", headers=h3).json()["messages"] == []


def test_W6_b_c_d_live_staff_takeover_until_resolved(tmp_path: Path) -> None:
    """W6-b/c/d: After staff reply on asked_for_human, AI pauses until resolved and thread syncs."""
    db_file = tmp_path / "qb_takeover.db"
    cl = fake_pinecone()
    emb = fake_embeddings()
    build_index(cl, emb)
    model = ScriptedChatModel(
        responses=[
            AIMessage(content="I opened a ticket for our team."),
            AIMessage(content="AI is back after resolution."),
        ]
    )
    app = create_app(
        model=model,
        store=Store(data_dir="data", today="2026-12-21", db_path=db_file),
        desk=TicketDesk(db_path=db_file),
        search=HelpSearch(cl, emb, min_score=0.2),
        customers=load_customers("data/customers.json"),
        log_path=tmp_path / "copilot.jsonl",
    )
    client = TestClient(app)
    tok = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}

    # 1. Customer requests human -> creates T-0001 (uses model response #0)
    r1 = client.post("/api/chat", headers=h, json={"chat_id": "hc1", "message": "I want to talk to a real person"})
    assert r1.status_code == 200
    assert r1.json()["ticket"]["ticket_id"] == "T-0001"
    calls_before_staff = len(model.recorded_messages)

    # 2. Staff replies -> ticket moves to waiting_on_customer
    assert client.post("/tickets/T-0001/reply", json={"text": "Hi, how can we help you?"}).status_code == 200

    # 3. Customer sends follow-up -> AI MUST NOT be called; routed directly to T-0001
    r2 = client.post("/api/chat", headers=h, json={"chat_id": "hc1", "message": "hi i want to return my order"})
    assert r2.status_code == 200
    assert len(model.recorded_messages) == calls_before_staff
    assert r2.json()["ticket"]["ticket_id"] == "T-0001"
    assert "T-0001" in r2.json()["reply"]

    # 4. Staff replies again -> both customer and staff messages appear in order
    assert client.post("/tickets/T-0001/reply", json={"text": "Sure, which order ID?"}).status_code == 200
    staff_tickets = client.get("/tickets").json()
    t1 = next(t for t in staff_tickets if t["ticket_id"] == "T-0001")
    thread_texts = [(m["role"], m["text"]) for m in t1["messages"]]
    assert ("staff", "Hi, how can we help you?") in thread_texts
    assert ("user", "hi i want to return my order") in thread_texts
    assert ("staff", "Sure, which order ID?") in thread_texts

    # Customer chat history also contains the staff replies in order
    chat_msgs = client.get("/api/chats/hc1", headers=h).json()["messages"]
    assert any(m["role"] == "staff" and "how can we help" in m["text"] for m in chat_msgs)
    assert any(m["role"] == "staff" and "which order ID" in m["text"] for m in chat_msgs)

    # 5. Staff resolves ticket -> AI handles the next message again (uses model response #1)
    assert client.post("/tickets/T-0001/status", json={"status": "resolved"}).status_code == 200
    r3 = client.post("/api/chat", headers=h, json={"chat_id": "hc1", "message": "Thanks, quick question"})
    assert r3.status_code == 200
    assert r3.json()["reply"] == "AI is back after resolution."
    assert len(model.recorded_messages) == calls_before_staff + 1
