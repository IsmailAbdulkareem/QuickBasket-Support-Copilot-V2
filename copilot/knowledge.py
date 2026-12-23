"""Help center knowledge base loading, chunking, indexing, and search (K1 to K8)."""

import os
from pathlib import Path
import time
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from pinecone import ServerlessSpec


def _extract_title(text: str, fallback: str) -> str:
    """Return the first Markdown H1 title or fallback string."""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback


def _strip_h1(text: str) -> str:
    """Remove the top-level '# Title' line so header splitting focuses on '##' sections."""
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        if line.strip().startswith("# "):
            remaining = lines[:idx] + lines[idx + 1 :]
            return "\n".join(remaining).lstrip("\n")
    return text


def load_help_pages(folder: str | Path = "data/help") -> list[Document]:
    """Load all Markdown help pages from `folder` with `file` and `title` metadata (K1)."""
    base = Path(folder)
    pages: list[Document] = []
    for path in sorted(base.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title = _extract_title(text, fallback=path.stem)
        pages.append(
            Document(
                page_content=text,
                metadata={"file": path.name, "title": title},
            )
        )
    return pages


def split_pages(pages: list[Document], max_chars: int = 800) -> list[Document]:
    """Split help pages at '##' headings and enforce `max_chars` with overlap (K2)."""
    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("##", "heading")],
        strip_headers=True,
    )
    overlap = min(100, max(0, max_chars // 5))
    size_splitter = RecursiveCharacterTextSplitter(
        chunk_size=max_chars,
        chunk_overlap=overlap,
    )

    chunks: list[Document] = []
    for page in pages:
        file_name = str(page.metadata.get("file", ""))
        title = str(page.metadata.get("title", "")) or _extract_title(page.page_content, file_name)
        body = _strip_h1(page.page_content)
        sections = header_splitter.split_text(body)
        if not sections and body.strip():
            sections = [Document(page_content=body.strip(), metadata={})]

        for section in sections:
            content = section.page_content.strip()
            if not content:
                continue
            heading = str(section.metadata.get("heading", "")).strip() or title
            source = f"{title} › {heading}"
            meta = {
                "file": file_name,
                "title": title,
                "heading": heading,
                "source": source,
            }
            if len(content) <= max_chars:
                chunks.append(Document(page_content=content, metadata=meta))
            else:
                for piece in size_splitter.split_text(content):
                    chunks.append(Document(page_content=piece, metadata=dict(meta)))
    return chunks


def build_index(
    client: Any,
    embeddings: Embeddings,
    index_name: str = "quickbasket-help",
    folder: str | Path = "data/help",
) -> dict[str, int]:
    """Delete and recreate the Pinecone index, then store all chunked help pages (K3-K5)."""
    pages = load_help_pages(folder)
    chunks = split_pages(pages, max_chars=800)

    texts = [chunk.page_content for chunk in chunks]
    vectors = embeddings.embed_documents(texts) if texts else []
    dimension = len(vectors[0]) if vectors else int(os.getenv("EMBEDDING_DIM", "768"))

    existing = set(client.list_indexes().names())
    if index_name in existing:
        client.delete_index(index_name)
        if hasattr(client, "describe_index"):
            for _ in range(30):
                if index_name not in set(client.list_indexes().names()):
                    break
                time.sleep(0.5)

    cloud = os.getenv("PINECONE_CLOUD", "aws").strip() or "aws"
    region = os.getenv("PINECONE_REGION", "us-east-1").strip() or "us-east-1"
    client.create_index(
        name=index_name,
        dimension=dimension,
        metric="cosine",
        spec=ServerlessSpec(cloud=cloud, region=region),
    )

    if hasattr(client, "describe_index"):
        for _ in range(30):
            desc = client.describe_index(index_name)
            status = desc.get("status", {}) if isinstance(desc, dict) else getattr(desc, "status", {})
            ready = status.get("ready") if isinstance(status, dict) else getattr(status, "ready", False)
            if ready:
                break
            time.sleep(0.5)

    index = client.Index(index_name)
    batch_size = 50
    records = [
        {
            "id": f"{chunk.metadata.get('file', 'page')}#{idx}",
            "values": [float(v) for v in vec],
            "metadata": {**chunk.metadata, "text": chunk.page_content},
        }
        for idx, (chunk, vec) in enumerate(zip(chunks, vectors, strict=False))
    ]
    for start in range(0, len(records), batch_size):
        index.upsert(vectors=records[start : start + batch_size])

    return {"pages": len(pages), "chunks": len(chunks)}


class HelpSearch:
    """Search the Pinecone help-center index with a minimum similarity score cutoff (K6-K8)."""

    def __init__(
        self,
        client: Any,
        embeddings: Embeddings,
        index_name: str = "quickbasket-help",
        min_score: float = 0.6,
    ) -> None:
        self.client = client
        self.embeddings = embeddings
        self.index_name = index_name
        self.min_score = min_score

    def search(self, query: str) -> dict[str, Any]:
        """Return up to 3 matching help chunks, or found=False below cutoff / on error."""
        if not isinstance(query, str) or not query.strip():
            return {"found": False, "results": [], "error": None}

        try:
            query_vec = [float(v) for v in self.embeddings.embed_query(query)]
            index = self.client.Index(self.index_name)
            response = index.query(vector=query_vec, top_k=3, include_metadata=True)
            matches = (
                response.get("matches", [])
                if isinstance(response, dict)
                else getattr(response, "matches", []) or []
            )

            results: list[dict[str, Any]] = []
            for match in matches:
                score = float(match["score"] if isinstance(match, dict) else match.score)
                raw_meta = (
                    match.get("metadata")
                    if isinstance(match, dict)
                    else getattr(match, "metadata", None)
                )
                meta = dict(raw_meta or {})
                results.append(
                    {
                        "text": str(meta.get("text", "")),
                        "source": str(meta.get("source", "")),
                        "file": str(meta.get("file", "")),
                        "score": score,
                    }
                )

            results.sort(key=lambda item: item["score"], reverse=True)
            results = results[:3]

            if not results or results[0]["score"] < self.min_score:
                return {"found": False, "results": [], "error": None}

            return {"found": True, "results": results, "error": None}
        except Exception as exc:
            return {
                "found": False,
                "results": [],
                "error": f"Help center unavailable: {exc}",
            }
