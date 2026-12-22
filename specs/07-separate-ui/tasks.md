# Tasks: Separate Customer Chat & Staff Panel + API Resilience

- Plan: specs/07-separate-ui/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (U1–U5): Write failing tests for `GET /pending`, API error resilience, and separate Customer/Staff UI | Files: tests/test_api.py, tests/test_frontend.py | Done when: `uv run pytest tests/test_api.py tests/test_frontend.py` runs and fails
- [x] 2 (U3, U4): Implement `GET /pending` and graceful `try/except` error handling in `copilot/api.py` | Files: copilot/api.py | Done when: `uv run pytest tests/test_api.py` passes
- [x] 3 (U1, U2, U5): Separate `frontend/index.html` (Customer Chat) and `frontend/staff.html` (Staff Panel) with in-flight button disabling | Files: frontend/index.html, frontend/staff.html | Done when: `uv run pytest tests/test_frontend.py` passes
- [x] Last (U1–U5): Run `uv run pytest`, set `specs/07-separate-ui/spec.md` status to `Done`, commit and push `bonus/separate-ui` | Files: specs/07-separate-ui/spec.md | Done when: all tests are green
