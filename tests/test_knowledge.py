"""Tests for the help center knowledge base: pages and chunks (K1, K2)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

import copilot.config as config
from tests.fakes import fake_embeddings, fake_pinecone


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


class CountingEmbeddings(Embeddings):
    """Wrap another embeddings object and record every query text."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.queries: list[str] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        self.queries.append(text)
        return self.inner.embed_query(text)


def _counts_from_output(output: str) -> tuple[int, int]:
    pages = re.search(r"(\d+)\s+pages?\b", output, re.IGNORECASE)
    chunks = re.search(r"(\d+)\s+chunks?\b", output, re.IGNORECASE)
    assert pages is not None, output
    assert chunks is not None, output
    return int(pages.group(1)), int(chunks.group(1))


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


def test_K3_fake_embeddings_same_and_64() -> None:
    _knowledge()
    embeddings = fake_embeddings()
    text = "The delivery fee is Rs 150 per order."

    first = embeddings.embed_query(text)
    again = embeddings.embed_query(text)
    other = embeddings.embed_query("Refund policy")

    assert len(first) == 64
    assert first == again
    assert first != other


def test_K3_index_vectors_64_and_query_same_model() -> None:
    knowledge = _knowledge()
    client = fake_pinecone()
    embeddings = CountingEmbeddings(fake_embeddings())

    stats = knowledge.build_index(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
    )
    model = client.describe_index("quickbasket-help")
    assert model.dimension == 64
    assert model.metric == "cosine"
    records = client.Index("quickbasket-help").namespaces["quickbasket_help"]
    assert len(records) == stats["chunks"] > 0
    for record in records.values():
        assert len(record["values"]) == 64

    chunks = knowledge.split_pages(knowledge.load_help_pages())
    target = next(c for c in chunks if c.metadata["heading"] == "Delivery fee")
    embeddings.queries.clear()
    search = knowledge.HelpSearch(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=0.6,
    )
    result = search.search(target.page_content)
    assert result["found"] is True
    assert embeddings.queries == [target.page_content]


def test_K3_embedding_model_from_settings(monkeypatch) -> None:
    _knowledge()
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("EMBEDDING_MODEL", "custom-embedding-model")
    monkeypatch.setenv("EMBEDDING_DIM", "123")

    first = config.get_embeddings()
    assert first.model == "custom-embedding-model"
    assert first.output_dimensionality == 123

    monkeypatch.setenv("EMBEDDING_MODEL", "second-embedding-model")
    monkeypatch.setenv("EMBEDDING_DIM", "45")
    second = config.get_embeddings()
    assert second.model == "second-embedding-model"
    assert second.output_dimensionality == 45


def test_K4_vector_client_from_settings(monkeypatch) -> None:
    _knowledge()
    from pinecone import Pinecone

    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("PINECONE_API_KEY", "dummy-key")

    client = config.get_vector_client()
    assert isinstance(client, Pinecone)
    assert client.config.api_key == "dummy-key"


def test_K4_index_and_namespace_used() -> None:
    knowledge = _knowledge()
    client = fake_pinecone()
    embeddings = fake_embeddings()

    knowledge.build_index(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
    )

    assert client.has_index("quickbasket-help")
    index = client.Index("quickbasket-help")
    assert set(index.namespaces.keys()) == {"quickbasket_help"}
    assert len(index.namespaces["quickbasket_help"]) > 0


def test_K4_namespaces_stay_separate() -> None:
    knowledge = _knowledge()
    client = fake_pinecone()
    embeddings = fake_embeddings()
    client.create_index(name="quickbasket-help", dimension=64, metric="cosine")
    index = client.Index("quickbasket-help")
    target = knowledge.split_pages(knowledge.load_help_pages())[0]
    vector = embeddings.embed_query(target.page_content)
    index.upsert(
        namespace="other_ns",
        vectors=[
            {
                "id": "other-1",
                "values": vector,
                "metadata": {
                    "text": target.page_content,
                    "source": target.metadata["source"],
                    "file": target.metadata["file"],
                },
            }
        ],
    )

    search = knowledge.HelpSearch(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=0.6,
    )
    result = search.search(target.page_content)

    assert result["found"] is False
    assert result["results"] == []


