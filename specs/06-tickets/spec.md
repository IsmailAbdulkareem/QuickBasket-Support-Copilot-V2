# Spec: Tickets, handover and staff desk

- Feature: 06 Tickets, handover and staff desk
- Status: Checked

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket needs persistent support tickets and refunds that survive backend restarts, automatic small refunds (Rs 1,000 or less) for customers, automatic escalation/handover with triage when a human is needed, and a terminal staff desk where staff can review, reply to, update, and approve or reject refund tickets.

## 2. User stories
- As a QuickBasket customer, I want small eligible refunds (Rs 1,000 or less) paid automatically and larger eligible refunds (over Rs 1,000) turned into a staff review ticket, so that I get fast help without waiting for small claims.
- As a QuickBasket customer, I want to be handed over to staff when I ask for a person, report a safety/legal issue, or hit a missing answer or error, and receive a ticket number and status, so that I know my issue is tracked.
- As a QuickBasket customer, I want to see my own tickets and staff replies without seeing internal notes or anyone else's tickets, so that my privacy is protected.
- As a QuickBasket staff member, I want to list open tickets (urgent first, then oldest first), inspect details, reply, update statuses, and approve or reject refund tickets from the terminal, so that I can resolve customer issues safely.

## 3. Rules
- X2: In the customer assistant, no staff member waits inside the chat. Small eligible refunds (Rs 1,000 or less) are paid automatically; larger eligible refunds become a refund ticket for staff approval.
- X3: Tickets and refunds are saved in a database file so they survive restarts. Each item line can still be refunded only once after a restart.
- X4: Every new customer ticket is automatically triaged (category, priority, language, order ID, summary, needs a human).
- T1: Tickets and refunds are saved in the configured database file.
- T2: Each ticket stores: ticket number (`T-0001`), customer ID, optional order ID, category, priority, status, reason, summary (1 to 200 characters), chat summary with personal data hidden (at most 500 characters), created and updated timestamps, staff reply, and internal note. A refund ticket also stores the SKU, amount, and refund reason.
- T3: Allowed status transitions are:
  - `open` -> `in_progress`, `waiting_on_customer`, `resolved`
  - `in_progress` -> `waiting_on_customer`, `resolved`
  - `waiting_on_customer` -> `in_progress`, `resolved`
  - `resolved` -> `closed`, `in_progress`
  - `closed` -> nothing (final)
- T4: A ticket is created with a reason and base priority when: `not_found` (`normal`), `asked_for_human` (`normal`), `refund_review` (`high`), `safety` (`urgent`), `legal` (`high`), `chat_flagged` (`high`), or `tool_error` (`normal`).
- T5: Asking for a person means the message contains any of: `human`, `real person`, `talk to someone`, `talk to a person`, `customer care`, `manager`, `agent se baat`, `insaan se baat`, `kisi se baat`, `banday se baat` (case-insensitive, ignoring extra spaces).
- T6: Every new ticket is triaged, and the higher priority between T4 and triage is kept. If triage fails, the ticket still gets created using the reason's defaults.
- T7: A customer has at most one active ticket per issue. An issue is the same customer, order (if any) and reason, plus the same SKU for refund tickets. Active means any status except `resolved` or `closed`. A repeat handover for the same issue adds a note to the active ticket and returns the same ticket number. A different issue always creates a new ticket, even on the same order.
- T8: Requesting a refund checks all refund rules on the customer's own order: if ineligible, it is refused with the reason and nothing is created; if eligible and Rs 1,000 or less, it is paid immediately with a refund number; if eligible and over Rs 1,000, nothing is paid and a high-priority `refund_review` ticket is created.
- T9: When a ticket is created or updated via handover, the customer's reply ends with the ticket number, its status, and `"Our team replies within 24 hours."`.
- T10: Customers can view only their own tickets with only ticket number, status, summary, order ID, and staff reply—never internal notes and never other customers' tickets.
- T11: Staff can, from the terminal: list open tickets (urgent first, then oldest first), view one ticket with all fields, reply to a ticket (setting status to `waiting_on_customer`), change a ticket's status per T3, and approve or reject (with a reason) a refund ticket. Approving re-checks every refund rule before paying; if no longer eligible, nothing is paid and the reason is shown.
- T12: Log events are recorded for `ticket_created`, `ticket_updated`, `escalated` (with reason), `refund_paid`, and `refund_ticket`.
- T13: Customers can never approve refunds or change a ticket's status.

