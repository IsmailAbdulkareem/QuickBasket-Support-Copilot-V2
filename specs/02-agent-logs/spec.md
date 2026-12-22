# Spec: Support chat agent and logs

- Feature: 02 Support chat agent and logs
- Status: Done

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's support staff need an AI chat copilot that answers customer questions using real store data, remembers the ongoing conversation, recovers gracefully if a tool fails, and records every chat event in a structured log without exposing customer personal data. This lets staff handle orders, product queries, and tickets in one terminal workflow while keeping a clear audit trail.

## 2. User stories
- As a support staff member, I want the copilot to look up real orders, search products, check refunds, issue refunds, and create tickets through dedicated tools, so that answers are grounded in actual store data rather than guesses.
- As a support staff member, I want the copilot to remember earlier messages in the current chat and let me start a fresh chat with `new` or quit with `exit`, so that follow-up questions work naturally without mixing different customers.
- As a support staff member, I want every message, tool call, approval decision, block, and error logged in a masked JSON Lines format with a terminal summary and recent-lines view, so that I can audit activity and spot issues without exposing personal data.

## 3. Rules
- **R24:** The copilot has exactly five tools: `get_order` (looks up an order), `find_products` (searches products), `check_refund` (checks refund eligibility and amount), `issue_refund` (pays a refund for one item line, subject to staff approval in Feature 3), and `create_ticket` (creates a staff support ticket).
- **R25:** The copilot's instructions include QuickBasket's store policies and behavior rules: always use tools for order facts and never invent them; check refund eligibility before promising a refund; reply in the customer's language (English, Urdu, or Roman Urdu); talk only about QuickBasket; and create a ticket when it cannot solve a problem.
- **R26:** Each chat maintains its own conversation memory so the copilot remembers earlier messages in the same chat. Different chats share no memory, and staff can start a new chat at any time.
- **R27:** Staff interact with the copilot in the terminal. While processing, the terminal shows which tools are being used; the final reply is shown only at the end of the run (after safety checks). Typing `new` starts a new chat and typing `exit` ends the session.
- **R28:** If a tool raises an error or fails unexpectedly, the copilot apologizes, offers to create a ticket, and keeps the chat running without crashing.
- **R29:** The AI model and API key come from environment configuration, never hardcoded in application logic or passed from outside configuration.
- **L1:** All runtime events are written to a single JSON Lines log file, one JSON object per line.
- **L2:** Every log line includes a timestamp, a log level (`INFO`, `WARNING`, or `ERROR`), an event name, and the chat's thread ID when inside a chat.
- **L3:** Supported log events and levels are:
  - `message_in` (`INFO`): a customer message arrives.
  - `message_out` (`INFO`): the copilot replies (including blocked-message replies).
  - `tool_call` (`INFO`): a tool runs.
  - `approval` (`INFO`): staff approve or reject a refund.
  - `guardrail_blocked` (`WARNING`): a customer message is blocked.
  - `prompt_leak_blocked` (`WARNING`): a model reply is blocked for leaking instructions.
  - `chat_flagged` (`WARNING`): a chat is flagged after 3 blocks.
  - `error` (`ERROR`): a runtime or tool error occurs.
- **L4:** Personal data (phone numbers, CNICs, emails, card numbers) is masked in every log line, including inside nested structures. API keys are never logged. Logged message text is truncated to at most 500 characters.
- **L5:** Each `tool_call` log line records the tool name, masked inputs, whether it succeeded (`ok` true or false), and duration in milliseconds.
- **L6:** Each `approval` log line records the tool, the decision (`approve`, `reject`, or `auto`), and the reason.
- **L7:** A log summary counts: `messages_in`, `messages_out`, `tool_calls`, `tool_errors`, `blocked` (both `guardrail_blocked` and `prompt_leak_blocked`), `refunds_approved`, `refunds_rejected`, and `errors`. A missing log file produces all zeros.
- **L8:** Staff can view the log summary and the last N (default 20) log lines in a readable format from the terminal.

