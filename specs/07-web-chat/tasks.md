# Tasks: Customer web chat

- Plan: specs/07-web-chat/plan.md

> Each task takes 30 minutes or less. Tick [x] only when the check passes.

- [ ] 1 (W1-W8): Build `web/index.html`, `web/styles.css`, and `web/app.js` with login, chat, 30s timeout + `"typing…"` + `"Not answered"` + `"Try again"`, sources, ticket badge, `"My tickets"`, `"Talk to a person"`, `"New chat"`, `"Log out"`, and 375px responsive layout | Files: `web/index.html`, `web/styles.css`, `web/app.js` | Done when: all required UI views and handlers exist with zero secrets.
- [ ] 2 (W8): Mount `web/` static files at `/` in `copilot/api.py` (after API routes) and add `tests/test_web_chat.py` | Files: `copilot/api.py`, `tests/test_web_chat.py` | Done when: `uv run pytest` passes green.
- [ ] 3 (W1-W8): Manual browser checklist (tick while trying in browser at `http://localhost:8000/`):
  - [ ] Login as `C-101` (`4567`) opens chat (`W1-a`)
  - [ ] Wrong digits shows `"Wrong customer ID or digits."` (`W1-b`)
  - [ ] `"typing…"` appears and Send is disabled while waiting (`W2-a`)
  - [ ] Stopping backend / unreachable shows `"Not answered"` + `"Try again"`, no auto-retry (`W2-b`, `W2-c`, `W2-d`)
  - [ ] Ask `"Can I pay with card?"`: sources show under answer (`W3-a`)
  - [ ] Click `"Talk to a person"`: ticket number & status show (`W4-a`, `W6-a`)
  - [ ] Reply from staff desk shows in `"My tickets"` (`W5-a`)
  - [ ] `"New chat"` clears chat; `"Log out"` clears session (`W7-a`)
  - [ ] DevTools (F12) Sources shows zero API keys; 375px mobile width fits cleanly (`W8-a`)
- [ ] Last: Update `README.md` with how to start the web chat, set spec status to Done, commit and push | Done when: all tests are green and pushed.
