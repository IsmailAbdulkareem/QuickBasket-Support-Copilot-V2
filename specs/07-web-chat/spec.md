# Spec: Customer web chat

- Feature: 07 Customer web chat
- Status: Done

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket customers need a clean, mobile-friendly web chat page where they can log in, ask questions, see the help sources behind each answer, track created tickets and staff replies, hand over to a person with one click, start a new chat, and log out safely.

## 2. User stories
- As a QuickBasket customer, I want to log in with my customer ID and the last 4 digits of my phone number, so that only I can use my chat and view my tickets.
- As a QuickBasket customer, I want a responsive chat interface that shows a typing indicator while waiting, help sources under answers, and ticket numbers when escalated, so that I always know what is happening.
- As a QuickBasket customer, I want to open "My tickets", click "Talk to a person", start a "New chat", or "Log out" at any time, so that I can manage my support easily on both desktop and phone screens.

## 3. Rules
- W1: A login screen asks for customer ID and the last 4 phone digits, and displays a clear error message when login fails.
- W2: A chat screen displays the conversation history, a message input box, and a Send button. While the assistant is responding, the Send button is disabled and a `"typing…"` indicator is shown. Waiting ends when a reply arrives, the request fails, or 30 seconds pass. If there is no reply, the indicator disappears, Send is enabled again, and the customer's message stays in the chat marked `"Not answered"` with a `"Try again"` button. The page never resends a message by itself.
- W3: Under each assistant answer that used help center results, the sources are displayed clearly.
- W4: When a ticket is created or reused during chat, the chat displays its ticket number and status.
- W5: A `"My tickets"` view lists the customer's tickets with status, summary, order ID (if any), and staff reply. Staff can reply to open tickets (and resolve, approve, or reject them) directly from the staff panel. New staff replies also appear live inside the customer's active chat window.
- W6: A `"Talk to a person"` button hands the chat over to the support team (reason `asked_for_human`). Once staff reply to an active `asked_for_human` ticket, the AI assistant pauses for that customer's chat and routes all further customer messages directly to staff until staff mark the ticket `resolved` (or `closed`). Staff see every message in the conversation and can reply back and forth until resolved. Safety or legal reports are still escalated as their own separate tickets.
- W7: A `"New chat"` button starts a fresh conversation thread while keeping previous chats available to reopen. Refreshing the page preserves the current chat and previous chats for the logged-in customer. A `"Log out"` button clears the session and hides all chat history until the customer logs back in. Only the logged-in customer's own chats are ever shown.
- W8: The web page contains no API keys or secrets, communicates only with the QuickBasket backend, and works cleanly on a phone-sized screen.

