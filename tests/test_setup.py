"""Setup tests: data files, the fake model in an agent, settings and Phase 2 fakes."""

from __future__ import annotations

import json
from pathlib import Path

from langchain.agents import create_agent
from langchain_core.tools import tool
from pinecone import Pinecone

import copilot.config as config
from tests.fakes import FakeChatModel, fake_embeddings, fake_pinecone, tool_call_message


def test_data_files_load() -> None:
    orders = json.loads(Path("data/orders.json").read_text(encoding="utf-8"))
    products = json.loads(Path("data/products.json").read_text(encoding="utf-8"))
    assert len(orders) == 25
    assert len(products) == 20


def test_fake_model_calls_one_tool_in_an_agent() -> None:
    @tool
    def add(a: int, b: int) -> int:
        """Add two numbers."""
        return a + b

    model = FakeChatModel(
        replies=[tool_call_message("add", {"a": 2, "b": 3}), "The answer is 5."]
    )
    agent = create_agent(model=model, tools=[add])
    result = agent.invoke({"messages": [{"role": "user", "content": "What is 2 + 3?"}]})

    assert result["messages"][-1].content == "The answer is 5."
    assert any(
        getattr(message, "tool_calls", None)
        for message in result["messages"]
        if message.type == "ai"
    )
    assert model.received, "the fake model must record the messages it gets"
    assert model.received[0][-1].content == "What is 2 + 3?"


def test_settings_are_read_from_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("STORE_TODAY", "2026-12-21")
    assert config.store_today() == "2026-12-21"

    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    model = config.get_model()
    assert model is not None


def test_get_model_stops_clearly_without_key(monkeypatch) -> None:
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    try:
        config.get_model()
    except RuntimeError as exc:
        assert "GOOGLE_API_KEY" in str(exc)
    else:
        raise AssertionError("get_model must stop when GOOGLE_API_KEY is missing")


def test_P6_phase2_data_files_load() -> None:
    customers = json.loads(Path("data/customers.json").read_text(encoding="utf-8"))
    help_pages = sorted(Path("data/help").glob("*.md"))
    assert len(help_pages) == 20
    assert len(customers) == 25
    assert all("customer_id" in customer for customer in customers)
    assert help_pages[0].name == "01-about-quickbasket.md"
    assert help_pages[-1].name == "20-customer-reviews.md"


def test_P6_fake_embeddings_are_64_and_stable() -> None:
    embeddings = fake_embeddings()
    text = "The delivery fee is Rs 150 per order."
    first = embeddings.embed_query(text)
    again = embeddings.embed_query(text)
    other = embeddings.embed_query("Refund policy")

    assert len(first) == 64
    assert first == again
    assert first != other


def test_P6_fake_pinecone_stores_and_searches_without_network() -> None:
    embeddings = fake_embeddings()
    vector = embeddings.embed_query("The delivery fee is Rs 150 per order.")
    client = fake_pinecone()
    client.create_index(name="quickbasket-help", dimension=len(vector), metric="cosine")
    index = client.Index("quickbasket-help")
    index.upsert(
        namespace="quickbasket_help",
        vectors=[
            {
                "id": "delivery",
                "values": vector,
                "metadata": {"source": "Delivery times and fees › Delivery fee"},
            }
        ],
    )

    result = index.query(
        vector=vector,
        top_k=3,
        namespace="quickbasket_help",
        include_metadata=True,
    )
    assert result.matches[0].id == "delivery"
    assert result.matches[0].score > 0.99
    assert result.matches[0].metadata["source"] == "Delivery times and fees › Delivery fee"

    other_namespace = index.query(vector=vector, top_k=3, namespace="other_ns")
    assert other_namespace.matches == []

    index.delete(delete_all=True, namespace="quickbasket_help")
    assert index.describe_index_stats().total_vector_count == 0


def test_P6_get_vector_client_uses_pinecone_settings(monkeypatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("EMBEDDING_MODEL", "gemini-embedding-001")
    monkeypatch.setenv("EMBEDDING_DIM", "768")
    monkeypatch.setenv("PINECONE_API_KEY", "dummy-pinecone-key")
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)

    client = config.get_vector_client()
    assert isinstance(client, Pinecone)
    assert client.config.api_key == "dummy-pinecone-key"

    embeddings = config.get_embeddings()
    assert embeddings.model == "gemini-embedding-001"
    assert embeddings.output_dimensionality == 768


def test_P3_rag_check_prints_embedding_length_and_pinecone_ok(
    monkeypatch, capsys
) -> None:
    def fake_get_embeddings():
        return fake_embeddings()

    def fake_get_vector_client():
        return fake_pinecone()

    monkeypatch.setattr(config, "get_embeddings", fake_get_embeddings)
    monkeypatch.setattr(config, "get_vector_client", fake_get_vector_client)

    assert config.main(["rag"]) == 0
    output = capsys.readouterr().out
    assert "64" in output
    assert "Pinecone OK" in output
