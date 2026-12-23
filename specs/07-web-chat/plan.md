# Plan: Customer web chat

- Spec: specs/07-web-chat/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Reuse the existing `frontend/` folder with its two pages instead of creating a new `web/` folder:
- `frontend/index.html` is the **customer** page (Phase 2 `W1`–`W8`, including refined `W2`).
- `frontend/staff.html` is the **staff** page (kept separate from the customer view; no chat input, no API keys).

FastAPI serves `frontend/` at `/` (`index.html`) and `/staff.html` via `StaticFiles` mounted after all API routes. Customer requests call only relative `/api/*` endpoints with zero secrets in any frontend file. Chat requests use `AbortController` with a strict 30-second timeout (`W2-c`), disable Send + show `"typing…"` while pending (`W2-a`), keep failed/timed-out messages marked `"Not answered"` with a single-click `"Try again"` button that reuses the same bubble (`W2-b`, `W2-d`), and never auto-retry.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `frontend/index.html` | Changed | Customer page: login, chat, 30s timeout + `"typing…"` + `"Not answered"` + `"Try again"`, sources, ticket badge, `"My tickets"`, `"Talk to a person"`, `"New Chat"`, `"Log out"`, mobile 375px layout (`W1`–`W8`) |
| `frontend/staff.html` | Changed | Existing staff panel kept separate from customer UI (`/pending`, `/approve`, `/tickets`, `/refunds`, `/logs/summary`, same-origin API base, ticket reply/resolve/approve/reject controls, no keys, buttons disabled while loading) |
| `copilot/api.py` | Changed | Mount `frontend/` static files at `/` (after all API routes); merge `TicketDesk` open tickets into `GET /tickets`; add `POST /tickets/{ticket_id}/reply`, `/status`, `/approve`, `/reject` |
| `copilot/customer_agent.py` | Changed | Instruct assistant to call `search_help` fresh on help questions and distinguish tool errors from `"not found"` (`W5-c`) |
| `tests/test_web_chat.py` | New | Automated checks that `frontend/` is served by FastAPI, contains zero secrets, and includes all `W1`–`W8` controls (while keeping all existing `tests/test_frontend.py` tests passing) |

## 3. Data
- In-memory customer state in `frontend/index.html` (plus `sessionStorage` for token, customer profile, and `thread_id`/`chatId` so refresh keeps context until `"Log out"`):
  - `token`, `customerId`, `customerName`, `thread_id`
  - `messages`: `[{id, role: "user"|"assistant", text, sources: [], ticket: null, failed: false}]`
