# Tasks: Tickets, handover and staff desk

- Plan: specs/06-tickets/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (X2-X4, T1-T13): Write failing tests in `tests/test_tickets.py` covering all 14 planned test cases (including `T7-b` safety separation and `T7-c` second refund SKU on same order) | Files: `tests/test_tickets.py` | Done when: `uv run pytest tests/test_tickets.py` fails (red) due to missing `copilot.tickets`.
- [x] 2 (X3, T1-T7, T10, T11): Implement `copilot/tickets.py` (`REASONS`, `STATUSES`, `MOVES`, `detect_handover`, `TicketDesk` with SQLite + issue-based `T7` dedupe, `approve_refund_ticket`, `reject_refund_ticket`) and add optional `db_path` SQLite persistence to `copilot/store.py` | Files: `copilot/tickets.py`, `copilot/store.py` | Done when: `TicketDesk`, `Store(db_path=...)`, and `T1`–`T7`, `T10`, `T11` tests pass.
- [x] 3 (X2, X4, T4-T6, T8, T9, T11-T13): Wire `detect_handover` + `T9` reply suffix into `copilot/api.py`, triage fallback + `T12` log events into `copilot/customer_agent.py`, and `staff` CLI commands into `copilot/cli.py` | Files: `copilot/api.py`, `copilot/customer_agent.py`, `copilot/cli.py` | Done when: all 14 tests in `tests/test_tickets.py` pass (green).
- [x] Last: Run full `uv run pytest`, set spec status to Done, commit and push | Done when: all tests are green and ready for PR.
