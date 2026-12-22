# Spec: Frontend (Chat + Staff Panel)

- Feature: 06 Frontend
- Status: Done

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's support staff need a clean, browser-based chat interface and staff panel that talks only to the FastAPI backend—never directly to any LLM provider or API key—so staff can chat with customers, approve or reject pending refunds, and monitor live tickets, refunds, and log counts in one view.

## 2. User stories
- As a support staff member, I want a chat panel with a "New Chat" button and message box, so that I can test customer conversations and reset `thread_id` anytime.
- As a support staff member, I want a staff approval panel that appears whenever a refund is waiting for approval, so that I can approve or reject with a reason.
- As a support lead, I want live cards for tickets, refunds, and log summary counts, so that I can see what has happened without opening terminal logs.

## 3. Rules
- **F1:** The frontend provides a customer chat pane that sends `POST /chat` with `{thread_id, message}` and renders replies and tool-approval pauses.
- **F2:** A "New Chat" button generates a fresh `thread_id` and clears the current chat transcript.
- **F3:** When `POST /chat` returns `status="approval_required"`, the staff panel displays the pending refund details (`order_id`, `sku`, `reason`) with Approve/Reject controls and a reason input that calls `POST /approve`.
- **F4:** The staff panel displays live lists from `GET /tickets` and `GET /refunds`, plus summary counts from `GET /logs/summary` with a Refresh button and automatic refresh after each chat or approval action.
- **F5:** The frontend never embeds or reads `GROQ_API_KEY` or calls any external LLM API directly; it communicates only with the configured backend URL.

## 4. Acceptance criteria
- **F1-a:** Given the frontend HTML page, when inspected, then it contains a chat message input, send button, transcript container, and calls `/chat` via `fetch`.
- **F2-a:** Given the frontend HTML page, when inspected, then it includes a "New Chat" control that generates a new `thread_id` and resets the chat view.
- **F3-a:** Given the frontend HTML page, when inspected, then it handles `approval_required` responses by showing the pending refund card and calling `/approve` with `decision` (`approve`/`reject`) and `reason`.
- **F4-a:** Given the frontend HTML page, when inspected, then it fetches and renders `/tickets`, `/refunds`, and `/logs/summary`.
- **F5-a:** Given the frontend HTML/JS/CSS files, when scanned, then no `GROQ_API_KEY`, `AIza`, or external LLM provider URLs appear anywhere in the frontend.

## 5. Edge cases
- **Backend offline or error response:** If the backend is unreachable or returns a non-200 status, the chat UI shows a clear inline error banner without crashing.
- **Empty message submission:** Submitting an empty or whitespace-only message is ignored in the UI.

## 6. Not included
- User login/authentication or database storage.
- Build tools (Node/npm/Webpack) — kept as zero-build vanilla HTML/CSS/JS so it runs anywhere with zero extra dependencies.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should the frontend require a Node build step? | No, vanilla HTML/CSS/JS is simpler to run and review. |

## 8. Change log
- v1 (2026-12-18): first version
