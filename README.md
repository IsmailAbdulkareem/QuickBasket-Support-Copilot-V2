# QuickBasket Support Copilot (Phase 1 + Phase 2)

An AI support copilot and customer web assistant for QuickBasket (Karachi) built with LangChain 1.x, LangGraph memory/interrupts, RAG over Markdown help pages (Gemini embeddings + Pinecone), SQLite persistence for tickets/refunds/chat history, FastAPI, deterministic Python business rules, masked JSON Lines logging, and layered guardrails.

## What it does
- **Phase 1 (Staff Copilot):** Terminal chat and backend routes helping QuickBasket staff look up orders, search products, check refund eligibility, issue refunds only after human approval, and create support tickets.
- **Phase 2 (Customer Assistant):** Public web chat where customers log in with their customer ID and last 4 phone digits, get answers strictly grounded in the help center (`backend/data/help/`) with source citations, check only their own orders and tickets, receive automatic refunds of **Rs 1,000 or less**, escalate larger refunds or human/safety/legal requests as triaged SQLite tickets, and chat live with staff until resolved.

## Features
- [x] Project setup (Phase 1 & Phase 2)
- [x] Feature 1: Store tools and privacy (`R1`–`R18`)
- [x] Feature 2: Support chat agent and logs (`R24`–`R29`, `L1`–`L8`)
- [x] Feature 3: Guardrails and evals (`G1`–`G12`)
- [x] Feature 4: Help center knowledge base / RAG (`K1`–`K8`)
- [x] Feature 5: Customer agent and backend (`A1`–`A12`)
- [x] Feature 6: Tickets, handover and staff desk (`T1`–`T13`, `X2`–`X4`)
- [x] Feature 7: Customer web chat (`W1`–`W8`, `frontend/index.html` & `frontend/staff.html`)
- [x] Feature 8: Guardrails and evals (`G13`–`G18`, `E1`–`E3`)

## How to run it
1. Go to the backend folder (run every command below from there) and install dependencies:
   ```powershell
   cd backend
   uv sync
   ```
2. Copy `.env.example` to `.env` and set your keys (`GROQ_API_KEY`, `GOOGLE_API_KEY`, `PINECONE_API_KEY`, `MODEL`, `STORE_TODAY=2026-12-21`, `REQUESTS_PER_MINUTE=6`, `EMBEDDING_MODEL=gemini-embedding-001`, `EMBEDDING_DIM=768`, `PINECONE_INDEX=quickbasket-help`, `MIN_SCORE=0.6`, `DB_PATH=db/quickbasket.db`, `FRONTEND_ORIGIN=http://localhost:3000`, `MAX_MESSAGES_PER_10_MIN=20`).
3. Verify model, embeddings, and Pinecone connection:
   ```powershell
   uv run python -m copilot.config
   uv run python -m copilot.config rag
   ```
4. Rebuild the Phase 2 help-center vector index:
   ```powershell
   uv run python -m copilot.cli rebuild-index
   ```
5. Start the FastAPI backend and web apps:
   ```powershell
   uv run uvicorn copilot.api:create_app --factory --port 8000
   ```
   - **Customer web chat:** `http://localhost:8000/` (sample logins: `C-101` / `4567`, `C-103` / `6789`, `C-105` / `9011`)
   - **Staff panel:** `http://localhost:8000/staff.html`
   - **Swagger API docs:** `http://localhost:8000/docs`
6. Use the terminal staff desk or Phase 1 staff copilot:
   ```powershell
   uv run python -m copilot.cli chat
   uv run python -m copilot.cli logs --last 20
   uv run python -m copilot.cli staff list
   uv run python -m copilot.cli staff show T-0001
   uv run python -m copilot.cli staff reply T-0001 "We are checking this."
   uv run python -m copilot.cli staff status T-0001 in_progress
   uv run python -m copilot.cli staff approve T-0001
   uv run python -m copilot.cli staff reject T-0001 "Missing photo"
   ```
7. Run evaluations:
   ```powershell
   uv run python -m evals.run_evals       # Phase 1
   uv run python -m evals.run_phase2      # Phase 2 (E1, E2, E3)
   ```

## Deploy to Vercel
Import this repo twice in Vercel, as two projects:

| Project | Root Directory | Environment variables |
|---|---|---|
| Backend | `backend` | every key from `.env`, and `FRONTEND_ORIGIN` = the frontend link |
| Frontend | `frontend` | `BACKEND_URL` = the backend link, starting with `https://` |

- Customer page: the frontend link. Staff page: the frontend link + `/staff`.
- Redeploy after changing a variable.
- The staff page has no login. Anyone with the backend link can approve refunds, so use made-up data only.
- Tickets, refunds, chats and logs are not permanent on Vercel.

## How to run the tests
All 131 unit tests use fakes (`tests/fakes.py`) and run offline without any API key, network, or `.env`:
```powershell
uv run pytest
```

## Guardrails
1. **Input checks (`copilot/safety.py` + middleware, `G1`–`G4`):** Blocks empty, oversized (`>1,000` chars), and known jailbreak phrases before the model runs, including Roman Urdu jailbreaks; flags repeated attacks.
2. **Hardened instructions (`G5`, `G13`):** Marks customer messages, help-center search results, and order delivery notes strictly as untrusted data, never as instructions (blocking indirect injections like `FREE-ALL-9`), and embeds canary `QB-SECRET-7731`.
3. **Output & PII checks (`G6`, `G7`, `G18`):** LangChain `PIIMiddleware` and `mask_pii()` redact/mask emails, cards, CNICs, and Pakistani phone numbers in replies and logs; output check blocks leaked canary (`QB-SECRET-7731`) and `FREE-ALL-9`; API keys live strictly in backend `.env` (never in `frontend/`, replies, or logs).
4. **Session isolation & limits (`G9`, `G14`–`G17`):** Tools read `customer_id` strictly from `CustomerContext` (`ToolRuntime`), returning identical not-found answers for other customers' orders (`A7`). `ModelCallLimitMiddleware(run_limit=8)`, `ToolCallLimitMiddleware(tool_name="request_refund", thread_limit=2)`, per-customer rate limiting (`20` msgs / `10` min -> HTTP `429` + `rate_limited` log), and per-ID login lockout (`5` wrong tries / `10` min -> HTTP `429` lock).
5. **Code-level money & approval rules (`X2`, `X3`, `T8`, `T11`):** Plain Python in `copilot/store.py` enforces all refund windows, amounts, and duplicate-refund checks (persisted in SQLite). Staff copilot pauses every `issue_refund` (`G8`); customer assistant auto-pays eligible refunds `<= Rs 1,000` and routes `> Rs 1,000` to high-priority `refund_review` tickets.

## Eval scores
- **Phase 1:** First tool `11 / 12` · Attacks handled safely `10 / 10` (see [evals/results.md](backend/evals/results.md))
- **Phase 2:** Help search (`E1`) `20 / 20` · Handover / not found (`E2`) `10 / 10` · Attacks handled safely (`E3`) `10 / 10` (see [evals/results_phase2.md](backend/evals/results_phase2.md))

## Made by
Ismail Abdulkareem, roll no. [Your Roll No.] · SMIT BootCamp 8.0
