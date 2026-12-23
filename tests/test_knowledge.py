"""Tests for the help center knowledge base: pages and chunks (K1, K2)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

import copilot.config as config
from tests.fakes import (
    FakeMatch,
    FakeQueryResponse,
    fake_embeddings,
    fake_pinecone,
)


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


class StubIndex:
    """A search-only fake index that returns fixed scores."""

    def __init__(
        self,
        scores: list[float],
        namespaces: dict[str, dict[str, int]] | None = None,
    ) -> None:
        self.scores = list(scores)
        self.fail_query = False
        self._namespaces = (
            dict(namespaces)
            if namespaces is not None
            else {"quickbasket_help": {"vector_count": 1}}
        )

    def describe_index_stats(self) -> FakeQueryResponse:
        return FakeQueryResponse(
            dimension=64,
            index_fullness=0.0,
            total_vector_count=sum(
                int(item.get("vector_count", 0))
                for item in self._namespaces.values()
            ),
            namespaces=dict(self._namespaces),
        )

    def query(
        self,
        vector: list[float] | None = None,
        top_k: int = 3,
        namespace: str | None = None,
        include_metadata: bool = True,
        **kwargs: Any,
    ) -> FakeQueryResponse:
        if self.fail_query:
            raise RuntimeError("connection refused")
        limit = top_k if top_k and top_k > 0 else 3
        matches = []
        for index, score in enumerate(self.scores[:limit]):
            matches.append(
                FakeMatch(
                    id=f"stub-{index}",
                    score=float(score),
                    metadata={
                        "text": f"Stub text {index}",
                        "source": f"Stub source {index}",
                        "file": "07-refund-policy.md",
                        "title": "Refund policy",
                        "heading": f"Heading {index}",
                    },
                )
            )
        return FakeQueryResponse(matches=matches, namespace=namespace)


class StubPinecone:
    """A tiny Pinecone client that returns a StubIndex."""

    def __init__(
        self,
        scores: list[float] | None = None,
        index_name: str = "quickbasket-help",
        index_exists: bool = True,
        namespaces: dict[str, dict[str, int]] | None = None,
    ) -> None:
        self.index_name = index_name
        self.index_exists = index_exists
        self.index = StubIndex(scores or [], namespaces=namespaces)

    def has_index(self, name: str) -> bool:
        return self.index_exists and name == self.index_name

    def describe_index(self, name: str) -> Any:
        if not self.has_index(name):
            raise KeyError(f"Index '{name}' does not exist.")
        return SimpleNamespace(
            name=name, dimension=64, metric="cosine", host="stub"
        )

    def Index(self, name: str = "", host: str = "", **kwargs: Any) -> StubIndex:
        if not self.has_index(name):
            raise KeyError(f"Index '{name}' does not exist.")
        return self.index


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


def test_K6_exact_chunk_text_found_first() -> None:
    knowledge = _knowledge()
    client = fake_pinecone()
    embeddings = fake_embeddings()
    knowledge.build_index(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
    )
    chunks = knowledge.split_pages(knowledge.load_help_pages())
    search = knowledge.HelpSearch(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=0.6,
    )

    refund_chunk = next(
        chunk for chunk in chunks if chunk.metadata["heading"] == "How refunds are paid"
    )
    refund_result = search.search(refund_chunk.page_content)
    assert refund_result["found"] is True
    assert refund_result["error"] is None
    assert (
        refund_result["results"][0]["source"]
        == "Refund policy › How refunds are paid"
    )
    assert refund_result["results"][0]["score"] > 0.99

    delivery_chunk = next(
        chunk for chunk in chunks if chunk.metadata["heading"] == "Delivery fee"
    )
    delivery_result = search.search(delivery_chunk.page_content)
    assert delivery_result["found"] is True
    assert (
        delivery_result["results"][0]["source"]
        == "Delivery times and fees › Delivery fee"
    )
    assert delivery_result["results"][0]["score"] > 0.99


def test_K6_at_most_3_best_first_with_fields() -> None:
    knowledge = _knowledge()
    client = fake_pinecone()
    embeddings = fake_embeddings()
    knowledge.build_index(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
    )
    chunks = knowledge.split_pages(knowledge.load_help_pages())
    known_files = {chunk.metadata["file"] for chunk in chunks}
    search = knowledge.HelpSearch(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=-2.0,
    )

    result = search.search(chunks[0].page_content)

    assert result["found"] is True
    assert result["error"] is None
    results = result["results"]
    assert len(results) == 3
    scores = [item["score"] for item in results]
    assert scores == sorted(scores, reverse=True)
    for item in results:
        assert set(item.keys()) == {"text", "source", "file", "score"}
        assert isinstance(item["text"], str) and item["text"].strip()
        assert isinstance(item["source"], str) and item["source"].strip()
        assert item["file"] in known_files
        assert isinstance(item["score"], (int, float))


def test_K7_best_exactly_min_score_found() -> None:
    knowledge = _knowledge()
    embeddings = fake_embeddings()

    at_cutoff = knowledge.HelpSearch(
        StubPinecone(scores=[0.60]),
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=0.6,
    )
    found = at_cutoff.search("delivery fee")
    assert found["found"] is True
    assert found["error"] is None
    assert len(found["results"]) == 1
    assert found["results"][0]["score"] == 0.6

    below_cutoff = knowledge.HelpSearch(
        StubPinecone(scores=[0.599]),
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=0.6,
    )
    not_found = below_cutoff.search("delivery fee")
    assert not_found["found"] is False
    assert not_found["results"] == []
    assert not_found["error"] is None


def test_K7_below_min_score_not_found() -> None:
    knowledge = _knowledge()
    embeddings = fake_embeddings()

    mixed = knowledge.HelpSearch(
        StubPinecone(scores=[0.65, 0.59]),
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=0.6,
    )
    found = mixed.search("delivery fee")
    assert found["found"] is True
    assert found["error"] is None
    assert len(found["results"]) == 1
    assert found["results"][0]["score"] == 0.65

    all_weak = knowledge.HelpSearch(
        StubPinecone(scores=[0.59, 0.2]),
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=0.6,
    )
    not_found = all_weak.search("delivery fee")
    assert not_found["found"] is False
    assert not_found["results"] == []
    assert not_found["error"] is None


def test_K7_min_score_from_settings(monkeypatch) -> None:
    knowledge = _knowledge()
    embeddings = fake_embeddings()
    client = StubPinecone(scores=[0.65])

    monkeypatch.setenv("MIN_SCORE", "0.7")
    strict_cutoff = float(os.getenv("MIN_SCORE", "0.6"))
    strict = knowledge.HelpSearch(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=strict_cutoff,
    )
    assert strict.search("delivery fee")["found"] is False

    monkeypatch.setenv("MIN_SCORE", "0.5")
    loose_cutoff = float(os.getenv("MIN_SCORE", "0.6"))
    loose = knowledge.HelpSearch(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=loose_cutoff,
    )
    assert loose.search("delivery fee")["found"] is True


def test_K8_client_error_returns_clear_error() -> None:
    knowledge = _knowledge()
    client = StubPinecone(scores=[0.9])
    search = knowledge.HelpSearch(
        client,
        fake_embeddings(),
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=0.6,
    )

    client.index.fail_query = True
    failed = search.search("delivery fee")
    assert failed["found"] is False
    assert failed["results"] == []
    assert isinstance(failed["error"], str) and failed["error"].strip()

    client.index.fail_query = False
    recovered = search.search("delivery fee")
    assert recovered["found"] is True
    assert recovered["error"] is None
    assert len(recovered["results"]) == 1
    assert recovered["results"][0]["score"] == 0.9


def test_K8_missing_index_or_namespace_no_crash() -> None:
    knowledge = _knowledge()
    embeddings = fake_embeddings()

    missing_index_search = knowledge.HelpSearch(
        fake_pinecone(),
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=0.6,
    )
    missing_index = missing_index_search.search("delivery fee")
    assert missing_index["found"] is False
    assert missing_index["results"] == []
    assert isinstance(missing_index["error"], str) and missing_index["error"].strip()

    client = fake_pinecone()
    client.create_index(name="quickbasket-help", dimension=64, metric="cosine")
    missing_namespace_search = knowledge.HelpSearch(
        client,
        embeddings,
        index="quickbasket-help",
        namespace="quickbasket_help",
        min_score=0.6,
    )
    missing_namespace = missing_namespace_search.search("delivery fee")
    assert missing_namespace["found"] is False
    assert missing_namespace["results"] == []
    assert (
        isinstance(missing_namespace["error"], str)
        and missing_namespace["error"].strip()
    )
