# Plan: Help center knowledge base

- Spec: specs/04-knowledge-base/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build the RAG pipeline in `copilot/knowledge.py` using LangChain `Document`, `MarkdownHeaderTextSplitter` (splitting on `## `), and `RecursiveCharacterTextSplitter` (splitting chunks > `max_chars` with overlap, from `langchain-text-splitters`, never `langchain-community`). Store and query chunk embeddings in Pinecone (`build_index` and `HelpSearch`), using the injected `client` and `embeddings` so unit tests use `fake_pinecone()` and `fake_embeddings()`. Add the `rebuild-index` subcommand in `copilot/cli.py`. Follow tests-first development in `tests/test_knowledge.py`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/knowledge.py | new | `load_help_pages`, `split_pages`, `build_index`, and `HelpSearch` (K1–K8) |
| copilot/cli.py | changed | Add `rebuild-index` CLI subcommand calling `build_index` (K5) |
| tests/test_knowledge.py | new | 9 offline unit tests for `K1`–`K8` using `fake_embeddings()` and `fake_pinecone()` |

## 3. Data
```python
# Chunk Document metadata
{
    "file": "03-delivery-times-and-fees.md",
    "title": "Delivery times and fees",
    "heading": "Delivery fee",
    "source": "Delivery times and fees › Delivery fee",
}

# HelpSearch.search(query) return shape
{
    "found": True,
    "results": [
        {
            "text": "The delivery fee is Rs 150 per order...",
            "source": "Delivery times and fees › Delivery fee",
            "file": "03-delivery-times-and-fees.md",
            "score": 0.91,
        }
    ],
    "error": None,
}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `load_help_pages(folder="data/help")` | `folder: str \| Path` | `list[Document]` with `file` and `title` metadata | K1 |
| `split_pages(pages, max_chars=800)` | `pages: list[Document]`, `max_chars: int` | `list[Document]` with `file`, `title`, `heading`, `source` | K2 |
| `build_index(client, embeddings, index_name="quickbasket-help", folder="data/help")` | Pinecone client, embeddings, index name, folder | `{"pages": int, "chunks": int}` | K3–K5 |
| `HelpSearch(client, embeddings, index_name="quickbasket-help", min_score=0.6)` | Pinecone client, embeddings, index name, cutoff | search instance | K3, K6–K8 |
| `HelpSearch.search(query)` | `query: str` | `{"found": bool, "results": list[dict], "error": str \| None}` | K6–K8 |
| `main(["rebuild-index"])` | CLI subcommand | prints pages and chunks counts | K5 |

## 5. Screens
None (library + `uv run python -m copilot.cli rebuild-index` terminal command).

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_K1_load_help_pages_reads_20_pages_with_titles` | K1-a | tests/test_knowledge.py |
| `test_K2a_split_pages_preserves_metadata_and_source` | K2-a | tests/test_knowledge.py |
| `test_K2b_split_pages_respects_800_char_limit_with_overlap` | K2-b | tests/test_knowledge.py |
| `test_K3_same_embeddings_score_near_one` | K3-a | tests/test_knowledge.py |
| `test_K4_build_index_stores_all_chunks_for_search` | K4-a | tests/test_knowledge.py |
| `test_K5_rebuild_twice_produces_same_counts_no_duplicates` | K5-a | tests/test_knowledge.py |
| `test_K6_search_returns_top_3_with_source_and_score` | K6-a | tests/test_knowledge.py |
| `test_K7_low_score_is_not_found` | K7-a | tests/test_knowledge.py |
| `test_K8_pinecone_failure_returns_error_without_crashing` | K8-a | tests/test_knowledge.py |

## 7. Risks
- **Pinecone index readiness on rebuild:** `delete_index` + `create_index` on real Pinecone Serverless (`ServerlessSpec(cloud=..., region=...)`) may take a moment to become ready; poll/wait briefly when `describe_index` isn't ready yet, while keeping `fake_pinecone()` fast.
- **Deterministic chunk IDs & batching:** Upsert in batches (e.g. 50) with clean IDs (`f"{file}#{i}"`) so rebuilds are reliable and idempotent.
