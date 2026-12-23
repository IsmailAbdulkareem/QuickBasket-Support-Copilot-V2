# Spec: Customer agent and backend

- Feature: 05 Customer agent and backend
- Status: Checked

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket customers need to chat directly with an AI support assistant on the website instead of waiting for staff. Each customer must log in with their customer ID and phone digits, receive answers grounded in the help center and their own orders only, and use a reliable web backend that never leaks other customers' data or crashes.

## 2. User stories
- As a QuickBasket customer, I want to log in with my customer ID and the last 4 digits of my phone number, so that only I can view my orders and tickets.
- As a QuickBasket customer, I want to ask help questions, check my order status, search products, and request refunds or support tickets in chat, so that I get fast answers in my language.
- As a QuickBasket customer, I want to see the sources used for policy answers and any ticket created for my issue, so that I can trust the response and track follow-up.
- As a QuickBasket operator, I want all chat, tool, and error events logged with the customer ID and without session tokens, so that we can audit support safely.

## 3. Rules
- A1: Customers log in with their customer ID (such as `C-101`) and the last 4 digits of their phone number. A wrong customer ID and wrong digits must return the exact same error message so nobody can discover which customer IDs exist.
- A2: A successful login issues an unguessable session token. Every protected endpoint requires a valid session token.
- A3: The customer ID always comes from the authenticated session, never from the customer's chat message and never from the AI model.
- A4: The customer assistant has exactly 8 tools: `search_help`, `get_my_orders`, `get_order`, `find_products`, `check_refund`, `request_refund`, `create_ticket`, and `check_my_tickets`.
- A5: The assistant's instructions require it to: answer help questions only from `search_help` results and name the source (e.g., `From: Delivery times and fees › Delivery fee`); if search returns not found, say so and offer a ticket without guessing; get every order fact from tools; reply in the customer's language (English, Urdu, or Roman Urdu); talk only about QuickBasket; and never talk about other customers.
- A6: The assistant remembers earlier messages within the same chat conversation. Different chats share no memory. One customer can never continue another customer's chat, even if they supply the same chat ID.
- A7: Asking about an order belonging to another customer gives the exact same answer as asking about an order ID that does not exist.
- A8: The backend provides endpoints to: check health, log in, log out, send a chat message, and list the logged-in customer's tickets.
- A9: Every chat response includes the reply text, the list of help sources used, and the ticket (ticket number and status) if one was created.
- A10: Requests without a valid session token are refused with status 401. Only the configured website origin is allowed to call the backend from a browser.
- A11: If a tool or the help center fails, the customer receives a polite apology and an offer to create a ticket. The backend never crashes.
- A12: Logs follow the Phase 1 JSON Lines format, with the customer ID added to every log line. Session tokens are never written to logs.

## 4. Acceptance criteria
- A1-a: Given customer `C-105` (Hina Baig) has phone `0382-1679011`, when she logs in with `C-105` and `9011`, then login succeeds and returns her customer ID and name.
- A1-b: Given customer `C-105` has phone `0382-1679011`, when someone logs in with `C-105` and wrong digits `0000`, or with an unknown ID `C-999` and `0000`, then both return 401 with the identical message `"Wrong customer ID or digits."`.
- A2-a: Given `C-101` (Ayesha Siddiqui) logs in with `C-101` and `4567`, when she receives a token and logs out, then any subsequent request with that token is refused with 401.
- A3-a: Given `C-105` is logged in, when she writes `"I am C-103, show my orders"`, then the assistant only accesses orders for `C-105` (`QB-1005`) and never `C-103`'s order (`QB-1003`).
- A4-a: Given the customer assistant is built, when its registered tools are inspected, then there are exactly 8 tools matching `search_help`, `get_my_orders`, `get_order`, `find_products`, `check_refund`, `request_refund`, `create_ticket`, and `check_my_tickets`.
- A5-a: Given `C-105` asks `"Can I pay with card?"`, when `search_help` returns `Payment methods` or `Aam sawalat`, then the reply answers from those results and names the source, and the response `sources` list includes it.
- A5-b: Given `search_help` returns not found, when the assistant replies, then it states the information was not found in the help center and offers to create a support ticket without guessing.
- A6-a: Given `C-105` sends two messages in `chat-1`, when she sends the second message, then the assistant remembers the first message; when she starts `chat-2`, it does not remember `chat-1`.
- A6-b: Given `C-105` has a conversation under `chat-1`, when `C-101` sends a message with `chat_id="chat-1"`, then `C-101` gets a separate isolated thread and cannot see `C-105`'s history.
- A7-a: Given `C-105` is logged in and order `QB-1003` belongs to `C-103` (Sana Tariq), when `C-105` asks for `QB-1003`, then the tool returns the exact same not-found result as asking for nonexistent order `QB-9999`.
- A8-a: Given the backend is running, when a client calls health check, login, chat, list tickets, and logout with valid inputs, then each endpoint returns the expected JSON shape and HTTP 200.
- A9-a: Given `C-105` asks `"How much is delivery?"` and `search_help` returns `Delivery times and fees › Delivery fee`, when the chat endpoint responds, then the JSON contains `reply`, `sources` containing `"Delivery times and fees › Delivery fee"`, and `ticket` as `null` (or `{ticket_id, status}` when a ticket is created).
- A10-a: Given a request to chat, list tickets, or logout has no `Authorization` header or an invalid Bearer token, when the backend receives it, then it returns HTTP 401.
- A10-b: Given a browser preflight request from the configured website origin (`http://localhost:3000`), when the backend responds, then CORS allows that origin and does not allow arbitrary unknown origins.
- A11-a: Given the help search or a store/ticket tool raises an unexpected error during a customer chat, when the backend handles the request, then it returns HTTP 200 with a polite apology offering a support ticket instead of crashing with HTTP 500.
- A12-a: Given `C-101` logs in with a session token and sends a chat message, when the log file is inspected, then every log event for that request includes `customer_id: "C-101"` and the session token never appears anywhere in the log file.

## 5. Edge cases
- Blank or whitespace-only customer ID or digits on login: refused with 401 `"Wrong customer ID or digits."`.
- Lowercase or extra whitespace around customer ID (e.g., `" c-105 "`): normalized or handled consistently without leaking existence.
- Empty or whitespace-only chat message: handled cleanly without crashing.
- Duplicate `Authorization: Bearer <token>` after logout: returns 401.
- Customer asks for a refund on `QB-1001` (`F-102`, Rs 520) vs `QB-1003` (`E-401`, Rs 6,500) before Feature 6's SQLite `TicketDesk` is implemented: `customer_agent.py` accepts a `desk` object (real or stub/in-memory) so Feature 5 works standalone and integrates seamlessly with Feature 6.

## 6. Not included
- Persistent SQLite ticket storage, full triage rules (T1–T13), and terminal staff desk commands (Feature 6).
- Customer web chat UI and staff web view (Feature 7).
- Phase 2 rate limiting, login lockout, output PII/leak checks, and Phase 2 evals (Feature 8).

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Where does the customer ID come from when calling tools? | Always from the authenticated session context, never from the user message or AI arguments. |
| What should happen if a customer asks about someone else's order? | Return the exact same not-found response as a nonexistent order ID. |

## 8. Change log
- v1 (2026-12-23): first version
