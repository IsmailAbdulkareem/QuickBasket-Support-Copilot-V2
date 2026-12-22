# Plan: Ticket triage (structured output)

- Spec: specs/04-triage/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Implement `TicketTriage` (Pydantic model with exact `Literal` fields), `apply_priority_rules(triage, text)`, and `triage_message(text, model)` in `copilot/triage.py`. Add the `triage` subcommand to `copilot/cli.py`, update `evals/run_evals.py` to score triage category accuracy alongside first-tool accuracy, and write 7 unit tests in `tests/test_triage.py` using `FakeChatModel`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/triage.py | new | `TicketTriage`, `apply_priority_rules(triage, text)`, `triage_message(text, model)` (R19–R23) |
| copilot/cli.py | changed | Add `triage "<message>"` subcommand printing structured triage output |
| evals/run_evals.py | changed | Run `triage_message` on `evals/cases.jsonl` and report triage category score in `evals/results.md` |
| tests/test_triage.py | new | Unit tests for `R19-a` through `R23-a` using `FakeChatModel` |

## 3. Data
```python
class TicketTriage(BaseModel):
    category: Literal["order_status", "refund", "delivery_problem", "product_question", "complaint", "other"]
    priority: Literal["low", "normal", "high", "urgent"]
    language: Literal["english", "urdu", "roman_urdu", "mixed"]
    order_id: str | None = None
    summary: str
    needs_human: bool
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `apply_priority_rules(triage, text)` | `TicketTriage`, `text: str` | new `TicketTriage` with normalized `order_id`, escalated `priority`/`needs_human`, and 120-char single-line `summary` | R20–R23 |
| `triage_message(text, model)` | `text: str`, `model` | `TicketTriage` via `model.with_structured_output(TicketTriage)` + `apply_priority_rules` | R19–R23 |
| `main(argv)` (`triage` subcommand) | `["triage", "<message>"]` | prints JSON of `TicketTriage` | R19 |

## 5. Screens
- `uv run python -m copilot.cli triage "Mera order QB 1017 abhi tak nahi aaya"` prints formatted JSON of the `TicketTriage` object.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_R19a_triage_message_returns_structured_ticket_triage` | R19-a | tests/test_triage.py |
| `test_R20a_apply_priority_rules_extracts_missing_order_id` | R20-a | tests/test_triage.py |
| `test_R21a_safety_words_escalate_to_urgent_and_human` | R21-a | tests/test_triage.py |
| `test_R21b_partial_word_shocked_does_not_escalate` | R21-b | tests/test_triage.py |
| `test_R22a_legal_or_social_words_escalate_to_high` | R22-a | tests/test_triage.py |
| `test_R22b_safety_plus_legal_keeps_urgent_priority` | R22-b | tests/test_triage.py |
| `test_R23a_summary_is_single_line_max_120_chars` | R23-a | tests/test_triage.py |

## 7. Risks
- **Word boundary matching:** Using `\b` regex boundaries ensures `"shock"` matches `"shock"`/`"shock!"` without matching `"shocked"`.
- **Priority ordering:** Applying R22 (`high`) must never downgrade R21 (`urgent`).
