"""Help center knowledge base loading, chunking, indexing, and search (K1 to K8)."""

from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter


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
    """Rebuild the Pinecone index from help pages (implemented in Task 3)."""
    raise NotImplementedError("Implemented in Task 3")


class HelpSearch:
    """Search the Pinecone help-center index (implemented in Task 3)."""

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
        """Search help chunks (implemented in Task 3)."""
        raise NotImplementedError("Implemented in Task 3")
