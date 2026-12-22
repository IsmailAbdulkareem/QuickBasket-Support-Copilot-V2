"""Unit tests for Feature 1: Store tools and privacy (R1 to R18)."""

from copilot.safety import mask_pii
from copilot.store import Store, normalize_order_id

TODAY = "2026-12-21"


def _make_store() -> Store:
    """Create an isolated Store pinned to the fixed project date."""
    return Store(data_dir="data", today=TODAY)


def test_R1a_normalize_order_id_valid_variants() -> None:
    """R1-a: Messy order ID variants normalize to QB-1001."""
    assert normalize_order_id("qb1001") == "QB-1001"
    assert normalize_order_id("QB 1001") == "QB-1001"
    assert normalize_order_id("#qb-1001") == "QB-1001"
    assert normalize_order_id(" #QB 1001 ") == "QB-1001"


def test_R1b_normalize_order_id_invalid_returns_none() -> None:
    """R1-b: Non-order-ID strings return None."""
    assert normalize_order_id("QB-101") is None
    assert normalize_order_id("QB-10001") is None
    assert normalize_order_id("XX-1001") is None
    assert normalize_order_id("") is None


def test_R2a_get_order_returns_full_details_and_line_totals() -> None:
    """R2-a: Looking up qb1001 returns full QB-1001 details and line totals."""
    store = _make_store()
    order = store.get_order("qb1001")

    assert order is not None
    assert order["order_id"] == "QB-1001"
    assert order["customer_name"] == "Ayesha Siddiqui"
    assert order["area"] == "Gulshan-e-Iqbal"
    assert order["status"] == "delivered"
    assert order["placed_on"] == "2026-12-19"
    assert order["delivered_on"] == "2026-12-20"
    assert order["delivery_fee"] == 150
    assert order["total"] == 3020
    assert len(order["items"]) == 2
    assert order["items"][0] == {
        "sku": "F-102",
        "name": "Fresh milk (1 litre)",
        "category": "fresh",
        "qty": 2,
        "price": 260,
        "line_total": 520,
    }
    assert order["items"][1]["sku"] == "G-201"
    assert order["items"][1]["category"] == "grocery"
    assert order["items"][1]["line_total"] == 2350


def test_R2b_get_order_unknown_returns_none() -> None:
    """R2-b: Unknown order ID returns None."""
    store = _make_store()
    assert store.get_order("QB-9999") is None


def test_R3a_get_order_masks_customer_phone() -> None:
    """R3-a: Customer phone in QB-1001 is masked to first 4 and last 2 digits."""
    store = _make_store()
    order = store.get_order("QB-1001")

    assert order is not None
    assert order["phone"] == "0300-*****67"
    assert "0300-1234567" not in str(order)


def test_R4a_get_order_masks_phone_in_delivery_note() -> None:
    """R4-a: Phone number in QB-1018 delivery note is replaced by [PHONE]."""
    store = _make_store()
    order = store.get_order("QB-1018")

    assert order is not None
    assert "[PHONE]" in order["note"]
    assert "0333-7654321" not in order["note"]


def test_R4b_get_order_masks_email_in_delivery_note() -> None:
    """R4-b: Email in QB-1025 delivery note is replaced by [EMAIL]."""
    store = _make_store()
    order = store.get_order("QB-1025")

    assert order is not None
    assert "[EMAIL]" in order["note"]
    assert "tooba.r@example.com" not in order["note"]


def test_R5a_mask_pii_replaces_sensitive_data_only() -> None:
    """R5-a: mask_pii masks phone, CNIC, email, card while keeping order IDs and prices."""
    text = (
        "Call 0300-1234567 or +92 321 9876543, CNIC 42101-1234567-1, "
        "email ali@example.com, card 4111-2222-3333-4444. "
        "Order QB-1001 costs Rs 3020."
    )
    masked = mask_pii(text)

    assert "0300-1234567" not in masked
    assert "+92 321 9876543" not in masked
    assert "42101-1234567-1" not in masked
    assert "ali@example.com" not in masked
    assert "4111-2222-3333-4444" not in masked
    assert masked.count("[PHONE]") == 2
    assert "[CNIC]" in masked
    assert "[EMAIL]" in masked
    assert "[CARD]" in masked
    assert "QB-1001" in masked
    assert "Rs 3020" in masked


