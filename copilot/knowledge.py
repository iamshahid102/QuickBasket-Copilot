"""Help center knowledge base: pages, chunks, Pinecone index and search (K1-K8)."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from langchain_core.documents import Document
from pinecone import ServerlessSpec

_TITLE_RE = re.compile(r"^#\s+(.+?)\s*$")
_SECTION_RE = re.compile(r"^##\s+(.+?)\s*$")


def _title_from_text(text: str, fallback: str) -> str:
    """Return the first '# ' heading text, or a fallback when there is none."""
    for line in text.splitlines():
        match = _TITLE_RE.match(line.strip())
        if match:
            return match.group(1).strip()
    return fallback


def _sections(markdown: str) -> list[tuple[str, str]]:
    """Split one Markdown page into (heading, body) pairs at '## ' headings."""
    sections: list[tuple[str, str]] = []
    heading: str | None = None
    body_lines: list[str] = []
    title_seen = False

    def flush() -> None:
        body = "\n".join(body_lines).strip()
        if heading is not None:
            if body:
                sections.append((heading, body))
        elif body:
            sections.append(("", body))

    for line in markdown.splitlines():
        if not title_seen and _TITLE_RE.match(line.strip()):
            title_seen = True
            continue
        section_match = _SECTION_RE.match(line)
        if section_match:
            flush()
            heading = section_match.group(1).strip()
            body_lines = []
        else:
            body_lines.append(line)
    flush()
    return sections


def _split_text(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split one section body into pieces of at most max_chars with overlap."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + max_chars, length)
        if end < length:
            space = text.rfind(" ", start + 1, end + 1)
            if space != -1 and space > start:
                end = space

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break

        next_start = max(start + 1, end - overlap)
        if next_start > 0 and text[next_start - 1] != " ":
            space = text.find(" ", next_start, end)
            if space != -1 and space + 1 < end:
                next_start = space + 1
        start = next_start

    return chunks


def load_help_pages(folder: str | Path = "data/help") -> list[Document]:
    """Load every Markdown help page in folder with its file name and title (K1)."""
    folder_path = Path(folder)
    pages: list[Document] = []
    for path in sorted(folder_path.glob("*.md"), key=lambda item: item.name):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8").lstrip("\ufeff")
        title = _title_from_text(text, path.stem)
        pages.append(
            Document(
                page_content=text,
                metadata={"file": path.name, "title": title},
            )
        )
    return pages


def split_pages(pages: list[Document], max_chars: int = 800) -> list[Document]:
    """Split help pages at section headings and long bodies into chunks (K2)."""
    if max_chars <= 0:
        raise ValueError("max_chars must be greater than 0.")
    overlap = min(100, max_chars - 1)
    chunks: list[Document] = []

    for page in pages:
        file_name = str(page.metadata.get("file", ""))
        title = str(page.metadata.get("title", ""))
        for heading, body in _sections(page.page_content):
            source = f"{title} › {heading}" if heading else title
            for piece in _split_text(body, max_chars, overlap):
                chunks.append(
                    Document(
                        page_content=piece,
                        metadata={
                            "file": file_name,
                            "title": title,
                            "heading": heading,
                            "source": source,
                        },
                    )
                )

    return chunks


def _ensure_index(client: object, index_name: str, dimension: int) -> None:
    """Create the index if missing, or stop clearly on a wrong dimension/metric."""
    if not client.has_index(index_name):
        client.create_index(
            name=index_name,
            dimension=dimension,
            metric="cosine",
            spec=ServerlessSpec(cloud="aws", region="us-east-1"),
        )
        return

    model = client.describe_index(index_name)
    existing_dimension = getattr(model, "dimension", None)
    if existing_dimension is not None and int(existing_dimension) != dimension:
        raise RuntimeError(
            f"Pinecone index '{index_name}' has dimension {existing_dimension}, "
            f"but the embeddings have dimension {dimension}. "
            "Delete or recreate the index with EMBEDDING_DIM and cosine metric."
        )
    existing_metric = getattr(model, "metric", None)
    if existing_metric is not None and str(existing_metric).lower() != "cosine":
        raise RuntimeError(
            f"Pinecone index '{index_name}' uses metric {existing_metric}, "
            "but the help search needs cosine metric. Recreate the index."
        )


def build_index(
    client: object,
    embeddings: object,
    index: str = "quickbasket-help",
    namespace: str = "quickbasket_help",
    folder: str | Path = "data/help",
) -> dict[str, int]:
    """Rebuild the Pinecone help index and return pages and chunks counts (K3-K5)."""
    pages = load_help_pages(folder)
    chunks = split_pages(pages)
    texts = [chunk.page_content for chunk in chunks]
    vectors = embeddings.embed_documents(texts) if texts else []
    dimension = len(vectors[0]) if vectors else len(embeddings.embed_query("QuickBasket"))

    _ensure_index(client, index, dimension)
    index_object = client.Index(index)
    try:
        index_object.delete(delete_all=True, namespace=namespace)
    except Exception as exc:
        # Pinecone returns 404 "Namespace not found" on a new, empty namespace.
        if "namespace not found" not in str(exc).lower():
            raise

    records = [
        {
            "id": str(uuid.uuid4()),
            "values": values,
            "metadata": {
                "file": chunk.metadata["file"],
                "title": chunk.metadata["title"],
                "heading": chunk.metadata["heading"],
                "source": chunk.metadata["source"],
                "text": chunk.page_content,
            },
        }
        for chunk, values in zip(chunks, vectors)
    ]
    for start in range(0, len(records), 100):
        index_object.upsert(
            vectors=records[start : start + 100],
            namespace=namespace,
        )

    return {"pages": len(pages), "chunks": len(chunks)}


def _field(value: object, name: str, default: object = None) -> object:
    """Read one field from a dict-like or attribute-based response object."""
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


class HelpSearch:
    """Search the Pinecone help index and return the best 3 chunks (K3, K4, K6-K8)."""

    def __init__(
        self,
        client: object,
        embeddings: object,
        index: str = "quickbasket-help",
        namespace: str = "quickbasket_help",
        min_score: float = 0.6,
    ) -> None:
        self.client = client
        self.embeddings = embeddings
        self.index = index
        self.namespace = namespace
        self.min_score = float(min_score)

    def search(self, query: str) -> dict[str, object]:
        """Return up to 3 matching chunks or a clear not-found/error result."""
        if query is None or not str(query).strip():
            return {"found": False, "results": [], "error": None}

        try:
            if hasattr(self.client, "has_index") and not self.client.has_index(
                self.index
            ):
                raise RuntimeError(f"Pinecone index '{self.index}' does not exist.")

            index_object = self.client.Index(self.index)
            stats = index_object.describe_index_stats()
            namespaces = _field(stats, "namespaces", None)
            if isinstance(namespaces, dict) and self.namespace not in namespaces:
                raise RuntimeError(
                    f"Pinecone namespace '{self.namespace}' does not exist."
                )

            vector = self.embeddings.embed_query(query)
            response = index_object.query(
                vector=vector,
                top_k=3,
                namespace=self.namespace,
                include_metadata=True,
            )
            matches = _field(response, "matches", []) or []
            ordered = sorted(
                matches,
                key=lambda match: float(_field(match, "score", 0.0) or 0.0),
                reverse=True,
            )[:3]

            results: list[dict[str, object]] = []
            for match in ordered:
                score = float(_field(match, "score", 0.0) or 0.0)
                if score < self.min_score:
                    continue
                metadata = _field(match, "metadata", {}) or {}
                results.append(
                    {
                        "text": str(_field(metadata, "text", "") or ""),
                        "source": str(_field(metadata, "source", "") or ""),
                        "file": str(_field(metadata, "file", "") or ""),
                        "score": score,
                    }
                )
            return {"found": bool(results), "results": results, "error": None}
        except Exception:
            return {
                "found": False,
                "results": [],
                "error": "The help center cannot be reached right now. Please try again later.",
            }
