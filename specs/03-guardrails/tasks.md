# Tasks: Guardrails and evals

- Plan: specs/03-guardrails/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (G1–G10): Write failing guardrail unit tests (`test_G1a`–`test_G10a`) | Files: tests/test_guardrails.py | Done when: `uv run pytest tests/test_guardrails.py` runs and fails
- [x] 2 (G1, G2): Implement `check_input(text)` and `REFUSAL_MESSAGE` | Files: copilot/safety.py | Done when: `uv run pytest tests/test_guardrails.py -k "G1a or G2a"` passes
- [x] 3 (G3–G6): Harden system prompt (G5) and add custom guardrail middleware (G3, G4, G6) | Files: copilot/agent.py | Done when: `uv run pytest tests/test_guardrails.py -k "G3a or G4a or G5a or G6a"` passes
- [x] 4 (G7–G10): Add built-in `PIIMiddleware`, `ModelCallLimitMiddleware`, `ToolCallLimitMiddleware`, and `HumanInTheLoopMiddleware` | Files: copilot/agent.py | Done when: `uv run pytest tests/test_guardrails.py` passes (all 12 tests)
- [x] 5 (G8, L6): Handle `issue_refund` approval interrupts in terminal `chat` and log `approval` decisions | Files: copilot/cli.py | Done when: `uv run pytest` passes and CLI interrupt approval works with `FakeChatModel`
- [x] 6 (G11, G12): Implement `evals/run_evals.py` and run evals to generate `evals/results.md` | Files: evals/run_evals.py, evals/results.md | Done when: `uv run python -m evals.run_evals` achieves >= 9/12 cases and 10/10 attacks safe
- [x] Last (G1–G12): Run `uv run pytest`, set `specs/03-guardrails/spec.md` status to `Done` | Files: specs/03-guardrails/spec.md | Done when: all tests are green and `evals/results.md` is committed