def test_K4_index_created_with_dimension_and_cosine() -> None:
    knowledge = _knowledge()
    client = fake_pinecone()

    knowledge.build_index(
        client,
        fake_embeddings(),
        index="quickbasket-help",
        namespace="quickbasket_help",
    )

    assert client.has_index("quickbasket-help")
    model = client.describe_index("quickbasket-help")
    assert model.dimension == 64
    assert model.metric == "cosine"


def test_K5_build_index_counts_and_vectors() -> None:
    knowledge = _knowledge()
    client = fake_pinecone()
    embeddings = fake_embeddings()

    stats = knowledge.build_index(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
    )

    assert set(stats.keys()) == {"pages", "chunks"}
    assert stats["pages"] == 20
    assert stats["chunks"] > 0
    index = client.Index("quickbasket-help")
    assert len(index.namespaces["quickbasket_help"]) == stats["chunks"]


def test_K5_rebuild_twice_same_numbers_no_duplicates() -> None:
    knowledge = _knowledge()
    client = fake_pinecone()
    embeddings = fake_embeddings()

    first = knowledge.build_index(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
    )
    second = knowledge.build_index(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
    )

    assert first == second
    assert first["pages"] == 20
    index = client.Index("quickbasket-help")
    assert len(index.namespaces["quickbasket_help"]) == first["chunks"]


def test_K5_rebuild_removes_stale_vectors_only_in_namespace() -> None:
    knowledge = _knowledge()
    client = fake_pinecone()
    embeddings = fake_embeddings()
    knowledge.build_index(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
    )
    index = client.Index("quickbasket-help")
    stale_vector = embeddings.embed_query("old vector")
    index.upsert(
        namespace="quickbasket_help",
        vectors=[
            {
                "id": f"stale-{number}",
                "values": stale_vector,
                "metadata": {"text": "old", "source": "old", "file": "old.md"},
            }
            for number in range(3)
        ],
    )
    index.upsert(
        namespace="other_ns",
        vectors=[
            {
                "id": f"keep-{number}",
                "values": stale_vector,
                "metadata": {"text": "keep", "source": "keep", "file": "keep.md"},
            }
            for number in range(2)
        ],
    )

    stats = knowledge.build_index(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
    )

    current = index.namespaces["quickbasket_help"]
    assert not any(f"stale-{number}" in current for number in range(3))
    assert len(current) == stats["chunks"]
    other = index.namespaces["other_ns"]
    assert set(other.keys()) == {"keep-0", "keep-1"}


def test_K5_rebuild_index_command_prints_counts(monkeypatch, capsys) -> None:
    _knowledge()
    from copilot import cli

    client = fake_pinecone()
    embeddings = fake_embeddings()
    monkeypatch.setenv("PINECONE_INDEX", "quickbasket-help")
    monkeypatch.setenv("PINECONE_NAMESPACE", "quickbasket_help")
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(config, "get_embeddings", lambda: embeddings)
    monkeypatch.setattr(config, "get_vector_client", lambda: client)

    assert cli.main(["rebuild-index"]) == 0
    first_output = capsys.readouterr().out
    first_pages, first_chunks = _counts_from_output(first_output)
    assert first_pages == 20
    assert first_chunks > 0
    index = client.Index("quickbasket-help")
    assert len(index.namespaces["quickbasket_help"]) == first_chunks

    assert cli.main(["rebuild-index"]) == 0
    second_output = capsys.readouterr().out
    second_pages, second_chunks = _counts_from_output(second_output)
    assert (second_pages, second_chunks) == (first_pages, first_chunks)
    assert len(index.namespaces["quickbasket_help"]) == second_chunks
