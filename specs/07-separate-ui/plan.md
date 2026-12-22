# Plan: Separate Customer Chat & Staff Panel + API Resilience

- Spec: specs/07-separate-ui/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Update `copilot/api.py` to track per-app pending approval interrupts keyed by `thread_id`, expose `GET /pending`, and wrap `POST /chat` and `POST /approve` in `try/except` blocks that log `ERROR` events and return polite `200 OK` JSON replies on provider failures. Split `frontend/index.html` into a Customer Chat-only page and create `frontend/staff.html` for the Staff/Admin Panel (displaying pending approvals from `GET /pending`, Log Summary, Tickets, and Refunds). Update `tests/test_api.py` and `tests/test_frontend.py` tests first.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/api.py | changed | Add `GET /pending`, per-app `pending_by_thread` dict, and graceful `try/except` in `/chat` and `/approve` |
| frontend/index.html | changed | Customer Chat-only UI with in-flight button disabling and link to `staff.html` |
| frontend/staff.html | new | Dedicated Staff/Admin Panel showing pending approvals, log summary, tickets, and refunds |
| tests/test_api.py | changed | Add `test_U3a` (`GET /pending`) and `test_U4a` (graceful API error handling) |
| tests/test_frontend.py | changed | Update UI tests for separate `index.html` and `staff.html` (`U1-a`, `U2-a`, `U5-a`) |

## 3. Data
```python
# Inside create_app():
pending_by_thread: dict[str, list[dict[str, Any]]] = {}

# GET /pending response:
[{"thread_id": "web-p1", "pending": [{"name": "issue_refund", "args": {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}}]}]
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `get_pending()` | none | list of `{"thread_id": str, "pending": list[dict]}` | U3 |
| `post_chat(req)` / `post_approve(req)` | `ChatRequest` / `ApproveRequest` | `200 OK` JSON; updates `pending_by_thread`; catches exceptions | U3, U4 |
| `frontend/index.html` | customer message | Customer Chat only, disables `Send` in flight | U1, U5 |
| `frontend/staff.html` | staff decision + reason | Staff Panel only, polls/refreshes `/pending`, `/tickets`, `/refunds`, `/logs/summary`, disables buttons in flight | U2, U5 |

## 5. Screens
- **`frontend/index.html` (Customer Chat):** Single centered chat card with `New Chat`, transcript, and `Send` form.
- **`frontend/staff.html` (Staff/Admin Panel):** Pending Refund Approvals list (each with reason input + Approve/Reject), Log Summary grid, Tickets list, and Refunds list.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_U3a_get_pending_tracks_and_clears_paused_threads` | U3-a | tests/test_api.py |
| `test_U4a_api_handles_model_error_gracefully` | U4-a | tests/test_api.py |
| `test_U1a_customer_index_has_chat_only_no_staff_panel` | U1-a | tests/test_frontend.py |
| `test_U2a_staff_page_has_pending_approvals_and_admin_views` | U2-a | tests/test_frontend.py |
| `test_U5a_both_pages_disable_buttons_while_loading` | U5-a | tests/test_frontend.py |

## 7. Risks
- **No global state:** `pending_by_thread` lives inside `create_app()` closure so separate test clients stay isolated.
