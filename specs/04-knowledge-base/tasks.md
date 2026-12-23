# Tasks: Help center knowledge base

- Plan: specs/04-knowledge-base/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (K1–K8): Write failing knowledge base tests (`test_K1`–`test_K8`) | Files: tests/test_knowledge.py | Done when: `uv run pytest tests/test_knowledge.py` runs and fails
- [x] 2 (K1, K2): Implement `load_help_pages` and `split_pages` | Files: copilot/knowledge.py | Done when: `uv run pytest tests/test_knowledge.py -k "K1 or K2"` passes
- [ ] 3 (K3–K8): Implement `build_index` and `HelpSearch` | Files: copilot/knowledge.py | Done when: `uv run pytest tests/test_knowledge.py` passes (all 9 tests)
- [ ] 4 (K5): Add `rebuild-index` subcommand to `copilot/cli.py` | Files: copilot/cli.py | Done when: `uv run pytest` passes and `rebuild-index` invokes `build_index`
- [ ] Last (K1–K8): Run `uv run pytest`, set `specs/04-knowledge-base/spec.md` status to `Done`, commit | Files: specs/04-knowledge-base/spec.md | Done when: all tests are green