- Backend endpoints called by `frontend/index.html` (relative `/api/*` only):
  - `POST /api/login`
  - `POST /api/logout`
  - `POST /api/chat` (30s `AbortController` timeout)
  - `GET /api/tickets`
  - `GET /api/chats` (list authenticated customer's own chats, newest first)
  - `GET /api/chats/{chat_id}` (load all messages for that customer's chat; 404/empty for another customer's chat)
- Persistent SQLite table `chat_messages` (in `DB_PATH`, created by `copilot/api.py`):
  - `id`, `customer_id`, `chat_id`, `role` (`user`/`assistant`/`staff`), `text`, `sources_json`, `ticket_json`, `created_at`
- Live staff takeover routing (`W6-b/c/d`):
  - In `POST /api/chat`, if the customer has an active `asked_for_human` ticket with status `in_progress` or `waiting_on_customer` (staff has engaged), skip the AI model (unless `detect_handover` detects `safety` or `legal`, which still creates a separate ticket per `T7-b`), save the customer message into `chat_messages` with `ticket_json` pointing at that ticket and append it to the ticket thread (visible in `GET /tickets`), and return a polite `"Sent to our team"` reply.
  - When staff call `POST /tickets/{ticket_id}/reply`, save the staff message into `chat_messages` (`role="staff"`) so both customer (`GET /api/chats/{chat_id}`, `pollStaffReplies`) and staff (`GET /tickets` -> `messages`) see the complete ordered thread!
  - When staff mark the ticket `resolved`, takeover ends automatically and the next message goes to the AI again.

- Staff endpoints called by `frontend/staff.html`:
  - `GET /tickets` (Phase 1 store + active Phase 2 `TicketDesk` tickets)
  - `POST /tickets/{ticket_id}/reply`, `POST /tickets/{ticket_id}/status`, `POST /tickets/{ticket_id}/approve`, `POST /tickets/{ticket_id}/reject`

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `sendChat(retryMsg)` | optional failed message obj | disables Send, shows `"typing…"`, sends `POST /api/chat` with 30s timeout, marks `"Not answered"` + `"Try again"` on failure/timeout | W2, W2-a/b/c/d, W3, W4, W6 |
| `pollStaffReplies()` | none | polls `GET /api/tickets` every 5s and displays new/updated `staff_reply` bubbles directly in chat | W5-b |
| `loadMyTickets()` | none | fetches `GET /api/tickets` and renders public ticket cards in `#my-tickets-view` | W5 |
| `sendTicketReply(ticketId, container)` | id, DOM node | calls `POST /tickets/{ticket_id}/reply`, appends staff reply to ticket thread, and refreshes staff panel | W5-b, W6-c |
| `setTicketStatus(ticketId, status, container)` | id, status, DOM node | calls `POST /tickets/{ticket_id}/status` | W5-b |
| `handleRefundTicket(ticketId, action, container)` | id, approve/reject, DOM node | calls `POST /tickets/{ticket_id}/approve` or `/reject` | W5-b |
| `newChat()` | none | resets `thread_id` and clears messages (previous chats stay saved in `"Chats"`) | W7, W7-c |
| `loadChatList()` | none | fetches `GET /api/chats` and renders customer's previous chats | W7-c, W7-d |
| `openChat(chatId)` | string | fetches `GET /api/chats/{chat_id}` and restores messages, sources, and ticket badges | W7-b, W7-c |
| `logout()` | none | calls `POST /api/logout`, clears session, shows login | W7, W7-d |

## 5. Screens
1. **Customer Login (`frontend/index.html`, `W1`)**: Customer ID (`C-101`), last 4 phone digits (`4567`), Sign in button, inline error message.
2. **Customer Chat (`frontend/index.html`, `W2`–`W4`, `W6`, `W7`)**: Header (`QuickBasket Support`, customer name, `My tickets`, `Talk to a person`, `New Chat`, `Log out`), scrollable `#chat-messages` with `"typing…"`, help sources under assistant replies, ticket badge (`T-0001 · open`), `"Not answered"` + `"Try again"` button on failed/timed-out user messages, `#chat-input` + Send button.
3. **My Tickets (`frontend/index.html`, `W5`)**: Ticket cards showing ID, status, order ID (if any), summary, and staff reply, with a Back to chat button.
4. **Staff Panel (`frontend/staff.html`)**: Separate staff page served at `/staff.html`, keeping Phase 1 approvals, log summary, tickets, and refunds views.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_W8_frontend_served_and_no_secrets` | W8-a | `tests/test_web_chat.py` |
| `test_W1_W7_customer_page_contains_required_controls` | W1–W7 (incl. W2-b/c/d) | `tests/test_web_chat.py` |
| Existing Phase 1 UI tests (`F1`, `F2`, `U1`, `U2`, `U5`, `F5`) | Backward compatibility | `tests/test_frontend.py` |
| Manual browser checklist | W1–W8 in browser | `specs/07-web-chat/tasks.md` |

## 7. Risks
- **Breaking Phase 1 `tests/test_frontend.py` assertions**: Avoided by keeping `chat-input`, `chat-messages`, `sendChat`, `New Chat`, `newChat`, `thread_id`, `disabled = true` in `frontend/index.html`, and avoiding forbidden staff IDs (`tickets-list`, `summary-grid`, `refunds-list`, `approval-card`, `Open Staff Panel`, `api-base`).
- **Duplicate user bubbles on `"Try again"`**: Avoided by passing `retryMsg` into `sendChat(retryMsg)` and updating it in place (`W2-d`).
- **Stuck `"typing…"` indicator when backend hangs**: Avoided by `AbortController` + `setTimeout(..., 30000)` cleared in `finally` (`W2-c`).
- **API routes shadowed by static mount**: Avoided by mounting `StaticFiles(directory="frontend", html=True)` after all `/api/*` and Phase 1 routes in `copilot/api.py`.
