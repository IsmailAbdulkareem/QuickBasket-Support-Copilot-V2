"""Unit tests for Bonus 4 & Separate UI (F1-F5, U1-U5)."""

from pathlib import Path

CUSTOMER_HTML = Path("../frontend/index.html")
STAFF_HTML = Path("../frontend/staff.html")


def _load(path: Path) -> str:
    """Read an HTML file and assert it exists."""
    assert path.exists(), f"{path} does not exist yet"
    return path.read_text(encoding="utf-8")


def test_F1a_frontend_has_chat_controls_and_calls_chat_endpoint() -> None:
    """F1-a: Customer page includes chat input, send button, transcript, and /chat fetch."""
    html = _load(CUSTOMER_HTML)
    assert "/chat" in html
    assert "chat-input" in html
    assert "chat-messages" in html
    assert "sendChat" in html


def test_F2a_frontend_has_new_chat_button_and_thread_reset() -> None:
    """F2-a: Customer page provides a New Chat control that resets thread_id."""
    html = _load(CUSTOMER_HTML)
    assert "New Chat" in html
    assert "newChat" in html
    assert "thread_id" in html


def test_U1a_customer_index_has_chat_only_no_staff_panel() -> None:
    """U1-a: Customer page contains chat only and hides staff/admin panel elements."""
    html = _load(CUSTOMER_HTML)
    assert "summary-grid" not in html
    assert "tickets-list" not in html
    assert "refunds-list" not in html
    assert "approval-card" not in html
    assert "Open Staff Panel" not in html
    assert "api-base" not in html


def test_U2a_staff_page_has_pending_approvals_and_admin_views() -> None:
    """U2-a: Staff page handles /pending, /approve, /tickets, /refunds, and /logs/summary."""
    html = _load(STAFF_HTML)
    assert "/pending" in html
    assert "/approve" in html
    assert "/tickets" in html
    assert "/refunds" in html
    assert "/logs/summary" in html
    assert "chat-input" not in html


def test_U5a_both_pages_disable_buttons_while_loading() -> None:
    """U5-a: Both customer and staff pages disable buttons while requests are in flight."""
    customer = _load(CUSTOMER_HTML)
    staff = _load(STAFF_HTML)
    assert "disabled = true" in customer
    assert "disabled = true" in staff


def test_F5a_frontend_contains_no_api_keys_or_llm_urls() -> None:
    """F5-a: Frontend pages never expose API keys or call external LLM endpoints."""
    for path in (CUSTOMER_HTML, STAFF_HTML):
        lower = _load(path).lower()
        assert "groq_api_key" not in lower
        assert "aiza" not in lower
        assert "api.groq.com" not in lower
        assert "generativelanguage.googleapis.com" not in lower
