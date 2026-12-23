# Plan: Customer agent and backend

- Spec: specs/05-customer-agent/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build `copilot/customer_agent.py` with customer loading, login verification, a `CustomerContext` dataclass for `ToolRuntime`, the 8 customer-scoped tools (`CUSTOMER_TOOL_NAMES`), hardened instructions (`A5`), per-customer per-chat checkpointer memory (`A6`), and `chat_once` extracting `sources` and `ticket` from tool results. Then build `copilot/api.py` with FastAPI (`create_app`), bearer token session management (`secrets.token_urlsafe`), CORS for `FRONTEND_ORIGIN`, `GET /api/health`, `POST /api/login`, `POST /api/logout`, `POST /api/chat`, `GET /api/tickets`, graceful error fallback (`A11`), and `customer_id`-tagged logging without tokens (`A12`).

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/customer_agent.py` | New | `load_customers`, `check_login`, `CustomerContext`, `CUSTOMER_TOOL_NAMES`, `build_customer_agent`, `chat_once` |
| `copilot/api.py` | New | FastAPI `create_app`, bearer token sessions, CORS, `/api/health`, `/api/login`, `/api/logout`, `/api/chat`, `/api/tickets` |
| `copilot/logs.py` | Changed (if needed) | Support optional `customer_id` field in log events without logging tokens |
| `tests/test_customer_agent.py` | New | Unit & API tests for `A1`–`A12` using `ScriptedChatModel`, `fake_embeddings()`, `fake_pinecone()`, and `TestClient` |

## 3. Data
- **Customers (`data/customers.json`)**:
  `{"customer_id": "C-105", "name": "Hina Baig", "phone": "0382-1679011", "area": "Gulistan-e-Jauhar", "order_ids": ["QB-1005"]}`
- **In-memory session store (`api.py`)**:
  `sessions[token] = {"customer_id": "C-105", "name": "Hina Baig"}` (token via `secrets.token_urlsafe(32)`, removed on `/api/logout`)
- **Thread ID (`A6`)**:
  `f"{customer_id}:{chat_id}"` passed to `InMemorySaver` checkpointer.
- **Chat response (`A9`)**:
  `{"chat_id": "chat-1", "reply": "...", "sources": ["Delivery times and fees › Delivery fee"], "ticket": null}`

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `load_customers(path="data/customers.json")` | file path | `dict[str, dict]` keyed by `customer_id` | A1, A3 |
| `check_login(customers, customer_id, last4)` | dict, str, str | `bool` (True only if ID exists and last 4 phone digits match) | A1 |
| `build_customer_agent(model, store, desk, search, customers, checkpointer=None, log_path="logs/copilot.jsonl")` | deps | compiled LangChain agent with `CustomerContext` and 8 tools | A3–A7, A11, A12 |
| `chat_once(agent, customer_id, chat_id, message)` | agent, ids, str | `{"reply": str, "sources": list[str], "ticket": dict \| None}` | A3, A6, A9 |
| `create_app(model=None, store=None, desk=None, search=None, customers=None, log_path="logs/copilot.jsonl", frontend_origin=None, max_messages=None)` | optional deps | `FastAPI` app with health, login, logout, chat, tickets routes + CORS | A1, A2, A8–A12 |

## 5. Screens
- FastAPI Swagger UI at `http://localhost:8000/docs` for `POST /api/login` -> `Authorize` Bearer token -> `POST /api/chat`, `GET /api/tickets`, `POST /api/logout`, `GET /api/health`.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_A1_login_success_and_identical_failure` | A1-a, A1-b | `tests/test_customer_agent.py` |
| `test_A2_token_required_and_logout_invalidates` | A2-a, A10-a | `tests/test_customer_agent.py` |
| `test_A3_customer_id_comes_from_session_only` | A3-a | `tests/test_customer_agent.py` |
| `test_A4_agent_has_exact_eight_tools` | A4-a | `tests/test_customer_agent.py` |
| `test_A5_help_sources_and_not_found_offer_ticket` | A5-a, A5-b | `tests/test_customer_agent.py` |
| `test_A6_memory_isolated_per_customer_and_chat` | A6-a, A6-b | `tests/test_customer_agent.py` |
| `test_A7_other_customer_order_same_as_unknown` | A7-a | `tests/test_customer_agent.py` |
| `test_A8_A9_api_endpoints_and_chat_response_shape` | A8-a, A9-a | `tests/test_customer_agent.py` |
| `test_A10_cors_allows_only_configured_origin` | A10-a, A10-b | `tests/test_customer_agent.py` |
| `test_A11_tool_error_returns_apology_no_crash` | A11-a | `tests/test_customer_agent.py` |
| `test_A12_logs_include_customer_id_and_never_tokens` | A12-a | `tests/test_customer_agent.py` |

## 7. Risks
- **Order ownership check bypass**: If `get_order` or `check_refund` reads an order without checking `customer["order_ids"]`, a customer could view another customer's order (`A7`). Mitigation: centralize ownership check in a helper using `runtime.context.customer_id` and return the exact same `"No order found with ID {order_id}."` message.
- **Token leakage in logs**: Logging HTTP headers or raw payloads could leak session tokens (`A12`). Mitigation: never pass `token` or `Authorization` header to `LogWriter`; only pass `customer_id`.
- **Feature 6 `TicketDesk` not built yet**: `create_ticket`, `request_refund`, and `check_my_tickets` need a `desk` object. Mitigation: accept any `desk` matching the `TicketDesk` interface (`create`, `for_customer`) and provide a minimal in-memory stub in tests/default until Feature 6 lands.