## 4. Acceptance criteria
- W1-a: Given a customer enters `C-101` and `4567`, when they submit the login form, then the chat screen opens with their name shown.
- W1-b: Given a customer enters `C-101` and wrong digits `0000`, when they submit, then the login screen stays visible and shows `"Wrong customer ID or digits."`.
- W2-a: Given `C-101` sends `"Where is my order?"`, when waiting for the backend response, then the Send button is disabled and `"typing…"` is visible until the reply arrives.
- W2-b: Given `C-101` sends `"Where is my order?"` and the backend is unreachable, when the request fails, then `"typing…"` disappears, Send is enabled, and her message stays visible with `"Not answered"` and `"Try again"`.
- W2-c: Given the backend does not respond, when 30 seconds pass, then the chat shows the same result as `W2-b`.
- W2-d: Given a message is marked `"Not answered"`, when she clicks `"Try again"`, then the same text is sent once and does not appear twice in the chat.
- W3-a: Given `C-101` asks `"Can I pay with card?"` and the backend returns sources including `Payment methods › Card on delivery`, when the reply renders, then the source text appears beneath that answer.
- W4-a: Given a ticket `T-0001` (`open`) is returned with a chat reply, when the message renders, then a ticket badge showing `T-0001` and `open` is displayed.
- W5-a: Given staff replied to `T-0001` from the terminal staff desk, when `C-101` opens `"My tickets"`, then `T-0001`, its status, and the staff reply are displayed (never internal notes).
- W5-b: Given `T-0001` is open in the staff panel, when staff enter a reply and send it, then the reply is saved, status changes to `waiting_on_customer`, internal notes stay hidden from the customer, and the reply appears in both `"My tickets"` and the customer's live chat window.
- W5-c: Given a help center lookup hits a temporary error, when the assistant replies, then it reports the help center is temporarily unavailable and offers a ticket instead of saying the topic does not exist; subsequent help questions trigger a fresh lookup instead of reusing a failed answer from chat history.
- W6-a: Given `C-101` clicks `"Talk to a person"`, when the handover completes, then a support ticket number and status appear in the chat.
- W6-b: Given `C-101` has an active `asked_for_human` ticket `T-0002` and staff replied `"hi how can we help you"`, when `C-101` sends `"hi i want to return my order"`, then the AI assistant does not reply; the message is saved and shown to staff on `T-0002`, and the customer sees confirmation that it was sent to our team on `T-0002`.
- W6-c: Given staff send another reply on `T-0002`, when the customer's chat refreshes or polls, then the new reply appears live in the customer's chat window and staff can see both customer and staff messages in order.
- W6-d: Given staff mark `T-0002` as `resolved`, when `C-101` sends a new message afterward, then the AI assistant handles it normally again.
- W7-a: Given `C-101` has messages in the current chat, when she clicks `"New chat"`, then the message list clears and a new chat session begins; when she clicks `"Log out"`, then her token is invalidated and the login screen reappears.
- W7-b: Given `C-101` sends messages in her active chat, when she refreshes the browser page while still logged in, then her full conversation history (messages, sources, ticket badges, and staff replies) reappears automatically.
- W7-c: Given `C-101` had earlier chats before clicking `"New chat"` or refreshing, when she opens the `"Chats"` history list, then she can see all of her own previous chats (never another customer's chats) and click any chat to view its full history and continue chatting.
- W7-d: Given `C-101` logs out and `C-103` logs in on the same browser, when `C-103` opens `"Chats"`, then she sees none of `C-101`'s conversations.
- W8-a: Given someone inspects all web assets in browser developer tools, when searching for API keys or secrets, then none exist and all requests go only to the backend; on a 375px-wide phone screen, the layout remains readable with no horizontal overflow.

## 5. Edge cases
- Backend unreachable or returns HTTP 401 (expired/logged-out session): show a friendly error message and return to login on 401.
- Empty message submission: ignored while keeping Send usable.
- Customer has no tickets yet: `"My tickets"` displays a friendly empty message (`"No tickets yet."`).
- Long source names or ticket summaries on a phone screen: wrap cleanly without overflowing horizontally.

## 6. Not included
- Real passwords, sign-up, or password reset.
- Admin/staff web dashboard (bonus).
- Uploading help documents from the browser.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should the frontend use Next.js or plain HTML/JS? | Plain HTML/CSS/JS served directly by FastAPI is allowed and keeps setup simple with zero Node build step. |

## 8. Change log
- v1 (2026-12-23): first version
- v2 (2026-12-23): refined W2 with 30-second timeout, failure handling (`"Not answered"` + `"Try again"`), no duplicate bubbles, and no auto-retry; added W2-b, W2-c, W2-d.
- v3 (2026-12-23): added live staff replies in the staff panel and customer chat (`W5-b`) and fresh help-center lookup + error-vs-not-found distinction (`W5-c`).
- v4 (2026-12-23): added persistent customer chat history across page refreshes, `"New chat"`, and restarts (`W7-b`, `W7-c`, `W7-d`), strictly isolated per customer.
- v5 (2026-12-23): refined `W6` so once staff reply to an `asked_for_human` ticket, AI pauses and all messages flow directly between customer and staff until the ticket is marked `resolved` (`W6-b`, `W6-c`, `W6-d`).


## Vercel deployment (added 2026-12-28)
- V1: Given one GitHub repo, when it is imported twice in Vercel with Root Directory `backend` and `frontend`, then each builds as its own project.
- V2: Given the backend project, when Vercel loads `main.py`, then it finds a FastAPI instance named `app`.
- V3: Given Vercel's read-only project folder, when the backend writes logs or its database, then it writes only to the temp folder. This data is not permanent.
- V4: Given `BACKEND_URL` is set in the frontend project, when the pages load, then all requests go to that address. If it is missing, the build fails with a clear message. Locally the pages work without it.
- V5: Given the frontend project, when staff open `/staff`, then the staff page loads.
