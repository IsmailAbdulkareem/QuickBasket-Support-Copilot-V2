# Tasks: Customer agent and backend

- Plan: specs/05-customer-agent/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (A1-A12): Write failing tests in `tests/test_customer_agent.py` covering login (`A1`), token auth/logout (`A2`, `A10`), session-bound `customer_id` (`A3`), exact 8 tools (`A4`), help sources & not-found (`A5`), memory isolation (`A6`), other customer's order same as unknown (`A7`), API endpoints & chat response (`A8`, `A9`), CORS (`A10`), tool error fallback (`A11`), and `customer_id` logging without tokens (`A12`) | Files: `tests/test_customer_agent.py` | Done when: `uv run pytest tests/test_customer_agent.py` fails (red) with import/missing symbol errors.
- [ ] 2 (A1-A7, A9, A11, A12): Implement `copilot/customer_agent.py` (`load_customers`, `check_login`, `CustomerContext`, `CUSTOMER_TOOL_NAMES`, 8 tools, instructions, `build_customer_agent`, `chat_once`) and `customer_id` log support in `copilot/logs.py` if needed | Files: `copilot/customer_agent.py`, `copilot/logs.py` | Done when: agent-level tests in `tests/test_customer_agent.py` pass.
- [ ] 3 (A1, A2, A8-A12): Implement `copilot/api.py` (`create_app`, CORS, `/api/health`, `/api/login`, `/api/logout`, `/api/chat`, `/api/tickets`, graceful error handling, logging) | Files: `copilot/api.py` | Done when: all 11 tests in `tests/test_customer_agent.py` pass (green).
- [ ] Last: Run `uv run pytest`, verify no regressions in Phase 1 or Feature 4, set spec status to Done | Done when: all tests are green and ready for PR.
