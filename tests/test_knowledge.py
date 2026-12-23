"""Tests for the help center knowledge base: pages and chunks (K1, K2)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from langchain_core.documents import Document


def _knowledge() -> Any:
    from copilot import knowledge

    return knowledge


def _write_page(folder: Path, name: str, content: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(content, encoding="utf-8")


def _overlap(left: str, right: str) -> int:
    for size in range(min(len(left), len(right)), 0, -1):
        if left[-size:] == right[:size]:
            return size
    return 0


def test_K1_help_pages_load_20() -> None:
    knowledge = _knowledge()
    pages = knowledge.load_help_pages()

    assert len(pages) == 20
    assert all(isinstance(page, Document) for page in pages)
    assert all(page.metadata.get("title") for page in pages)
    assert all(page.metadata.get("file") for page in pages)


def test_K1_page_titles_and_files() -> None:
    knowledge = _knowledge()
    pages = knowledge.load_help_pages()
    by_file = {page.metadata["file"]: page for page in pages}

    assert by_file["07-refund-policy.md"].metadata["title"] == "Refund policy"
    assert (
        by_file["03-delivery-times-and-fees.md"].metadata["title"]
        == "Delivery times and fees"
    )
    assert (
        by_file["19-aam-sawalat.md"].metadata["title"]
        == "Aam sawalat (FAQ in Roman Urdu)"
    )


def test_K1_non_markdown_ignored(tmp_path: Path) -> None:
    knowledge = _knowledge()
    _write_page(tmp_path, "note.md", "# Note\n\n## Section\n\nBody.\n")
    (tmp_path / "ignore.txt").write_text("# Ignored\n\nBody.\n", encoding="utf-8")

    pages = knowledge.load_help_pages(folder=tmp_path)

    assert len(pages) == 1
    assert pages[0].metadata["file"] == "note.md"


def test_K1_no_policies_md_chunk() -> None:
    knowledge = _knowledge()
    chunks = knowledge.split_pages(knowledge.load_help_pages())
    files = {chunk.metadata["file"] for chunk in chunks}

    assert "policies.md" not in files
    assert len(files) == 20


def test_K2_chunks_split_at_headings() -> None:
    knowledge = _knowledge()
    pages = knowledge.load_help_pages()
    by_file = {page.metadata["file"]: page for page in pages}

    refund_chunks = knowledge.split_pages([by_file["07-refund-policy.md"]])
    headings = [chunk.metadata["heading"] for chunk in refund_chunks]
    assert sorted(headings) == sorted(
        [
            "Who can get a refund",
            "Reasons we accept",
            "How refunds are approved",
            "How refunds are paid",
        ]
    )
    assert len(refund_chunks) == 4

    delivery_chunks = knowledge.split_pages([by_file["03-delivery-times-and-fees.md"]])
    fee_chunks = [
        chunk
        for chunk in delivery_chunks
        if chunk.metadata["source"] == "Delivery times and fees › Delivery fee"
    ]
    assert len(fee_chunks) == 1
    assert "The delivery fee is Rs 150 per order." in fee_chunks[0].page_content


def test_K2_chunk_metadata_and_source() -> None:
    knowledge = _knowledge()
    chunks = knowledge.split_pages(knowledge.load_help_pages())

    paid = [
        chunk
        for chunk in chunks
        if chunk.metadata["file"] == "07-refund-policy.md"
        and chunk.metadata["heading"] == "How refunds are paid"
    ]
    assert len(paid) == 1
    assert paid[0].metadata["title"] == "Refund policy"
    assert paid[0].metadata["source"] == "Refund policy › How refunds are paid"

    for chunk in chunks:
        assert set(chunk.metadata.keys()) == {"file", "title", "heading", "source"}
        heading = chunk.metadata["heading"]
        title = chunk.metadata["title"]
        if heading:
            assert chunk.metadata["source"] == f"{title} › {heading}"
        else:
            assert chunk.metadata["source"] == title


def test_K2_800_ok_801_splits(tmp_path: Path) -> None:
    knowledge = _knowledge()

    folder_800 = tmp_path / "p800"
    _write_page(folder_800, "page.md", "# T\n\n## H\n\n" + ("a" * 800))
    chunks_800 = knowledge.split_pages(knowledge.load_help_pages(folder=folder_800))
    assert len(chunks_800) == 1
    assert len(chunks_800[0].page_content) <= 800

    folder_801 = tmp_path / "p801"
    _write_page(folder_801, "page.md", "# T\n\n## H\n\n" + ("a" * 801))
    chunks_801 = knowledge.split_pages(knowledge.load_help_pages(folder=folder_801))
    assert len(chunks_801) == 2
    assert all(len(chunk.page_content) <= 800 for chunk in chunks_801)
    assert _overlap(chunks_801[0].page_content, chunks_801[1].page_content) > 0


def test_K2_2000_chars_overlap_no_loss(tmp_path: Path) -> None:
    knowledge = _knowledge()
    sentences: list[str] = []
    number = 1
    while sum(len(sentence) + 1 for sentence in sentences) < 2000:
        sentences.append(
            f"Sentence {number:02d} explains a simple delivery rule for the store."
        )
        number += 1
    body = " ".join(sentences)
    assert len(body) >= 2000

    _write_page(tmp_path, "long.md", "# Long page\n\n## Long section\n\n" + body)
    chunks = knowledge.split_pages(knowledge.load_help_pages(folder=tmp_path))

    assert len(chunks) >= 3
    assert all(len(chunk.page_content) <= 800 for chunk in chunks)
    for left, right in zip(chunks, chunks[1:]):
        assert _overlap(left.page_content, right.page_content) > 0
    for sentence in sentences:
        assert any(sentence in chunk.page_content for chunk in chunks)


def test_K2_page_without_heading(tmp_path: Path) -> None:
    knowledge = _knowledge()
    _write_page(
        tmp_path,
        "plain.md",
        "# Simple page\n\nJust one paragraph with no section heading.\n",
    )

    chunks = knowledge.split_pages(knowledge.load_help_pages(folder=tmp_path))

    assert len(chunks) == 1
    assert chunks[0].metadata["heading"] == ""
    assert chunks[0].metadata["source"] == "Simple page"
    assert set(chunks[0].metadata.keys()) == {"file", "title", "heading", "source"}
