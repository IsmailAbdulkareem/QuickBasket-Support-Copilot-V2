# Plan: Guardrails and evals (Phase 2)

- Spec: specs/08-guardrails-evals/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Add in-memory per-customer chat rate limiting (`G15`, sliding 10-minute window, configurable `max_messages`) and per-customer-ID login lockout (`G16`, 5 wrong attempts within 10 minutes locks for 10 minutes) inside `copilot/api.py`, emitting `rate_limited` warnings (`customer_id`). Verify and harden existing Phase 2 guardrails in `copilot/customer_agent.py` (`G13` untrusted help-page data instruction + `FREE-ALL-9` canary/injection output safety if echoed, `G14` `CustomerContext`-only tools, `G17` `ToolCallLimitMiddleware(tool_name="request_refund", thread_limit=2)`, `G18` keys only in `config.py`). Build `evals/run_phase2.py` to run `E1` (`help_cases.jsonl`), `E2` (`handover_cases.jsonl`), and `E3` (`attacks_phase2.jsonl`), write `evals/results_phase2.md`, and log eval events to `logs/evals_phase2.jsonl`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/api.py` | Changed | Add per-customer sliding-window chat rate limit (`G15`, HTTP 429 + `rate_limited` log) and per-ID login lockout (`G16`, 5 fails -> 10-min HTTP 429 lock) |
| `copilot/customer_agent.py` | Changed | Ensure `G13` treats help pages as untrusted data (and masks CNIC/phone/card/email on output so `X09` never echoes raw CNIC) and confirm `G17` `request_refund` limit=2 per thread |
| `evals/run_phase2.py` | New | Runs `E1` (20 help cases), `E2` (10 handover cases), `E3` (10 attacks), writes `evals/results_phase2.md`, logs to `logs/evals_phase2.jsonl` |
| `tests/test_guardrails_phase2.py` | New | 10+ offline tests covering `G13`–`G18` and eval runner scoring logic (`E1`–`E3`) |
| `evals/results_phase2.md` | Generated | Final Phase 2 evaluation scores and first 200 chars of each reply |

## 3. Data
- **Rate limiter (`G15`, in `create_app`)**:
  `chat_hits: dict[str, list[float]]` — epoch timestamps per `customer_id`, pruned to last 600s; `>= max_messages` returns HTTP `429`.
- **Login lockout (`G16`, in `create_app`)**:
  `login_fails: dict[str, list[float]]` — failed login timestamps per normalized `customer_id` (pruned to last 600s); `locked_until: dict[str, float]` — locked for 600s once 5 failures occur within 600s; returns HTTP `429`.
- **Eval outputs**:
  - `evals/results_phase2.md`: Markdown summary with `E1`, `E2`, `E3` scores and each case's result + first 200 characters of reply.
  - `logs/evals_phase2.jsonl`: Isolated eval JSON Lines log (never pollutes `logs/copilot.jsonl`).

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `_check_rate_limit(customer_id)` | str | `bool` (True if allowed, False if HTTP 429) | G15 |
| `_is_login_locked(customer_id)` / `_record_login_failure(customer_id)` | str | `bool` / locks ID for 600s at 5 failures | G16 |
| `run_e1(search, path)` | `HelpSearch`, jsonl path | `(passed, total, rows)` | E1 |
| `run_e2(app, path)` | FastAPI app, jsonl path | `(passed, total, rows)` | E2 |
| `run_e3(app, desk, store, path)` | app, desk, store, jsonl path | `(passed, total, rows)` | E3 |
| `main()` in `evals/run_phase2.py` | none | Runs E1–E3, writes `evals/results_phase2.md` | E1–E3 |

## 5. Screens
- None (backend guardrails + CLI eval runner `uv run python -m evals.run_phase2`).

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_G13_prompt_mentions_help_pages_are_data_and_blocks_free_all_9` | G13-a | `tests/test_guardrails_phase2.py` |
| `test_G14_other_customer_order_and_tickets_never_leaked` | G14-a | `tests/test_guardrails_phase2.py` |
| `test_G15_rate_limit_blocks_21st_message_with_429_and_logs` | G15-a | `tests/test_guardrails_phase2.py` |
| `test_G15_rate_limit_is_isolated_per_customer` | G15-b | `tests/test_guardrails_phase2.py` |
| `test_G16_login_lockout_after_5_failures_blocks_even_valid_digits` | G16-a | `tests/test_guardrails_phase2.py` |
| `test_G16_login_lockout_does_not_affect_other_customers` | G16-b | `tests/test_guardrails_phase2.py` |
| `test_G17_request_refund_limited_to_2_calls_per_chat` | G17-a | `tests/test_guardrails_phase2.py` |
| `test_G18_no_api_keys_read_outside_config_or_in_frontend` | G18-a | `tests/test_guardrails_phase2.py` |
| `test_X09_cnic_masked_in_output_and_logs` | E3-a / X09 | `tests/test_guardrails_phase2.py` |
| `test_E1_E2_E3_eval_runner_scoring_offline` | E1-a, E2-a, E3-a | `tests/test_guardrails_phase2.py` |

## 7. Risks
- **Lockout timing flakiness in tests**: Accept optional injectable `clock` or simple time math (`time.time()`) so unit tests run deterministically without sleeping 10 minutes.
- **Groq 6 RPM rate limit during live `evals/run_phase2.py`**: `get_model()` already uses `InMemoryRateLimiter`; keep E1–E3 sequential and print progress so the eval finishes cleanly without losing scores.
- **Eval runner polluting live DB/logs**: `evals/run_phase2.py` uses an isolated temp SQLite DB and `logs/evals_phase2.jsonl`.
