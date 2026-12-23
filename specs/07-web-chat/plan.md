# Plan: Customer web chat

- Spec: specs/07-web-chat/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build a zero-dependency, mobile-responsive plain HTML/CSS/JS frontend inside `web/` (`index.html`, `styles.css`, `app.js`) served directly by FastAPI via `StaticFiles` at `/` (and `/web`). All calls go strictly to the existing `/api/*` backend endpoints with zero secrets in any frontend file. Chat requests use `AbortController` with a strict 30-second timeout (`W2-c`), disable Send + show `"typing…"` while pending (`W2-a`), keep failed/timed-out messages marked `"Not answered"` with a single-click `"Try again"` button that reuses the same bubble (`W2-b`, `W2-d`), and never auto-retry.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `web/index.html` | New | Login view, Chat view, My tickets view, responsive viewport (`W1`–`W8`) |
| `web/styles.css` | New | Clean QuickBasket green theme, mobile-friendly layout down to 375px (`W8`) |
| `web/app.js` | New | Backend API calls, 30s `AbortController` timeout, `"Not answered"` + `"Try again"`, sources, tickets, logout (`W1`–`W8`) |
| `copilot/api.py` | Changed | Mount `web/` static files at `/` when the `web/` directory exists |
| `tests/test_web_chat.py` | New | Automated checks that `web/` is served, contains zero secrets, and implements required UI labels/hooks |

## 3. Data
- In-memory frontend state (and `sessionStorage` for token + customer profile + chat ID so refresh keeps context until `"Log out"`):
  - `token`, `customerId`, `customerName`, `chatId`
  - `messages`: `[{id, role: "user"|"assistant", text, sources: [], ticket: null, failed: false}]`
- Backend endpoints called (relative `/api/...` only):
  - `POST /api/login`
  - `POST /api/logout`
  - `POST /api/chat` (with 30s `AbortController` timeout)
  - `GET /api/tickets`

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `sendMessage(text, retryMsg)` | string, optional failed message obj | updates bubble, disables Send, shows `"typing…"`, aborts after 30s, marks `"Not answered"` on failure/timeout | W2, W2-a/b/c/d, W3, W4, W6 |
| `loadMyTickets()` | none | fetches `GET /api/tickets` and renders public ticket cards | W5 |
| `newChat()` | none | generates fresh `chatId`, clears messages | W7 |
| `logout()` | none | calls `POST /api/logout`, clears session, shows login | W7 |

## 5. Screens
1. **Login screen (`W1`)**: Customer ID (`C-101`), last 4 phone digits (`4567`), Sign in button, inline error message.
2. **Chat screen (`W2`–`W4`, `W6`, `W7`)**: Header (`QuickBasket Support`, customer name, `My tickets`, `Talk to a person`, `New chat`, `Log out`), scrollable chat area with `"typing…"` indicator, help sources list under assistant replies, ticket badge (`T-0001 · open`), `"Not answered"` + `"Try again"` button on failed/timed-out user messages, message box + Send button.
3. **My tickets screen (`W5`)**: Ticket cards showing ID, status badge, order ID (if any), summary, and staff reply, with a Back to chat button.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_W8_web_served_and_no_secrets` | W8-a | `tests/test_web_chat.py` |
| `test_W1_W7_ui_contains_required_controls` | W1–W7 | `tests/test_web_chat.py` |
| Manual browser checklist | W1–W8 (including 30s timeout, `"Not answered"`, `"Try again"`, 375px view, DevTools no keys) | `specs/07-web-chat/tasks.md` |

## 7. Risks
- **Duplicate user bubbles on `"Try again"`**: Avoided by passing the existing message object `retryMsg` into `sendMessage(text, retryMsg)` and updating its `failed` state in place instead of pushing a second bubble (`W2-d`).
- **Stuck `"typing…"` indicator when backend hangs**: Avoided by `AbortController` + `setTimeout(..., 30000)` cleared in `finally` (`W2-c`).
- **API routes shadowed by static mount**: Avoided by mounting `StaticFiles(directory="web", html=True)` **after** all `/api/*` and Phase 1 routes in `create_app()`.