## 4. Acceptance criteria
- X2-a: Given `C-101` asks for a refund on `F-102` (milk, Rs 520) in delivered order `QB-1001` on day 1, when `request_refund` runs, then it pays `RF-0001` for Rs 520 immediately without pausing for staff approval.
- X3-a: Given `RF-0001` is paid for `QB-1001` item `F-102` and a ticket `T-0001` is saved to the database file, when a new store and ticket desk load from that same database file, then `T-0001` is still present and a second refund for `QB-1001` `F-102` is refused as already refunded.
- X4-a: Given `C-103` sends `"The kettle gave a shock and smoke came out"`, when a ticket is created, then triage runs and the ticket priority is `urgent`.
- T1-a: Given a database file path, when tickets and refunds are created, then they persist in that database file across restarts.
- T2-a: Given a refund ticket is created for `QB-1003` SKU `E-401` (Rs 6,500), when its details are retrieved, then it includes `T-0001`, `C-103`, `QB-1003`, category, priority, `open`, `refund_review`, summary (1–200 chars), masked chat summary (at most 500 chars), created/updated times, staff reply, internal note, SKU `E-401`, amount `6500`, and refund reason.
- T3-a: Given ticket `T-0001` is `open`, when staff change it to `resolved` and then `closed`, both succeed; when anyone tries to change `closed` to `open`, it is refused with an error.
- T4-a: Given `C-103` sends `"I will go to consumer court and post on social media"`, when handover detection runs, then reason is `legal` with priority `high`.
- T5-a: Given `C-103` sends `"I want to talk to a   Real Person"`, when handover detection runs, then reason is `asked_for_human` with priority `normal`.
- T6-a: Given triage suggests `normal` priority for a `refund_review` ticket (base `high`), when the ticket is created, then the higher priority `high` is kept; if triage fails, the ticket is still created with `high`.
- T7-a: Given `C-103` says `"I want to talk to a real person"` twice in a row (no order), when the second message runs, then no second ticket is created, a note is added to `T-0001`, and `T-0001` is returned with existing flag true.
- T7-b: Given `C-103` has an active `refund_review` ticket `T-0001` for `QB-1003`, when she reports that the kettle in that order gave a shock, then a separate ticket `T-0002` is created with reason `safety` and priority `urgent`, and `T-0001` is unchanged.
- T7-c: Given a customer has an active refund ticket for one item, when they request a refund for a different eligible item over Rs 1,000 in the same order, then a second refund ticket is created with its own SKU and amount.
- T8-a: Given `C-103` requests a refund for `E-401` (kettle, Rs 6,500) in `QB-1003` (delivered day 7), when `request_refund` runs, then no refund is paid and a `high` priority `refund_review` ticket is created.
- T8-b: Given `C-104` requests a refund for `H-301` in `QB-1004` (delivered day 8, outside 7-day limit), when `request_refund` runs, then it is refused with the reason and nothing is paid or created.
- T9-a: Given a handover ticket `T-0001` (`open`) is created during chat, when the chat response is returned, then the reply ends with `T-0001`, `open`, and `"Our team replies within 24 hours."`.
- T10-a: Given `T-0001` for `C-103` has an internal note `"Check CCTV"` and staff reply `"Approved shortly"`, when `C-103` lists her tickets, then she sees `ticket_id`, `status`, `summary`, `order_id`, and `staff_reply`, and never `internal_note` or `C-101`'s tickets.
- T11-a: Given open tickets with `urgent`, `high`, and `normal` priorities, when staff list open tickets, then `urgent` appears first, then `high`, then `normal`, with oldest first within the same priority.
- T11-b: Given refund ticket `T-0001` for `QB-1003` `E-401` (Rs 6,500) is `open`, when staff approve it while still eligible, then Rs 6,500 is paid and `T-0001` becomes `resolved`; if `E-401` was already refunded or is now ineligible, nothing is paid and an error reason is returned.
- T11-c: Given refund ticket `T-0002` is `open`, when staff reject it with `"Missing photo"`, then nothing is paid, `staff_reply` is `"Missing photo"`, and status becomes `resolved`.
- T12-a: Given handover, ticket creation, status update, auto-refund, and refund-ticket creation occur, when logs are read, then `escalated`, `ticket_created`, `ticket_updated`, `refund_paid`, and `refund_ticket` events are present.
- T13-a: Given a logged-in customer, when inspecting customer tools and API routes, then there is no tool or customer endpoint to approve refunds or change ticket statuses.

## 5. Edge cases
- Triage raises an exception or returns invalid output: ticket creation still succeeds using the reason's base priority and `"other"` category.
- Two different customers report the same reason without an order: each customer gets their own separate open ticket.
- Staff reply on a `closed` ticket or invalid status transition: refused cleanly without corrupting state.
- `detect_handover` priority order when a message has multiple triggers (e.g., safety + asked_for_human): checked in order `safety`, then `legal`, then `asked_for_human`.

## 6. Not included
- Web frontend UI for customer chat and staff view (Feature 7).
- Rate limiting, login lockout, and Phase 2 evals (Feature 8).

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| What if a message matches both safety and asked_for_human? | Check `safety` first, then `legal`, then `asked_for_human`. |
| What if a ticket is already closed and staff try to reopen it? | `closed` is final; refuse any transition out of `closed`. |

## 8. Change log
- v1 (2026-12-23): first version
- v2 (2026-12-23): refined T7 to deduplicate by issue (customer + order + reason + refund SKU) so safety reports and second refund items on the same order are never buried; added T7-b and T7-c.
