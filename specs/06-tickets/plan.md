# Plan: Tickets, handover and staff desk

- Spec: specs/06-tickets/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Add SQLite persistence to `copilot/store.py` (`Store(db_path=None)`) so refunds and Phase 1 tickets survive restarts (`X3`, `R13`). Create `copilot/tickets.py` with `REASONS`, `STATUSES`, `MOVES`, `detect_handover`, `TicketDesk` (SQLite, issue-scoped deduplication per updated `T7`: `customer_id + order_id + reason + refund SKU`), `approve_refund_ticket`, and `reject_refund_ticket`. Wire `detect_handover`, triage (`X4`, `T6`), `T9` reply suffix, and `T12` log events into `copilot/customer_agent.py` and `copilot/api.py`, and add the `staff` CLI commands (`T11`) to `copilot/cli.py`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/tickets.py` | New | `REASONS`, `STATUSES`, `MOVES`, `detect_handover`, `TicketDesk`, `approve_refund_ticket`, `reject_refund_ticket` |
| `copilot/store.py` | Changed | Optional `db_path` parameter on `Store` to persist refunds (and Phase 1 tickets) in SQLite (`X3`) |
| `copilot/customer_agent.py` | Changed | Use `TicketDesk` + triage fallback (`X4`, `T6`) on ticket creation and keep `request_refund` split (`T8`) + `T12` logs |
| `copilot/api.py` | Changed | Run `detect_handover(message)` before agent in `POST /api/chat` (`T4`, `T5`, `T9`), create/reuse ticket via `TicketDesk`, and append `T9` suffix |
| `copilot/cli.py` | Changed | Add `staff` subcommands: `list`, `show`, `reply`, `status`, `approve`, `reject` (`T11`) |
| `tests/test_tickets.py` | New | Unit & integration tests for `X2`–`X4` and `T1`–`T13` (including `T7-b` and `T7-c`) |

## 3. Data
- **SQLite table `tickets`** (`db/quickbasket.db` or `:memory:`):
  - `ticket_id` (`TEXT PRIMARY KEY`, e.g. `T-0001`)
  - `customer_id` (`TEXT NOT NULL`)
  - `order_id` (`TEXT`)
  - `category` (`TEXT NOT NULL`)
  - `priority` (`TEXT NOT NULL`: `low`, `normal`, `high`, `urgent`)
  - `status` (`TEXT NOT NULL`: `open`, `in_progress`, `waiting_on_customer`, `resolved`, `closed`)
  - `reason` (`TEXT NOT NULL`)
  - `summary` (`TEXT NOT NULL`, 1–200 chars)
  - `chat_summary` (`TEXT NOT NULL`, masked PII, max 500 chars)
  - `created_at` (`TEXT NOT NULL`)
  - `updated_at` (`TEXT NOT NULL`)
  - `staff_reply` (`TEXT NOT NULL DEFAULT ''`)
  - `internal_note` (`TEXT NOT NULL DEFAULT ''`)
  - `refund_sku` (`TEXT`)
  - `refund_amount` (`INTEGER`)
  - `refund_reason` (`TEXT`)
- **SQLite table `refunds`** (in `Store` when `db_path` is provided):
  - `refund_id`, `order_id`, `sku`, `amount`, `reason`, `refunded_on`
- **Active issue dedupe key (`T7`)**:
  `(customer_id, order_id or None, reason, refund_sku if reason == "refund_review" else None)` where `status NOT IN ('resolved', 'closed')`.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `detect_handover(text)` | message | `"safety"`, `"legal"`, `"asked_for_human"`, or `None` | T4, T5 |
| `TicketDesk(db_path=":memory:")` | path | SQLite-backed ticket desk | T1, T2 |
| `desk.create(customer_id, reason, summary, category="other", priority=None, order_id=None, chat_summary="", refund=None)` | ticket fields | `{"ok": True, "ticket_id", "status", "existing": bool}` or `{"ok": False, "error"}` | T2, T4, T6, T7 |
| `desk.get(ticket_id)` | id | full ticket dict or `None` | T2 |
| `desk.for_customer(customer_id)` | customer id | list of `{ticket_id, status, summary, order_id, staff_reply}` | T10 |
| `desk.open_tickets()` | none | active tickets (`urgent` first, then oldest first) | T11 |
| `desk.set_status(ticket_id, status)` | id, status | `{"ok": True}` or `{"ok": False, "error"}` | T3 |
| `desk.reply(ticket_id, text)` | id, text | saves reply, sets status to `waiting_on_customer` | T11 |
| `desk.add_note(ticket_id, text)` | id, text | appends to `internal_note` | T7, T11 |
| `approve_refund_ticket(desk, store, ticket_id)` | desk, store, id | `{"ok": True, "refund_id", "amount"}` or `{"ok": False, "error"}` | T11, R14 |
| `reject_refund_ticket(desk, ticket_id, reason)` | desk, id, str | sets `staff_reply`, status `resolved` | T11 |
| `Store(data_dir="data", today=None, db_path=None)` | optional db path | persists refunds and Phase 1 tickets when `db_path` is set | X3, R13 |

## 5. Screens
- Terminal staff desk via `uv run python -m copilot.cli staff ...`:
  - `staff list`
  - `staff show T-0001`
  - `staff reply T-0001 "We are checking this"`
  - `staff status T-0001 in_progress`
  - `staff approve T-0001`
  - `staff reject T-0001 "Missing photo"`

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_X2_small_refund_paid_automatically` | X2-a | `tests/test_tickets.py` |
| `test_X3_store_and_desk_persist_across_restart` | X3-a, T1-a | `tests/test_tickets.py` |
| `test_X4_T6_triage_keeps_higher_priority_and_survives_failure` | X4-a, T6-a | `tests/test_tickets.py` |
| `test_T2_refund_ticket_stores_all_fields_and_masks_chat_summary` | T2-a | `tests/test_tickets.py` |
| `test_T3_status_transitions_and_closed_is_final` | T3-a | `tests/test_tickets.py` |
| `test_T4_T5_detect_handover_order_and_phrases` | T4-a, T5-a | `tests/test_tickets.py` |
| `test_T7_a_repeat_same_issue_reuses_ticket` | T7-a | `tests/test_tickets.py` |
| `test_T7_b_safety_report_not_buried_in_refund_ticket` | T7-b | `tests/test_tickets.py` |
| `test_T7_c_second_refund_sku_same_order_creates_new_ticket` | T7-c | `tests/test_tickets.py` |
| `test_T8_over_1000_becomes_ticket_and_ineligible_refused` | T8-a, T8-b | `tests/test_tickets.py` |
| `test_T9_chat_reply_appends_ticket_status_and_24h_note` | T9-a | `tests/test_tickets.py` |
| `test_T10_T13_customer_sees_only_own_public_fields` | T10-a, T13-a | `tests/test_tickets.py` |
| `test_T11_open_tickets_order_approve_rechecks_and_reject` | T11-a, T11-b, T11-c | `tests/test_tickets.py` |
| `test_T12_logs_include_ticket_and_refund_events` | T12-a | `tests/test_tickets.py` |

## 7. Risks
- **Burying safety report or second refund SKU on same order**: Addressed directly by updated `T7` issue key `(customer_id, order_id, reason, refund_sku)`.
- **Double refund after restart**: Addressed by `Store(db_path=...)` loading persisted refunds from SQLite on init and checking `R13` in `issue_refund` / `approve_refund_ticket`.
- **Triage failure losing a ticket**: Addressed by wrapping triage call in `try/except` and falling back to `REASONS[reason]` priority and `"other"` category.
