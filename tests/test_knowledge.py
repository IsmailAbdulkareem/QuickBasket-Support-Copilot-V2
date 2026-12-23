"""Unit tests for Feature 4: Help center knowledge base (K1 to K8)."""

from langchain_core.documents import Document

from copilot.knowledge import HelpSearch, build_index, load_help_pages, split_pages
from tests.fakes import fake_embeddings, fake_pinecone


def test_K1_load_help_pages_reads_20_pages_with_titles() -> None:
    """K1-a: load_help_pages loads all 20 markdown help pages with file and title metadata."""
    pages = load_help_pages("data/help")

    assert len(pages) == 20
    by_file = {p.metadata["file"]: p for p in pages}
    assert by_file["03-delivery-times-and-fees.md"].metadata["title"] == "Delivery times and fees"
    assert by_file["07-refund-policy.md"].metadata["title"] == "Refund policy"


def test_K2a_split_pages_preserves_metadata_and_source() -> None:
    """K2-a: split_pages splits at ## headings and sets file, title, heading, and source."""
    pages = load_help_pages("data/help")
    delivery = [p for p in pages if p.metadata["file"] == "03-delivery-times-and-fees.md"]

    chunks = split_pages(delivery, max_chars=800)
    headings = {c.metadata["heading"] for c in chunks}
    sources = {c.metadata["source"] for c in chunks}

    assert {"Delivery hours", "Delivery fee", "Same day and next day"} <= headings
    assert "Delivery times and fees › Delivery fee" in sources
    assert all(c.metadata["file"] == "03-delivery-times-and-fees.md" for c in chunks)
    assert all(c.metadata["title"] == "Delivery times and fees" for c in chunks)


def test_K2b_split_pages_respects_800_char_limit_with_overlap() -> None:
    """K2-b: Sections <= 800 chars stay 1 chunk; > 800 chars split into <= 800-char chunks."""
    at_limit = Document(
        page_content="# Test Page\n\n## Exact\n" + ("a" * 800),
        metadata={"file": "test.md", "title": "Test Page"},
    )
    over_limit = Document(
        page_content="# Test Page\n\n## Long\n" + ("word " * 280),
        metadata={"file": "test.md", "title": "Test Page"},
    )

    chunks_at = split_pages([at_limit], max_chars=800)
    chunks_over = split_pages([over_limit], max_chars=800)

    assert len(chunks_at) == 1
    assert len(chunks_at[0].page_content) <= 800
    assert len(chunks_over) >= 2
    assert all(len(c.page_content) <= 800 for c in chunks_over)


def test_K3_same_embeddings_score_near_one() -> None:
    """K3-a: Indexing and searching with the same embedding model scores exact matches near 1.0."""
    emb = fake_embeddings()
    pc = fake_pinecone()
    doc = Document(
        page_content="# Delivery times and fees\n\n## Delivery fee\nThe delivery fee is Rs 150 per order.",
        metadata={"file": "03-delivery-times-and-fees.md", "title": "Delivery times and fees"},
    )
    chunks = split_pages([doc], max_chars=800)

    pc.create_index("quickbasket-help", dimension=64, metric="cosine")
    idx = pc.Index("quickbasket-help")
    idx.upsert(
        vectors=[
            {
                "id": "c0",
                "values": emb.embed_query(chunks[0].page_content),
                "metadata": {**chunks[0].metadata, "text": chunks[0].page_content},
            }
        ]
    )

    searcher = HelpSearch(pc, emb, index_name="quickbasket-help", min_score=0.6)
    res = searcher.search(chunks[0].page_content)
    assert res["found"] is True
    assert res["results"][0]["score"] >= 0.99