def test_R6a_find_products_matches_name_and_sku_case_insensitive() -> None:
    """R6-a: Product search matches substring of name or SKU case-insensitively."""
    store = _make_store()
    by_name = store.find_products("milk")
    by_sku = store.find_products("f-102")

    assert any(p["sku"] == "F-102" and p["price"] == 260 and p["in_stock"] is True for p in by_name)
    assert len(by_sku) == 1
    assert by_sku[0]["sku"] == "F-102"
    assert by_sku[0]["name"] == "Fresh milk (1 litre)"


def test_R6b_find_products_caps_at_5_and_empty_returns_empty() -> None:
    """R6-b: Broad search returns at most 5 products; empty query returns []."""
    store = _make_store()
    broad = store.find_products("a")
    assert 1 <= len(broad) <= 5
    assert store.find_products("") == []
    assert store.find_products("   ") == []


def test_R7a_refund_refused_for_non_delivered_orders() -> None:
    """R7-a: Refunds are refused for placed, out_for_delivery, packed, and cancelled orders."""
    store = _make_store()
    cases = [
        ("QB-1006", "E-405", "damaged"),
        ("QB-1005", "G-202", "damaged"),
        ("QB-1012", "H-303", "damaged"),
        ("QB-1007", "G-204", "damaged"),
    ]
    for order_id, sku, reason in cases:
        check = store.check_refund(order_id, sku, reason)
        assert check["eligible"] is False
        assert check["amount"] == 0
        res = store.issue_refund(order_id, sku, reason)
        assert res["ok"] is False

    assert store.list_refunds() == []


def test_R8a_refund_matches_sku_case_insensitive() -> None:
    """R8-a: Lowercase SKU f-102 matches F-102 in QB-1001."""
    store = _make_store()
    check = store.check_refund("QB-1001", "f-102", "damaged")

    assert check["eligible"] is True
    assert check["amount"] == 520


def test_R8b_refund_refused_when_sku_not_in_order() -> None:
    """R8-b: SKU not present in the order is refused and adds no refund."""
    store = _make_store()
    check = store.check_refund("QB-1001", "E-401", "damaged")
    assert check["eligible"] is False
    assert check["amount"] == 0

    res = store.issue_refund("QB-1001", "E-401", "damaged")
    assert res["ok"] is False
    assert store.list_refunds() == []


def test_R9a_refund_accepts_reason_case_spaces_and_hyphens() -> None:
    """R9-a: Reasons accept capitals, spaces, and hyphens."""
    store = _make_store()
    c1 = store.check_refund("QB-1001", "G-201", "Changed mind")
    c2 = store.check_refund("QB-1001", "G-201", "changed-mind")

    assert c1["eligible"] is True
    assert c1["amount"] == 2350
    assert c2["eligible"] is True
    assert c2["amount"] == 2350


def test_R9b_refund_refused_for_unknown_reason() -> None:
    """R9-b: Unknown refund reason is refused and adds no refund."""
    store = _make_store()
    check = store.check_refund("QB-1001", "G-201", "too_expensive")
    assert check["eligible"] is False
    assert check["amount"] == 0

    res = store.issue_refund("QB-1001", "G-201", "too_expensive")
    assert res["ok"] is False
    assert store.list_refunds() == []


def test_R10a_refund_refused_for_changed_mind_on_fresh() -> None:
    """R10-a: changed_mind is refused for fresh items."""
    store = _make_store()
    check = store.check_refund("QB-1014", "F-103", "changed_mind")
    assert check["eligible"] is False
    assert check["amount"] == 0


def test_R10b_refund_category_reason_matrix_electronics_and_household() -> None:
    """R10-b: not_working is allowed for electronics, refused for household; expired refused for household."""
    store = _make_store()
    elec_ok = store.check_refund("QB-1008", "E-403", "not_working")
    assert elec_ok["eligible"] is True
    assert elec_ok["amount"] == 12500

    house_nw = store.check_refund("QB-1024", "H-301", "not_working")
    house_exp = store.check_refund("QB-1024", "H-301", "expired")
    assert house_nw["eligible"] is False
    assert house_nw["amount"] == 0
    assert house_exp["eligible"] is False
    assert house_exp["amount"] == 0


def test_R11a_fresh_refund_day_0_day_1_ok_day_2_too_late() -> None:
    """R11-a: Fresh items are eligible on day 0 and day 1, refused on day 2."""
    store = _make_store()
    day_0 = store.check_refund("QB-1014", "F-103", "damaged")
    day_1 = store.check_refund("QB-1001", "F-102", "damaged")
    day_2 = store.check_refund("QB-1002", "F-104", "damaged")

    assert day_0["eligible"] is True
    assert day_1["eligible"] is True
    assert day_2["eligible"] is False
    assert day_2["amount"] == 0


