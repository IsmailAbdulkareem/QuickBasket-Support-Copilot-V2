# Plan: Backend API (FastAPI)

- Spec: specs/05-backend-api/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Create `copilot/api.py` exposing `create_app(model=None, store=None, log_path="logs/copilot.jsonl")` returning a FastAPI app with CORS enabled, Pydantic request schemas (`ChatRequest`, `ApproveRequest`), and the 5 required endpoints (`POST /chat`, `POST /approve`, `GET /tickets`, `GET /refunds`, `GET /logs/summary`). Reuse `build_agent`, `Store`, `log_event`, and `summarize_logs` so all guardrails, memory, and masked logging behave identically to the terminal CLI. Keep a module-level `app` factory hook (`get_app()`) or `uvicorn copilot.api:create_app --factory` for serving without creating a model at import time.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| pyproject.toml, uv.lock | changed | Add `fastapi`, `uvicorn`, and dev `httpx` |
| copilot/api.py | new | FastAPI `create_app(...)` and endpoints `/chat`, `/approve`, `/tickets`, `/refunds`, `/logs/summary` (B1–B6) |
| tests/test_api.py | new | API tests using FastAPI `TestClient` and `FakeChatModel` |

## 3. Data
```python
# POST /chat response when ok:
{"status": "ok", "thread_id": "web-1", "reply": "Order QB-1005 is out for delivery."}

# POST /chat response when approval is required:
{
    "status": "approval_required",
    "thread_id": "web-1",
    "pending": [{"name": "issue_refund", "args": {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}}],
}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `create_app(model=None, store=None, log_path="logs/copilot.jsonl")` | optional `model`, `store`, `log_path` | configured `FastAPI` app | B1–B6 |
| `chat(req: ChatRequest)` | `thread_id`, `message` | `status` (`ok` or `approval_required`), `reply` or `pending` | B1 |
| `approve(req: ApproveRequest)` | `thread_id`, `decision`, `reason` | logs `approval`, resumes agent, returns `status` and `reply`/`pending` | B2 |
| `get_tickets()` / `get_refunds()` / `get_logs_summary()` | none | JSON lists / summary dict | B3–B5 |

## 5. Screens
None (JSON HTTP API consumed by Bonus 4 Frontend).

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_B1a_post_chat_returns_reply` | B1-a | tests/test_api.py |
| `test_B1b_post_chat_blocks_jailbreak_without_calling_model` | B1-b | tests/test_api.py |
| `test_B2a_post_chat_pauses_and_approve_records_refund` | B2-a | tests/test_api.py |
| `test_B2b_post_approve_reject_skips_refund_and_logs` | B2-b | tests/test_api.py |
| `test_B3a_get_tickets_returns_created_tickets` | B3-a | tests/test_api.py |
| `test_B5a_get_logs_summary_returns_counts` | B5-a | tests/test_api.py |

## 7. Risks
- **Model creation at import time:** Never instantiate `get_model()` at module import time in `copilot/api.py` so `tests/test_api.py` runs without `.env`.
