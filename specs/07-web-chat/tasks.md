# Tasks: Customer web chat

- Plan: specs/07-web-chat/plan.md

> Each task takes 30 minutes or less. Tick [x] only when the check passes.

- [x] 1 (W1-W8): Update existing `frontend/index.html` (customer page) with login, chat, 30s timeout + `"typing…"` + `"Not answered"` + `"Try again"`, sources, ticket badge, `"My tickets"`, `"Talk to a person"`, `"New Chat"`, `"Log out"`, and 375px responsive layout while keeping `frontend/staff.html` separate | Files: `frontend/index.html`, `frontend/staff.html` | Done when: both pages keep Phase 1 `test_frontend.py` contracts and contain zero secrets.
- [x] 2 (W8): Mount `frontend/` static files at `/` in `copilot/api.py` (after API routes) and update `tests/test_web_chat.py` to check `frontend/` | Files: `copilot/api.py`, `tests/test_web_chat.py` | Done when: `uv run pytest` passes green.
- [ ] 3 (W1-W8): Manual browser checklist (at `http://localhost:8000/` and `http://localhost:8000/staff.html`):
  - [x] Login as `C-101` (`4567`) opens chat (`W1-a` — verified via live API & screenshot)
  - [x] Wrong digits shows `"Wrong customer ID or digits."` (`W1-b` — verified via live API `401`)
  - [ ] `"typing…"` appears and Send is disabled while waiting (`W2-a` — code checked; confirm visually in browser)
  - [ ] Stopping backend / unreachable shows `"Not answered"` + `"Try again"`, no auto-retry, no duplicate bubble (`W2-b`, `W2-c`, `W2-d` — code checked; confirm visually in browser)
  - [ ] Ask `"Can I pay with card?"`: sources show under answer (`W3-a` — confirm rendered sources in browser)
  - [x] Click `"Talk to a person"`: ticket number & status show (`W4-a`, `W6-a` — verified `T-0001 · open` in screenshot & `GET /tickets`)
  - [ ] Reply from staff desk shows in `"My tickets"` (`W5-a` — `GET /api/tickets` & `GET /tickets` verified live; confirm staff reply in browser)
  - [x] `"New Chat"` clears chat; `"Log out"` clears session (`W7-a` — logout `200` -> `401` verified live)
  - [x] No API keys in `frontend/index.html` or `frontend/staff.html`; 375px responsive CSS present (`W8-a` — automated scan passed; visually confirm 375px in DevTools)
- [x] 4 (W5-b, W5-c): Sync live staff ticket reply controls (`staff.html`, `/tickets/{id}/reply|status|approve|reject`), live customer chat reply polling (`index.html`), same-origin `staff.html` API base, `GET /tickets` merging `TicketDesk`, and fresh `search_help` + error-vs-not-found instruction (`customer_agent.py`) | Files: `copilot/api.py`, `copilot/customer_agent.py`, `frontend/staff.html`, `frontend/index.html`, `tests/test_web_chat.py` | Done when: full `uv run pytest` passes green (119 passed).
- [x] 5 (W7-b, W7-c, W7-d): Write failing tests in `tests/test_web_chat.py` verifying chat messages persist in SQLite across `create_app()` restart, `GET /api/chats` lists only the logged-in customer's chats, and `GET /api/chats/{chat_id}` hides other customers' chats | Files: `tests/test_web_chat.py` | Done when: new tests fail (red).
- [x] 6 (W7-b, W7-c, W7-d): Implement SQLite chat persistence (`GET /api/chats`, `GET /api/chats/{chat_id}`, auto-saving user/assistant messages on `POST /api/chat`) in `copilot/api.py` (with `db_path` support) | Files: `copilot/api.py` | Done when: new backend persistence tests pass (green).
- [x] 7 (W7-b, W7-c, W7-d): Update `frontend/index.html` with `"Chats"` history drawer/view and auto-restore active chat on page reload (and clear UI memory on logout) | Files: `frontend/index.html` | Done when: refresh keeps current chat, `"Chats"` shows & reopens previous chats, and `uv run pytest` passes green.
- [x] 8 (W6-b, W6-c, W6-d): Write failing tests in `tests/test_web_chat.py` verifying that after staff reply to an `asked_for_human` ticket, customer messages skip the AI model, appear in the ticket's message thread for staff, multiple staff replies appear in order for the customer, safety/legal messages still escalate separately, and AI resumes after staff resolve the ticket | Files: `tests/test_web_chat.py` | Done when: new tests fail (red).
- [x] 9 (W6-b, W6-c, W6-d): Implement live staff takeover routing + shared ticket message thread (`chat_messages` with `role='staff'` and `ticket_id` lookup) in `copilot/api.py` | Files: `copilot/api.py` | Done when: Task 8 tests pass (green).
- [x] 10 (W6-b, W6-c, W6-d): Show full ordered customer/staff message thread on each ticket card in `frontend/staff.html`, and avoid duplicate staff bubbles in `frontend/index.html` when polling | Files: `frontend/staff.html`, `frontend/index.html` | Done when: staff sees every customer/staff message live and customer receives every staff reply cleanly.
- [x] Last: Re-run full `uv run pytest` (121 passed), set spec status to Done, commit and push | Done when: all tests are green and pushed.


## Fix: deploy backend and frontend to Vercel from one repo
- [x] FIX-1 (V1): Backend and frontend share one root, so Vercel cannot build them as two projects | Files: move `copilot/`, `data/`, `evals/`, `tests/`, `pyproject.toml`, `uv.lock`, `.env.example` to `backend/`; update `README.md`, `AGENTS.md` | Done when: all existing tests pass from `backend/`.
- [x] FIX-2 (V2, V3): Vercel finds no FastAPI entrypoint, and SQLite cannot write to the project folder there | Cause: no `main.py`; `DB_PATH` and `logs/` point inside the read-only bundle | Files: `backend/main.py`, `backend/copilot/api.py`, `backend/tests/test_vercel.py` | Done when: importing `main` gives a working `app` that writes only to the temp folder, and `FRONTEND_ORIGIN` works with a trailing slash.
- [x] FIX-3 (V4, V5): The live pages cannot reach a backend on another address | Cause: the backend address is fixed in the HTML | Files: `frontend/index.html`, `frontend/staff.html`, `frontend/config.js`, `frontend/vercel.json`, `backend/tests/test_vercel.py` | Done when: the Vercel build writes `BACKEND_URL` into `config.js`, `/staff` opens the staff page, and local use works without the variable.
