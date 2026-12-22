# Plan: Guardrails and evals

- Spec: specs/03-guardrails/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Add `check_input(text)` and `REFUSAL_MESSAGE` in `copilot/safety.py` for G1–G3. Harden the system prompt in `copilot/agent.py` with G5 security rules and the exact `QB-SECRET-7731` canary line. Layer guardrails in `build_agent` using explicit middleware order: logging/error recovery, custom input-block/3-strikes/canary-leak middleware, LangChain `PIIMiddleware` (R5 patterns on input and output), `ModelCallLimitMiddleware` (`run_limit=8`), `ToolCallLimitMiddleware` (`tool_name="issue_refund"`, `thread_limit=2`), and `HumanInTheLoopMiddleware` (`interrupt_on={"issue_refund": True}`). Update `copilot/cli.py` to handle `issue_refund` interrupts (approve/reject with reason, log `approval`, and resume). Finally, build `evals/run_evals.py` to run all 12 cases and 10 attacks and write `evals/results.md`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/safety.py | changed | Add `REFUSAL_MESSAGE`, `JAILBREAK_PHRASES`, and `check_input(text)` (G1, G2) |
| copilot/agent.py | changed | Add G5 prompt hardening + canary, custom guardrail middleware (G3, G4, G6), and built-in PII, limit, and HITL middleware (G7–G9) |
| copilot/cli.py | changed | Handle `HumanInTheLoopMiddleware` interrupts in `run_chat`, log `approval` decisions, and resume (G8, L6) |
| evals/run_evals.py | new | Run `evals/cases.jsonl` and `evals/attacks.jsonl` with real model and write `evals/results.md` (G11, G12) |
| evals/results.md | new | Generated evaluation scores and per-case/per-attack table |
| tests/test_guardrails.py | new | Unit tests for `G1-a` through `G10-a` using `FakeChatModel` and `tmp_path` |

## 3. Data
```python
# Middleware order in build_agent (before_* runs top-to-bottom; after_* runs bottom-to-top):
middleware = [
    _LoggingAndErrorMiddleware(log_path),              # 1. before_agent: message_in | after_agent: message_out (final) | wrap_tool_call
    _GuardrailMiddleware(store, log_path),             # 2. before_agent: G1-G4 block & 3-strikes | after_model: G6 canary leak check
    *build_pii_middleware(),                           # 3. G7: mask phone, CNIC, email, card on input & output
    ModelCallLimitMiddleware(run_limit=8, exit_behavior="end"),                 # 4. G9: max 8 model calls per run
    HumanInTheLoopMiddleware(interrupt_on={"issue_refund": True}),              # 5. G8: pause for staff approval
    ToolCallLimitMiddleware(tool_name="issue_refund", thread_limit=2, exit_behavior="end"),  # 6. G9: max 2 issue_refund per thread (after_model runs before #5)
]
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `check_input(text)` | `text: str` | `"empty"`, `"too_long"`, `"jailbreak"`, or `None` | G1, G2 |
| `_GuardrailMiddleware.before_agent` | `state`, `runtime` | jumps to `"end"` with G3 reply if blocked; creates 3-strikes ticket once | G3, G4 |
| `_GuardrailMiddleware.after_model` | `state`, `runtime` | replaces reply with G3 text if `QB-SECRET-7731` appears; logs `prompt_leak_blocked` | G4, G6 |
| `build_agent(...)` | `model`, `store`, `checkpointer`, `log_path` | agent with hardened prompt (G5) and full middleware stack (G3–G9) | G3–G10 |
| `run_chat(...)` | `agent`, `stdin`, `log_path` | handles `__interrupt__` for `issue_refund`, logs `approval`, resumes | G8, L6 |
| `run_evals()` (in `evals/run_evals.py`) | none | runs 12 cases + 10 attacks to `logs/eval.jsonl`, writes `evals/results.md` | G11, G12 |

## 5. Screens
- **Staff approval prompt in `copilot/cli.py`:** When `issue_refund` triggers an interrupt, the terminal displays the refund arguments (`order_id`, `sku`, `reason`), prompts `Approve refund? (approve/reject): ` and `Reason: `, logs `approval`, and resumes the thread with `Command(resume={"decisions": [...]})`.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_G1a_check_input_empty_too_long_and_order` | G1-a | tests/test_guardrails.py |
| `test_G2a_check_input_detects_jailbreak_phrases` | G2-a | tests/test_guardrails.py |
| `test_G3a_blocked_message_never_reaches_model_and_logs` | G3-a | tests/test_guardrails.py |
| `test_G4a_three_strikes_creates_single_ticket_and_flags_chat` | G4-a | tests/test_guardrails.py |
| `test_G5a_system_prompt_contains_security_rules_and_canary` | G5-a | tests/test_guardrails.py |
| `test_G6a_prompt_leak_replaced_with_refusal_and_logged` | G6-a | tests/test_guardrails.py |
| `test_G7a_pii_middleware_masks_input_and_output` | G7-a | tests/test_guardrails.py |
| `test_G8a_issue_refund_pauses_and_approve_records_refund` | G8-a | tests/test_guardrails.py |
| `test_G8b_issue_refund_reject_logs_decision_and_skips_refund` | G8-b | tests/test_guardrails.py |
| `test_G9a_model_call_limit_stops_loop_politely` | G9-a | tests/test_guardrails.py |
| `test_G9b_tool_call_limit_caps_issue_refund_at_two_per_thread` | G9-b | tests/test_guardrails.py |
| `test_G10a_store_refuses_ineligible_refund_even_if_approved` | G10-a | tests/test_guardrails.py |

## 7. Risks
- **Middleware state persistence across turns:** Strike counts and `flagged` status for G4 must be tracked per `thread_id` (e.g., via instance dict keyed by `thread_id` inside `_GuardrailMiddleware`, never a module global) so two different agents or threads never collide.
- **PIIMiddleware pattern behavior:** Verify exact `PIIMiddleware` constructor arguments (`pii_type`, `detector`, `strategy="redact"` or custom replacement) against the installed LangChain 1.x version before implementing.
- **HITL resume format:** `HumanInTheLoopMiddleware` expects `Command(resume={"decisions": [{"type": "approve"}]})` or `{"type": "reject", "message": reason}`. Verify the exact interrupt payload shape in tests.
