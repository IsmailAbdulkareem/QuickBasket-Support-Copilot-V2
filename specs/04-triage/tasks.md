# Tasks: Ticket triage (structured output)

- Plan: specs/04-triage/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (R19–R23): Write failing triage tests (`test_R19a`–`test_R23a`) | Files: tests/test_triage.py | Done when: `uv run pytest tests/test_triage.py` runs and fails
- [x] 2 (R19–R23): Implement `TicketTriage`, `apply_priority_rules`, and `triage_message` | Files: copilot/triage.py | Done when: `uv run pytest tests/test_triage.py` passes (all 7 tests)
- [x] 3 (R19): Add `triage` CLI subcommand and add triage scoring to `evals/run_evals.py` | Files: copilot/cli.py, evals/run_evals.py | Done when: `uv run pytest` passes
- [x] Last (R19–R23): Run `uv run pytest`, set `specs/04-triage/spec.md` status to `Done`, commit and push `bonus/triage` | Files: specs/04-triage/spec.md | Done when: all tests are green
