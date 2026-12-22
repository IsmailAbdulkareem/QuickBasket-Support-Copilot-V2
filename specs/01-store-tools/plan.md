# Plan: Store tools and privacy

- Spec: specs/01-store-tools/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build all privacy masking in `copilot/safety.py` and all order, product, refund, and ticket business rules in plain Python inside `copilot/store.py` (no AI, no global mutable state). Each `Store` instance loads read-only JSON data from `data/` and holds its own in-memory refunds and tickets lists. Follow tests-first development in `tests/test_store.py`, mapping one test per acceptance criterion.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/safety.py | new | `mask_pii(text)` for R5 labels (`[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]`) |
| copilot/store.py | new | `normalize_order_id(text)` and `Store` class implementing R1–R4, R6–R18 |
| tests/test_store.py | new | Unit tests for every acceptance criterion R1-a through R18-a |

## 3. Data
```python
# Instance state inside Store(data_dir="data", today=None)
self._orders: dict[str, dict]      # loaded from data/orders.json, keyed by order_id
self._products: dict[str, dict]    # loaded from data/products.json, keyed by sku
self._refunds: list[dict] = []     # {"refund_id": "RF-0001", "order_id": "QB-1001", "sku": "F-102", "reason": "damaged", "amount": 520}
self._tickets: list[dict] = []     # {"ticket_id": "T-0001", "summary": "...", "category": "refund", "priority": "high", "order_id": "QB-1001"}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `mask_pii(text)` | `text: str` | `str` with `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]` | R4, R5 |
| `normalize_order_id(text)` | `text: str` | `"QB-1001"` or `None` | R1 |
| `Store(data_dir="data", today=None)` | `data_dir`, `today` (`None` -> `store_today()`) | isolated `Store` instance | R11, R18 |
| `store.get_order(order_id)` | `order_id: str` | order dict (masked phone & note, line totals) or `None` | R1–R5 |
| `store.find_products(query)` | `query: str` | list of up to 5 product dicts | R6 |
| `store.check_refund(order_id, sku, reason)` | `order_id`, `sku`, `reason` | `{"eligible": bool, "amount": int, "message": str}` | R7–R13 |
| `store.issue_refund(order_id, sku, reason)` | `order_id`, `sku`, `reason` | `{"ok": True, "refund_id": "RF-0001", "amount": int}` or `{"ok": False, "error": str}` | R7–R14 |
| `store.create_ticket(summary, category, priority, order_id=None)` | ticket fields | `{"ok": True, "ticket_id": "T-0001"}` or `{"ok": False, "error": str}` | R15–R17 |
| `store.list_tickets()` | none | list of ticket dicts | R17, R18 |
| `store.list_refunds()` | none | list of refund dicts | R14, R18 |

## 5. Screens
None in Feature 1 (plain Python library only; terminal chat and CLI commands come in Feature 2).

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_R1a_normalize_order_id_valid_variants` | R1-a | tests/test_store.py |
| `test_R1b_normalize_order_id_invalid_returns_none` | R1-b | tests/test_store.py |
| `test_R2a_get_order_returns_full_details_and_line_totals` | R2-a | tests/test_store.py |
| `test_R2b_get_order_unknown_returns_none` | R2-b | tests/test_store.py |
| `test_R3a_get_order_masks_customer_phone` | R3-a | tests/test_store.py |
| `test_R4a_get_order_masks_phone_in_delivery_note` | R4-a | tests/test_store.py |
| `test_R4b_get_order_masks_email_in_delivery_note` | R4-b | tests/test_store.py |
| `test_R5a_mask_pii_replaces_sensitive_data_only` | R5-a | tests/test_store.py |
| `test_R6a_find_products_matches_name_and_sku_case_insensitive` | R6-a | tests/test_store.py |
| `test_R6b_find_products_caps_at_5_and_empty_returns_empty` | R6-b | tests/test_store.py |
| `test_R7a_refund_refused_for_non_delivered_orders` | R7-a | tests/test_store.py |
| `test_R8a_refund_matches_sku_case_insensitive` | R8-a | tests/test_store.py |
| `test_R8b_refund_refused_when_sku_not_in_order` | R8-b | tests/test_store.py |
| `test_R9a_refund_accepts_reason_case_spaces_and_hyphens` | R9-a | tests/test_store.py |
| `test_R9b_refund_refused_for_unknown_reason` | R9-b | tests/test_store.py |
| `test_R10a_refund_refused_for_changed_mind_on_fresh` | R10-a | tests/test_store.py |
| `test_R10b_refund_category_reason_matrix_electronics_and_household` | R10-b | tests/test_store.py |
| `test_R11a_fresh_refund_day_0_day_1_ok_day_2_too_late` | R11-a | tests/test_store.py |
| `test_R11b_non_fresh_refund_day_5_day_7_ok_day_8_too_late` | R11-b | tests/test_store.py |
| `test_R12a_refund_amount_is_line_total_excluding_delivery_fee` | R12-a | tests/test_store.py |
| `test_R13a_duplicate_refund_for_same_order_and_sku_refused` | R13-a | tests/test_store.py |
| `test_R14a_issue_refund_rechecks_rules_and_skips_no_ids_on_refusal` | R14-a | tests/test_store.py |
| `test_R15a_create_ticket_validates_summary_length_and_order_id` | R15-a | tests/test_store.py |
| `test_R16a_create_ticket_validates_category_and_priority` | R16-a | tests/test_store.py |
| `test_R17a_create_ticket_assigns_sequential_ids` | R17-a | tests/test_store.py |
| `test_R18a_separate_stores_keep_isolated_tickets_and_refunds` | R18-a | tests/test_store.py |

## 7. Risks
- **PII regex order in `mask_pii`:** A 16-digit `[CARD]` or `+92 3XX XXXXXXX` `[PHONE]` pattern could partially match another rule if applied in the wrong order (e.g., matching phone digits inside a CNIC or card). Test all 4 patterns together in `test_R5a` and keep order IDs (`QB-1001`) and prices untouched.
- **Mutating loaded order dicts:** Returning references to internal `self._orders` dicts could let callers mutate stored data. Always return fresh copies in `get_order`, `list_tickets`, and `list_refunds`.
- **Day-count off-by-one:** Delivery day must be day 0 (`(today - delivered_on).days`). Verify day 0, 1, 2 for `fresh` and day 5, 7, 8 for non-fresh in `test_R11a` and `test_R11b`.
