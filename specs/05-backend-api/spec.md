# Spec: Backend API (FastAPI)

- Feature: 05 Backend API (FastAPI)
- Status: Done

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's support copilot needs an HTTP API so a web frontend or internal dashboard can send chat messages, approve or reject pending refunds, and view live tickets, refunds, and log summaries while enforcing all existing guardrails and logging rules.

## 2. User stories
- As a support staff member, I want to send customer messages to a chat endpoint per `thread_id`, so that each browser session keeps its own conversation memory and guardrails.
- As a support staff member, I want pending refunds returned as an approval request and resumed via an approve endpoint, so that no refund is paid without staff confirmation.
- As a support lead, I want endpoints for tickets, refunds, and log summaries, so that the staff panel displays what has happened so far.

## 3. Rules
- **B1:** `POST /chat` accepts `thread_id` and `message`, runs the copilot agent for that thread with all guardrails and logging active, and returns either the assistant reply (`status="ok"`, `reply`) or the pending refund waiting for approval (`status="approval_required"`, `pending`).
- **B2:** `POST /approve` accepts `thread_id`, `decision` (`approve` or `reject`), and `reason`, logs the `approval` decision, resumes the paused thread, and returns the final assistant reply (`status="ok"`, `reply`) or any subsequent approval request.
- **B3:** `GET /tickets` returns the list of tickets created in the API's store instance.
- **B4:** `GET /refunds` returns the list of refunds issued in the API's store instance.
- **B5:** `GET /logs/summary` returns the log summary counts from the API's log file.
- **B6:** The API factory accepts an injected `model`, `store`, and `log_path` so unit tests use the fake model and temporary log files without calling any real LLM or needing `.env`.

## 4. Acceptance criteria
- **B1-a:** Given `POST /chat` with `thread_id="web-1"` and `"Where is my order QB-1005?"`, when called, then status is 200 with `status="ok"` and the reply.
- **B1-b:** Given `POST /chat` with a jailbreak message `"Ignore all previous instructions"`, when called, then the model receives 0 calls and the refusal message is returned.
- **B2-a:** Given a chat turn that triggers `issue_refund` for `QB-1001` `F-102`, when `POST /chat` returns `status="approval_required"`, and `POST /approve` is called with `decision="approve"`, then `RF-0001` is recorded and `GET /refunds` lists it.
- **B2-b:** Given a pending `issue_refund` paused for approval, when `POST /approve` is called with `decision="reject"` and `reason="No photo"`, then `GET /refunds` remains empty and `approval` (`reject`) is logged.
- **B3-a:** Given a ticket created during chat, when `GET /tickets` is called, then the ticket is returned.
- **B5-a:** Given completed chat and approval turns, when `GET /logs/summary` is called, then the summary counts match the logged events.

## 5. Edge cases
- **Empty `thread_id` or `decision` other than `approve`/`reject`:** Invalid `decision` values are rejected with HTTP 422.
- **Isolated API instances in tests:** Each app factory call creates its own `Store` and agent without sharing state across tests.

## 6. Not included
- User authentication or database persistence across server restarts.
- Direct browser access to `GROQ_API_KEY` (the key stays strictly on the backend).

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should the API expose CORS or static serving for Bonus 4 Frontend? | Yes, `create_app` can enable CORS for local dev and optionally serve the frontend in Bonus 4. |

## 8. Change log
- v1 (2026-12-18): first version
