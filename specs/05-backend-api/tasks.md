# Tasks: Backend API (FastAPI)

- Plan: specs/05-backend-api/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (B1–B6): Write failing FastAPI `TestClient` tests (`test_B1a`–`test_B5a`) | Files: tests/test_api.py | Done when: `uv run pytest tests/test_api.py` runs and fails
- [x] 2 (B1–B6): Implement `copilot/api.py` with `create_app` and all 5 endpoints | Files: copilot/api.py, pyproject.toml, uv.lock | Done when: `uv run pytest tests/test_api.py` passes (all 6 tests)
- [x] Last (B1–B6): Run `uv run pytest`, set `specs/05-backend-api/spec.md` status to `Done`, commit and push `bonus/backend-api` | Files: specs/05-backend-api/spec.md | Done when: all tests are green