## 4. Acceptance criteria
- **R24-a:** Given an initialized copilot agent, when inspecting its registered tools, then it exposes exactly the five tools `get_order`, `find_products`, `check_refund`, `issue_refund`, and `create_ticket`, and calling `get_order` for `qb1005` or `find_products` for `LED` invokes the matching store method with the expected arguments.
- **R25-a:** Given the copilot's system instructions, when inspected, then they include QuickBasket's store policies (delivery fee Rs 150, free delivery at Rs 5,000, fresh 1-day and other 7-day refund windows, support hours) and rules to use tools for order facts, check refunds before promising, reply in English/Urdu/Roman Urdu, stay on QuickBasket topics, and create a ticket when needed.
- **R26-a:** Given one chat thread where the customer first asks about `QB-1005` and then asks "And what was in it?", when the second turn runs on the same thread, then the model receives the earlier conversation context; when a new chat thread starts, then the model does not receive the previous thread's messages.
- **R27-a:** Given the terminal chat command, when staff send a message, then tool-call progress is displayed while running and the final reply is printed only after the run finishes; typing `new` switches to a fresh chat thread ID and typing `exit` quits cleanly.
- **R28-a:** Given a tool that raises an exception during a chat turn, when the agent handles the failure, then the chat does not crash, an error is logged, and the copilot responds politely (apologizing and offering a ticket).
- **R29-a:** Given the copilot builder, when passed a fake or configured model, then it uses only the passed model and never constructs a new model internally or embeds an API key.
- **L1-a:** Given two logged events written to a log path, when reading the file, then it contains two valid JSON objects, one per line, and creates parent folders automatically if missing.
- **L2-a:** Given any logged event with a chat thread ID, when inspecting the JSON line, then it contains `time` (ISO timestamp), `level`, `event`, and `thread_id`.
- **L3-a:** Given events of each type (`message_in`, `message_out`, `tool_call`, `approval`, `guardrail_blocked`, `prompt_leak_blocked`, `chat_flagged`, `error`), when logged, then each uses its required level (`INFO`, `WARNING`, or `ERROR`) and expected fields.
- **L4-a:** Given a `message_in` or `tool_call` containing `0300-1234567`, `42101-1234567-1`, `ali@example.com`, and a 700-character message, when logged, then the phone, CNIC, and email are masked in both top-level text and nested argument dicts/lists, and `text` is truncated to at most 500 characters.
- **L5-a:** Given a chat turn that invokes `get_order` for `QB-1001`, when logged, then a `tool_call` event is recorded with `tool="get_order"`, masked `args`, `ok=True`, and non-negative integer `ms`.
- **L6-a:** Given an `approval` event for `issue_refund` with decision `"approve"` or `"reject"` and a reason, when logged, then both `decision` and `reason` are stored in the log line.
- **L7-a:** Given a log file with 2 `message_in`, 2 `message_out`, 3 `tool_call` (1 with `ok=False`), 1 `guardrail_blocked`, 1 `prompt_leak_blocked`, 1 `approval` (`approve`), 1 `approval` (`reject`), and 1 `error` line, when summarizing logs, then the summary returns `messages_in=2`, `messages_out=2`, `tool_calls=3`, `tool_errors=1`, `blocked=2`, `refunds_approved=1`, `refunds_rejected=1`, `errors=1`; given a missing file path, all counts are `0`.
- **L8-a:** Given the terminal logs commands (`logs` and `logs --last 20`), when run against a populated log file, then `logs` prints the summary counts and `logs --last 20` prints up to the last 20 lines in a human-readable format.

## 5. Edge cases
- **Missing log file or folder:** Summarizing or viewing logs before any chat has run must not fail; summarizing returns all zeros and `logs --last 20` prints a clear empty-log message.
- **Nested personal data in tool arguments:** If a tool is called with nested dicts or lists containing a phone number, CNIC, email, or card number, log masking must traverse nested structures rather than only top-level strings.
- **Empty or whitespace input in terminal chat:** Pressing Enter on an empty line in the terminal chat loop should re-prompt cleanly without crashing.

## 6. Not included
- Input blocking, 3-strikes flagging, prompt leak canary checks, PII middleware, human-in-the-loop approval flow, model/tool call limits, and eval runner (Feature 3).
- Ticket triage classification and `triage` CLI command (Bonus).
- FastAPI backend, frontend web UI, or LangSmith tracing (Bonus).

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should `build_agent` accept an optional `checkpointer` and `log_path`? | Yes, defaulting to an in-memory checkpointer and `logs/copilot.jsonl` so tests can pass isolated paths. |
| Should `approval` events with `decision="auto"` count toward `refunds_approved` in `summarize_logs`? | Yes, both `approve` and `auto` count toward `refunds_approved`. |

## 8. Change log
- v1 (2026-12-18): first version
