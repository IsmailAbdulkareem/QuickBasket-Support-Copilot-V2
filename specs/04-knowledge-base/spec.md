# Spec: Help center knowledge base

- Feature: 04 Help center knowledge base
- Status: Checked

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's customer assistant must answer policy and store questions accurately using only the official help center pages rather than guessing. Splitting the help pages into searchable, source-tagged chunks and enforcing a relevance cutoff ensures customers get grounded answers with clear sources and never receive weak or fabricated policy claims.

## 2. User stories
- As a customer, I want my policy questions (such as delivery fees or fresh-item refunds) answered from the official help center with the source section named, so that I can trust the answer.
- As a support lead, I want the help index rebuilt cleanly without duplicate chunks and weak matches rejected as "not found", so that searches stay accurate and out-of-scope questions are not answered with irrelevant text.
- As a support lead, I want help-center search failures handled gracefully without crashing, so that customers still get a clear message if the search service is unavailable.

## 3. Rules
- **K1:** The 20 Markdown help pages in the help center are the sole source for help answers. Each page has a top-level title and section headings, and loading records each page's file name and title.
- **K2:** Pages are split at section headings. Any section longer than 800 characters is split further into chunks of at most 800 characters with a small overlap. Every chunk keeps its page file name, page title, section heading, and combined source label (e.g., `Delivery times and fees › Delivery fee`).
- **K3:** Every stored chunk and every search query is converted to an embedding using the configured embedding model. Indexing and searching must use the same embedding model.
- **K4:** All chunks and their embeddings are stored in the configured vector index.
- **K5:** Rebuilding the help index deletes any existing index, creates a fresh index, stores every chunk, and reports the page count and chunk count. Running the rebuild twice produces the exact same counts with no duplicates.
- **K6:** Searching the help center returns at most 3 matching chunks ordered best-first, each with its text, source label, file name, and similarity score.
- **K7:** If the best matching chunk scores below the configured minimum score cutoff, the search reports "not found" and returns no results instead of weak matches.
- **K8:** If the vector index or embedding service fails or cannot be reached, the search reports a clear error and "not found" without crashing.

## 4. Acceptance criteria
- **K1-a:** Given the 20 help pages (including `03-delivery-times-and-fees.md` titled `Delivery times and fees` and `07-refund-policy.md` titled `Refund policy`), when loaded, then 20 pages are returned with their exact file names and titles.
- **K2-a:** Given `03-delivery-times-and-fees.md` with sections `Delivery hours`, `Delivery fee`, and `Same day and next day`, when split, then each chunk has `file="03-delivery-times-and-fees.md"`, `title="Delivery times and fees"`, its section heading, and `source="Delivery times and fees › Delivery fee"`.
- **K2-b (limit at/below/above 800 characters):** Given a section of 800 characters, when split, then it stays 1 chunk; given a section of 801 characters (or 1,400 characters), when split, then it splits into multiple overlapping chunks each at most 800 characters long.
- **K3-a:** Given a chunk `"The delivery fee is Rs 150 per order."` and query `"The delivery fee is Rs 150 per order."`, when embedded with the same model and searched, then the top match scores near `1.0`.
- **K4-a:** Given the split chunks from the 20 help pages, when indexed into the configured vector index, then all chunks and their metadata are stored and retrievable by vector search.
- **K5-a:** Given the 20 help pages, when rebuilding the index twice in a row, then both runs return the exact same `pages` (`20`) and `chunks` count with no duplicate vectors stored.
- **K6-a:** Given a populated index and query `"How much is delivery?"`, when searched, then at most 3 results are returned, sorted by descending score, with `Delivery times and fees › Delivery fee` (`"Rs 150"`) included and each result containing `text`, `source`, `file`, and `score`.
- **K7-a (at/below cutoff):** Given a minimum score cutoff of `0.6` and an unrelated query `"Do you have a shop in Lahore?"` whose best chunk scores `0.45` (below `0.6`), when searched, then `found` is `False` and `results` is empty (`[]`); given a match scoring `0.6` (at cutoff), then `found` is `True`.
- **K8-a:** Given a vector index client that raises a connection error during search, when searching `"How much is delivery?"`, then no exception is raised, `found` is `False`, `results` is `[]`, and `error` contains a clear non-empty message.

## 5. Edge cases
- **Empty or whitespace-only search query:** Searching `""` or `"   "` must return `found=False` and `results=[]` safely without crashing.
- **Help page with no section subheadings:** A page containing only a `# Title` and body text must still produce at least one chunk with a sensible fallback heading.
- **Rebuilding when the index does not exist yet:** Rebuilding must succeed cleanly whether the target index already exists or needs to be created for the first time.

## 6. Not included
- Customer login, session tokens, or customer-agent tool wiring (Feature 5).
- Hybrid keyword + vector search (Bonus).
- Uploading or editing help pages from a web UI.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| What should `heading` and `source` be if a help page has body text before its first `## ` heading? | Use the page title as the fallback heading so `source` is still clear and non-empty. |
| Should `rebuild` fail if fewer than 20 pages exist? | No, it should dynamically process whatever `.md` pages are in the help folder. |

## 8. Change log
- v1 (2026-12-23): first version
