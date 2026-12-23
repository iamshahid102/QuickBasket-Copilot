"""Help center knowledge base: load help pages and split them into chunks (K1, K2)."""

from __future__ import annotations

import re
from pathlib import Path

from langchain_core.documents import Document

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
