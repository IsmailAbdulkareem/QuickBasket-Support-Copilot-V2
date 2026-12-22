# Tasks: Frontend (Chat + Staff Panel)

- Plan: specs/06-frontend/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (F1–F5): Write failing frontend tests (`test_F1a`–`test_F5a`) | Files: tests/test_frontend.py | Done when: `uv run pytest tests/test_frontend.py` runs and fails
- [x] 2 (F1–F5): Implement `frontend/index.html` chat and staff panel UI | Files: frontend/index.html | Done when: `uv run pytest tests/test_frontend.py` passes (all 5 tests)
- [x] Last (F1–F5): Run `uv run pytest`, set `specs/06-frontend/spec.md` status to `Done`, commit and push `bonus/frontend` | Files: specs/06-frontend/spec.md | Done when: all tests are green
