# Plan: Frontend (Chat + Staff Panel)

- Spec: specs/06-frontend/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build a single-page vanilla HTML/CSS/JS app in `frontend/index.html` with a two-column layout: left column for Customer Chat (thread ID badge, "New Chat" button, transcript, and message form), right column for the Staff Panel (pending refund approval card, live Log Summary counters, Tickets table, and Refunds table). All requests go solely to the FastAPI backend (`POST /chat`, `POST /approve`, `GET /tickets`, `GET /refunds`, `GET /logs/summary`), keeping all API keys strictly on the backend. Verify structure, endpoints, and secret safety in `tests/test_frontend.py`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| frontend/index.html | new | Chat + Staff Panel UI communicating only with FastAPI backend (F1–F5) |
| tests/test_frontend.py | new | Unit tests verifying UI elements, API endpoints, and absence of keys/LLM URLs |

## 3. Data
- Client-side `threadId` generated per chat (`"web-" + crypto.randomUUID().slice(0, 8)` or fallback random hex).
- Backend base URL configurable in UI header (default `http://127.0.0.1:8000`).

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `sendChat()` | message input | calls `POST /chat`, renders reply or pending approval, refreshes staff panel | F1, F3, F4 |
| `submitApproval(decision)` | `"approve"` or `"reject"`, reason input | calls `POST /approve`, renders resumed reply, refreshes staff panel | F3, F4 |
| `refreshPanel()` | none | calls `GET /tickets`, `GET /refunds`, `GET /logs/summary` and updates DOM | F4 |
| `newChat()` | none | generates new `threadId`, clears transcript and pending card | F2 |

## 5. Screens
- **Left pane (Customer Chat):** Header with `threadId` and `New Chat` button, scrollable message list, input bar + Send button.
- **Right pane (Staff Panel):** Pending Refund Approval card (hidden until `approval_required`), Log Summary grid, Tickets list, Refunds list.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_F1a_frontend_has_chat_controls_and_calls_chat_endpoint` | F1-a | tests/test_frontend.py |
| `test_F2a_frontend_has_new_chat_button_and_thread_reset` | F2-a | tests/test_frontend.py |
| `test_F3a_frontend_handles_approval_required_and_posts_approve` | F3-a | tests/test_frontend.py |
| `test_F4a_frontend_fetches_tickets_refunds_and_logs_summary` | F4-a | tests/test_frontend.py |
| `test_F5a_frontend_contains_no_api_keys_or_llm_urls` | F5-a | tests/test_frontend.py |

## 7. Risks
- **CORS when opening `frontend/index.html` from `file://` or `http://127.0.0.1:5500`:** Solved by `CORSMiddleware(allow_origins=["*"])` already added in `copilot/api.py`.
