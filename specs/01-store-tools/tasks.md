# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (R4, R5): Write failing PII masking tests (`test_R5a`) | Files: tests/test_store.py | Done when: `uv run pytest tests/test_store.py -k test_R5a` runs and fails
- [x] 2 (R4, R5): Implement `mask_pii(text)` | Files: copilot/safety.py | Done when: `uv run pytest tests/test_store.py -k test_R5a` passes
- [x] 3 (R1, R2, R3, R4, R6): Write failing order lookup and product search tests (`test_R1a`–`test_R6b`) | Files: tests/test_store.py | Done when: `uv run pytest tests/test_store.py -k "R1 or R2 or R3 or R4 or R6"` runs and fails
- [x] 4 (R1, R2, R3, R4, R6): Implement `normalize_order_id`, `Store` init, `get_order`, and `find_products` | Files: copilot/store.py | Done when: `uv run pytest tests/test_store.py -k "R1 or R2 or R3 or R4 or R6"` passes
- [x] 5 (R7, R8, R9, R10, R11, R12, R13, R14): Write failing refund check and issue tests (`test_R7a`–`test_R14a`) | Files: tests/test_store.py | Done when: `uv run pytest tests/test_store.py -k "R7 or R8 or R9 or R10 or R11 or R12 or R13 or R14"` runs and fails
- [x] 6 (R7, R8, R9, R10, R11, R12, R13, R14): Implement `check_refund`, `issue_refund`, and `list_refunds` | Files: copilot/store.py | Done when: `uv run pytest tests/test_store.py -k "R7 or R8 or R9 or R10 or R11 or R12 or R13 or R14"` passes
- [x] 7 (R15, R16, R17, R18): Write failing ticket and store-isolation tests (`test_R15a`–`test_R18a`) | Files: tests/test_store.py | Done when: `uv run pytest tests/test_store.py -k "R15 or R16 or R17 or R18"` runs and fails
- [x] 8 (R15, R16, R17, R18): Implement `create_ticket` and `list_tickets` | Files: copilot/store.py | Done when: `uv run pytest tests/test_store.py -k "R15 or R16 or R17 or R18"` passes
- [x] Last (R1–R18): Run `uv run pytest`, set `specs/01-store-tools/spec.md` status to `Done` | Files: specs/01-store-tools/spec.md | Done when: all tests are green
