# Tasks: Support chat agent and logs

- Plan: specs/02-agent-logs/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (L1–L8): Write failing logging and CLI-logs tests (`test_L1a`–`test_L8a`) | Files: tests/test_logs.py | Done when: `uv run pytest tests/test_logs.py` runs and fails
- [x] 2 (L1–L4, L6, L7): Implement `log_event` (with recursive PII masking and 500-char limit) and `summarize_logs` | Files: copilot/logs.py | Done when: `uv run pytest tests/test_logs.py -k "L1a or L2a or L3a or L4a or L6a or L7a"` passes
- [x] 3 (R24–R29, L5): Write failing agent and CLI-chat tests (`test_R24a`–`test_R29a`) | Files: tests/test_agent.py | Done when: `uv run pytest tests/test_agent.py` runs and fails
- [x] 4 (R24, R25, R29): Implement `TOOL_NAMES`, system prompt (`data/policies.md` + R25), 5 store tools, and `build_agent` | Files: copilot/agent.py | Done when: `uv run pytest tests/test_agent.py -k "R24a or R25a or R29a"` passes
- [x] 5 (R26, R28, L2, L5): Add per-thread checkpointer, logging middleware (`message_in`, `message_out`, `tool_call`), and graceful tool-error handling | Files: copilot/agent.py | Done when: `uv run pytest tests/test_agent.py -k "R26a or R28a"` and `uv run pytest tests/test_logs.py -k L5a` pass
- [x] 6 (R27, L8): Implement terminal `chat` (`new`, `exit`, tool step streaming) and `logs` / `logs --last N` CLI | Files: copilot/cli.py | Done when: `uv run pytest tests/test_agent.py -k R27a` and `uv run pytest tests/test_logs.py -k L8a` pass
- [x] Last (R24–R29, L1–L8): Run `uv run pytest`, set `specs/02-agent-logs/spec.md` status to `Done` | Files: specs/02-agent-logs/spec.md | Done when: all tests are green
