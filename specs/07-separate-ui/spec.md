# Spec: Separate Customer Chat & Staff Panel + API Resilience

- Feature: 07 Separate Customer & Staff UI
- Status: Done

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's Customer Chat and Staff/Admin Panel should be separate pages so customers never see internal staff controls, tickets, or log counts, while staff can review and approve/reject pending refunds from any customer chat thread in a dedicated Staff Panel. Additionally, the backend API and UI must handle model or rate-limit errors gracefully without HTTP 500 crashes or duplicate concurrent clicks.

## 2. User stories
- As a customer, I want a clean chat-only page, so that I only see my conversation and a waiting notice when a refund is under staff review.
- As a support staff member, I want a dedicated staff/admin page that lists all pending refund approvals across customer threads, tickets, refunds, and log counts, so that I can approve or reject refunds independently of the customer's browser tab.
- As a support staff member, I want temporary model or rate-limit errors handled cleanly without crashing the server or allowing accidental double-clicks, so that the demo stays reliable.

## 2. Rules
- **U1:** The customer page displays only the Customer Chat interface (`New Chat` button, `thread_id` badge, transcript, message input, and a link/note when waiting for staff review) with no staff panel, tickets, refunds, or log summary.
- **U2:** The staff/admin page displays only the Staff Panel: pending refund approvals across all active threads, Log Summary counters, Tickets list, Refunds list, and a Refresh button.
- **U3:** `GET /pending` returns all threads currently paused for staff approval (each with `thread_id` and `pending` tool call details), and `POST /approve` clears the thread from pending once resolved (or updates it if another approval is needed).
- **U4:** `POST /chat` and `POST /approve` catch unexpected model/provider exceptions, log an `ERROR` event, and return a `200 OK` JSON response with `status="ok"` and a polite error message instead of HTTP 500.
- **U5:** Both pages disable action buttons (`Send`, `Approve`, `Reject`) while a request is in flight to prevent duplicate concurrent submissions.

## 4. Acceptance criteria
- **U1-a:** Given the customer page, when inspected, then it contains the chat controls (`/chat`, `newChat`) and does not contain the staff panel (`approval-card`, `summary-grid`, `tickets-list`, `refunds-list`).
- **U2-a:** Given the staff page, when inspected, then it contains pending approval controls (`/pending`, `/approve`), log summary (`/logs/summary`), tickets (`/tickets`), and refunds (`/refunds`), and no customer chat input.
- **U3-a:** Given a `POST /chat` call on `thread_id="web-p1"` that pauses on `issue_refund`, when `GET /pending` is called, then `"web-p1"` appears in the pending list; when `POST /approve` resolves it, `GET /pending` no longer lists `"web-p1"`.
- **U4-a:** Given a model that raises an exception during `POST /chat` or `POST /approve`, when called, then HTTP 200 is returned with `status="ok"`, a polite error reply, and an `error` event in the log.
- **U5-a:** Given the customer and staff pages, when inspected, then both disable submit/decision buttons while awaiting a fetch response.

## 5. Edge cases
- **Customer polls or waits after `approval_required`:** When `POST /chat` returns `approval_required`, the customer page can poll `GET /refunds` or show a clear status until staff act, or continue chatting once staff approve/reject.
- **Multiple threads waiting simultaneously:** `GET /pending` lists every paused thread independently keyed by `thread_id`.

## 6. Not included
- Authentication/login between customer and staff pages.
- WebSocket push notifications (simple polling/refresh is sufficient).

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should existing `GET /tickets`, `GET /refunds`, `GET /logs/summary`, `POST /chat`, and `POST /approve` contracts stay unchanged? | Yes, keep all existing endpoints backward-compatible and add `GET /pending`. |

## 8. Change log
- v1 (2026-12-19): first version