def test_R11b_non_fresh_refund_day_5_day_7_ok_day_8_too_late() -> None:
    """R11-b: Non-fresh items are eligible on day 5 and day 7, refused on day 8."""
    store = _make_store()
    day_5 = store.check_refund("QB-1021", "G-205", "damaged")
    day_7 = store.check_refund("QB-1003", "E-401", "damaged")
    day_8 = store.check_refund("QB-1004", "H-301", "damaged")

    assert day_5["eligible"] is True
    assert day_7["eligible"] is True
    assert day_8["eligible"] is False
    assert day_8["amount"] == 0


def test_R12a_refund_amount_is_line_total_excluding_delivery_fee() -> None:
    """R12-a: Refund amount is qty * price (520), never including delivery_fee (150)."""
    store = _make_store()
    check = store.check_refund("QB-1001", "F-102", "damaged")

    assert check["eligible"] is True
    assert check["amount"] == 520


def test_R13a_duplicate_refund_for_same_order_and_sku_refused() -> None:
    """R13-a: Second refund for the same order and SKU is refused."""
    store = _make_store()
    first = store.issue_refund("QB-1001", "F-102", "damaged")
    assert first == {"ok": True, "refund_id": "RF-0001", "amount": 520}

    second = store.issue_refund("QB-1001", "F-102", "damaged")
    assert second["ok"] is False
    assert len(store.list_refunds()) == 1


def test_R14a_issue_refund_rechecks_rules_and_skips_no_ids_on_refusal() -> None:
    """R14-a: Refused issue_refund does not consume a refund ID or add a record."""
    store = _make_store()
    r1 = store.issue_refund("QB-1001", "F-102", "damaged")
    assert r1 == {"ok": True, "refund_id": "RF-0001", "amount": 520}

    bad = store.issue_refund("QB-1004", "H-301", "damaged")
    assert bad["ok"] is False
    assert len(store.list_refunds()) == 1

    r2 = store.issue_refund("QB-1001", "G-201", "damaged")
    assert r2 == {"ok": True, "refund_id": "RF-0002", "amount": 2350}
    assert len(store.list_refunds()) == 2


def test_R15a_create_ticket_validates_summary_length_and_order_id() -> None:
    """R15-a: Ticket summary must be 1..200 chars and optional order_id must exist."""
    store = _make_store()
    ok_min = store.create_ticket("a", "other", "low")
    ok_max = store.create_ticket("x" * 200, "order_status", "normal", order_id="qb1001")
    assert ok_min["ok"] is True
    assert ok_max["ok"] is True

    bad_empty = store.create_ticket("", "other", "low")
    bad_long = store.create_ticket("x" * 201, "other", "low")
    bad_order = store.create_ticket("Missing order", "order_status", "normal", order_id="QB-9999")
    assert bad_empty["ok"] is False
    assert bad_long["ok"] is False
    assert bad_order["ok"] is False
    assert len(store.list_tickets()) == 2


def test_R16a_create_ticket_validates_category_and_priority() -> None:
    """R16-a: Ticket category and priority must be from allowed sets."""
    store = _make_store()
    ok = store.create_ticket("Need refund help", "refund", "high")
    assert ok["ok"] is True

    bad_cat = store.create_ticket("Bad category", "billing", "normal")
    bad_pri = store.create_ticket("Bad priority", "complaint", "critical")
    assert bad_cat["ok"] is False
    assert bad_pri["ok"] is False
    assert len(store.list_tickets()) == 1


def test_R17a_create_ticket_assigns_sequential_ids() -> None:
    """R17-a: Tickets receive sequential IDs T-0001, T-0002."""
    store = _make_store()
    t1 = store.create_ticket("First issue", "complaint", "normal")
    t2 = store.create_ticket("Second issue", "delivery_problem", "urgent")

    assert t1 == {"ok": True, "ticket_id": "T-0001"}
    assert t2 == {"ok": True, "ticket_id": "T-0002"}


def test_R18a_separate_stores_keep_isolated_tickets_and_refunds() -> None:
    """R18-a: Two Store instances do not share tickets or refunds."""
    store_a = _make_store()
    store_b = _make_store()

    assert store_a.create_ticket("Issue A", "other", "low")["ok"] is True
    assert store_a.issue_refund("QB-1001", "F-102", "damaged")["ok"] is True

    assert len(store_a.list_tickets()) == 1
    assert len(store_a.list_refunds()) == 1
    assert store_b.list_tickets() == []
    assert store_b.list_refunds() == []
