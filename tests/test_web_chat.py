"""Checks for Feature 7: Customer web chat inside existing frontend/ folder (W1 to W8)."""

from pathlib import Path
import re

from fastapi.testclient import TestClient

from copilot.api import create_app
from copilot.customer_agent import load_customers
from copilot.knowledge import HelpSearch, build_index
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import ScriptedChatModel, fake_embeddings, fake_pinecone

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"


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
    assert not (ROOT / "web").exists(), "Use existing frontend/ folder instead of web/"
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
