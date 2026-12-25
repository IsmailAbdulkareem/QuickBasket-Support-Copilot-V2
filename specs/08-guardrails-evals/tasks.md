# Tasks: Guardrails and evals (Phase 2)

- Plan: specs/08-guardrails-evals/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (G13-G18, E1-E3): Write 10 failing tests in `tests/test_guardrails_phase2.py` covering `G13`, `G14`, `G15` (per-customer 429 + log + isolation), `G16` (5-failure lockout + blocks valid digits + isolation), `G17` (max 2 `request_refund` per chat), `G18` (keys only in `config.py`, none in `frontend/`), `X09` CNIC masking, and offline `evals.run_phase2` scoring | Files: `tests/test_guardrails_phase2.py` | Done when: `uv run pytest tests/test_guardrails_phase2.py` fails (red).
- [x] 2 (G15, G16, G13, G17): Implement per-customer chat rate limiting (`G15`) and per-ID login lockout (`G16`) in `copilot/api.py`, and ensure `G13` indirect-injection defense + CNIC/PII output masking in `copilot/customer_agent.py` | Files: `copilot/api.py`, `copilot/customer_agent.py` | Done when: `G13`–`G18` and `X09` tests pass.
- [x] 3 (E1-E3): Implement `evals/run_phase2.py` (`run_e1`, `run_e2`, `run_e3`, `main`) writing `evals/results_phase2.md` and logging to `logs/evals_phase2.jsonl` | Files: `evals/run_phase2.py` | Done when: all 10 tests in `tests/test_guardrails_phase2.py` and full `uv run pytest` pass (green).
- [x] 4 (E1-E3): Run live `uv run python -m evals.run_phase2` and record exact `E1`, `E2`, `E3` scores in `evals/results_phase2.md` and `README.md` | Files: `evals/results_phase2.md`, `README.md` | Done when: real scores are saved and reported.
- [x] Last: Set spec status to Done, commit and push `feature/08-guardrails-evals` | Done when: all tests are green and pushed.
