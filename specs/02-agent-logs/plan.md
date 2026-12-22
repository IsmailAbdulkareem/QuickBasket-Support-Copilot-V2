# Plan: Support chat agent and logs

- Spec: specs/02-agent-logs/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build structured JSON Lines logging and recursive PII masking in `copilot/logs.py`, then build the LangChain 1.x support agent in `copilot/agent.py` using `create_agent`, five `@tool` wrappers bound to the passed `Store` instance, a LangGraph `InMemorySaver` checkpointer (when `checkpointer` is `None`), and custom middleware for logging (`message_in`, `message_out`, `tool_call`, `error`) and graceful tool error recovery (R28). Finally, build `copilot/cli.py` for terminal `chat` (streaming tool steps and printing the final reply only at the end) and `logs` / `logs --last N`. Follow tests-first development in `tests/test_logs.py` and `tests/test_agent.py` using `tests/fakes.py`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/logs.py | new | `log_event`, `summarize_logs`, recursive PII masking, and text truncation (L1–L7) |
| copilot/agent.py | new | `TOOL_NAMES`, 5 store tools, system prompt (`policies.md` + R25), logging & tool-error middleware, and `build_agent` (R24–R29, L1–L5) |
| copilot/cli.py | new | Terminal `chat` (`new`, `exit`, tool progress streaming) and `logs` / `logs --last N` commands (R27, L8) |
| tests/test_logs.py | new | Unit tests for logging rules `L1-a` through `L8-a` using `tmp_path` |
| tests/test_agent.py | new | Unit tests for agent rules `R24-a` through `R29-a` using `tests/fakes.py` |

## 3. Data
```python
# JSON Lines record written by log_event(path, event, level="INFO", **fields)
{
    "time": "2026-12-21T14:05:09",
    "level": "INFO",
    "event": "tool_call",
    "thread_id": "3f2a...",
    "tool": "get_order",
    "args": {"order_id": "QB-1001"},
    "ok": True,
    "ms": 4,
}

# Summary dict returned by summarize_logs(path)
{
    "messages_in": 0,
    "messages_out": 0,
    "tool_calls": 0,
    "tool_errors": 0,
    "blocked": 0,
    "refunds_approved": 0,
    "refunds_rejected": 0,
    "errors": 0,
}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `log_event(path, event, level="INFO", **fields)` | log path, event, level, extra fields | writes masked JSON line and returns dict | L1–L6 |
| `summarize_logs(path)` | log path | summary counts dict (all zeros if missing) | L7 |
| `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")` | model, `Store`, optional checkpointer, log path | compiled LangChain 1.x agent | R24–R29, L1–L5 |
| `get_order(order_id: str)` | order ID string | JSON string of order or `"not found"` | R24 |
| `find_products(query: str)` | search query string | JSON string of up to 5 products | R24 |
| `check_refund(order_id: str, sku: str, reason: str)` | order ID, SKU, reason | JSON string with `eligible`, `amount`, `message` | R24 |
| `issue_refund(order_id: str, sku: str, reason: str)` | order ID, SKU, reason | JSON string with `ok`, `refund_id`/`amount` or `error` | R24 |
| `create_ticket(summary: str, category: str, priority: str, order_id: str \| None = None)` | summary, category, priority, optional order ID | JSON string with `ok`, `ticket_id` or `error` | R24 |
| `main(argv=None)` (in `copilot/cli.py`) | CLI args (`chat`, `logs`, `--last N`) | terminal interactive chat or log output | R27, L8 |

## 5. Screens
- **Terminal `chat` (`uv run python -m copilot.cli chat`):** Prompts `You: `, displays tool progress lines (e.g., `...using get_order`) while streaming agent updates, prints `Copilot: <reply>` only after the run ends, resets `thread_id` on `new`, and exits on `exit`.
- **Terminal `logs` (`uv run python -m copilot.cli logs` / `logs --last 20`):** Prints the summary counts for `logs`, or formats the last N JSON log lines cleanly for `logs --last N`.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_L1a_log_event_writes_jsonl_and_creates_parent_dirs` | L1-a | tests/test_logs.py |
| `test_L2a_log_event_includes_time_level_event_and_thread_id` | L2-a | tests/test_logs.py |
| `test_L3a_log_event_supports_all_event_types_and_levels` | L3-a | tests/test_logs.py |
| `test_L4a_log_event_masks_nested_pii_and_truncates_text` | L4-a | tests/test_logs.py |
| `test_L5a_agent_logs_tool_call_with_masked_args_ok_and_ms` | L5-a | tests/test_logs.py |
| `test_L6a_log_event_records_approval_decision_and_reason` | L6-a | tests/test_logs.py |
| `test_L7a_summarize_logs_counts_all_events_and_handles_missing_file` | L7-a | tests/test_logs.py |
| `test_L8a_cli_logs_and_last_n_print_readable_output` | L8-a | tests/test_logs.py |
| `test_R24a_agent_exposes_exact_five_tools_and_calls_store` | R24-a | tests/test_agent.py |
| `test_R25a_system_prompt_includes_policies_and_behavior_rules` | R25-a | tests/test_agent.py |
| `test_R26a_agent_remembers_same_thread_and_isolates_new_thread` | R26-a | tests/test_agent.py |
| `test_R27a_cli_chat_streams_tool_steps_handles_new_and_exit` | R27-a | tests/test_agent.py |
| `test_R28a_broken_tool_logs_error_and_chat_continues` | R28-a | tests/test_agent.py |
| `test_R29a_build_agent_uses_passed_model_only` | R29-a | tests/test_agent.py |

## 7. Risks
- **Middleware hook order:** In Feature 2, logging middleware runs `before_agent` (`message_in`), `wrap_tool_call` (`tool_call` / `error` + R28 exception recovery), and `after_agent` (`message_out`). Keeping middleware order explicit makes Feature 3's guardrail middleware easy to layer in front.
- **Tool exceptions stopping the run:** LangChain stops the agent loop on unhandled tool exceptions by default. Catching exceptions inside the `wrap_tool_call` hook (and logging `tool_call` with `ok=False` plus `error`) ensures the agent receives a safe error message and replies politely without crashing.
- **PII in nested tool arguments:** `mask_pii` only accepts strings, so `copilot/logs.py` must recursively walk dicts, lists, and tuples before writing JSON lines.