def test_K4_build_index_stores_all_chunks_for_search() -> None:
    """K4-a: build_index indexes all 20 help pages into Pinecone and makes them searchable."""
    emb = fake_embeddings()
    pc = fake_pinecone()

    counts = build_index(pc, emb, index_name="quickbasket-help", folder="data/help")
    assert counts["pages"] == 20
    assert counts["chunks"] >= 20

    stats = pc.Index("quickbasket-help").describe_index_stats()
    assert stats["total_vector_count"] == counts["chunks"]


def test_K5_rebuild_twice_produces_same_counts_no_duplicates() -> None:
    """K5-a: Rebuilding twice returns identical page/chunk counts and no duplicate vectors."""
    emb = fake_embeddings()
    pc = fake_pinecone()

    first = build_index(pc, emb, index_name="quickbasket-help", folder="data/help")
    second = build_index(pc, emb, index_name="quickbasket-help", folder="data/help")

    assert first == second
    stats = pc.Index("quickbasket-help").describe_index_stats()
    assert stats["total_vector_count"] == second["chunks"]


def test_K6_search_returns_top_3_with_source_and_score() -> None:
    """K6-a: HelpSearch.search returns at most 3 chunks sorted best-first with text, source, file, score."""
    emb = fake_embeddings()
    pc = fake_pinecone()
    build_index(pc, emb, index_name="quickbasket-help", folder="data/help")

    pages = load_help_pages("data/help")
    delivery = [p for p in pages if p.metadata["file"] == "03-delivery-times-and-fees.md"]
    fee_chunk = [c for c in split_pages(delivery) if c.metadata["heading"] == "Delivery fee"][0]

    searcher = HelpSearch(pc, emb, index_name="quickbasket-help", min_score=0.6)
    res = searcher.search(fee_chunk.page_content)

    assert res["found"] is True
    assert res["error"] is None
    assert 1 <= len(res["results"]) <= 3
    top = res["results"][0]
    assert top["source"] == "Delivery times and fees › Delivery fee"
    assert top["file"] == "03-delivery-times-and-fees.md"
    assert "Rs 150" in top["text"]
    assert isinstance(top["score"], float)


def test_K7_low_score_is_not_found() -> None:
    """K7-a: When best score is below min_score, search returns found=False and results=[]."""
    emb = fake_embeddings()
    pc = fake_pinecone()
    build_index(pc, emb, index_name="quickbasket-help", folder="data/help")

    searcher = HelpSearch(pc, emb, index_name="quickbasket-help", min_score=0.95)
    res = searcher.search("Do you have a shop in Lahore?")

    assert res["found"] is False
    assert res["results"] == []
    assert res["error"] is None
    assert searcher.search("")["found"] is False
    assert searcher.search("   ")["results"] == []


def test_K8_pinecone_failure_returns_error_without_crashing() -> None:
    """K8-a: If Pinecone raises an error, HelpSearch.search returns found=False and an error message."""

    class _BrokenPinecone:
        def Index(self, name: str) -> object:
            raise RuntimeError("Pinecone unreachable")

    searcher = HelpSearch(_BrokenPinecone(), fake_embeddings(), index_name="quickbasket-help")
    res = searcher.search("How much is delivery?")

    assert res["found"] is False
    assert res["results"] == []
    assert res["error"] is not None
    assert "Pinecone" in res["error"] or "unreachable" in res["error"]


def test_K5b_cli_rebuild_index_invokes_build_index(monkeypatch: object, capsys: object) -> None:
    """K5-b: CLI rebuild-index builds the help index and prints pages and chunks."""
    import copilot.cli as cli_mod

    pc = fake_pinecone()
    emb = fake_embeddings()
    monkeypatch.setattr(cli_mod, "get_vector_client", lambda: pc)  # type: ignore[attr-defined]
    monkeypatch.setattr(cli_mod, "get_embeddings", lambda: emb)  # type: ignore[attr-defined]

    exit_code = cli_mod.main(["rebuild-index"])
    out = capsys.readouterr().out  # type: ignore[attr-defined]
    assert exit_code == 0
    assert "20 pages" in out
    assert "chunks" in out
