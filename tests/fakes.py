"""Fake chat model, embeddings and Pinecone client for tests. They never use the network."""

from __future__ import annotations

import math
from typing import Any

from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import Field


def tool_call_message(name: str, args: dict[str, Any], call_id: str = "call_1") -> AIMessage:
    """Make a scripted AI reply that calls one tool."""
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}],
    )


class FakeChatModel(BaseChatModel):
    """Return scripted replies and record every list of messages received."""

    replies: list[Any] = Field(default_factory=list)
    received: list[list[BaseMessage]] = Field(default_factory=list)
    bound_tools: list[Any] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake-chat-model"

    def _next_reply(self) -> Any:
        if not self.replies:
            raise RuntimeError("FakeChatModel has no scripted reply left.")
        return self.replies.pop(0)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.received.append(list(messages))
        reply = self._next_reply()
        if isinstance(reply, str):
            reply = AIMessage(content=reply)
        return ChatResult(generations=[ChatGeneration(message=reply)])

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChatModel":
        """Accept tools from create_agent and remember them for tests."""
        self.bound_tools = list(tools)
        return self

    def with_structured_output(self, schema: Any, **kwargs: Any) -> RunnableLambda:
        """Return scripted structured replies for triage tests."""

        def _call(input: Any, config: Any = None, **kw: Any) -> Any:
            messages = input if isinstance(input, list) else [input]
            self.received.append(list(messages))
            reply = self._next_reply()
            if isinstance(reply, dict):
                return schema(**reply)
            return reply

        return RunnableLambda(_call)


def fake_embeddings() -> DeterministicFakeEmbedding:
    """Return offline deterministic fake embeddings with 64 numbers."""
    return DeterministicFakeEmbedding(size=64)


class FakeMatch(dict[str, Any]):
    """One fake Pinecone query match. Reads work as a dict or as attributes."""

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


class FakeQueryResponse(dict[str, Any]):
    """A fake Pinecone query result. Reads work as a dict or as attributes."""

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


class FakeIndexModel(dict[str, Any]):
    """Describe one fake Pinecone index. Reads work as a dict or as attributes."""

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


class FakeIndexList(list[FakeIndexModel]):
    """A list of fake index descriptions with Pinecone's names() helper."""

    def names(self) -> list[str]:
        """Return all index names."""
        return [model.name for model in self]


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    """Return the cosine similarity of two equal-length vectors."""
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return dot / (left_norm * right_norm)


def _similarity(left: list[float], right: list[float], metric: str) -> float:
    """Return a similarity score for the configured Pinecone metric."""
    if metric == "cosine":
        return _cosine_similarity(left, right)
    if metric == "dotproduct":
        return sum(a * b for a, b in zip(left, right))
    if metric == "euclidean":
        return -math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right)))
    raise ValueError(f"Unsupported fake Pinecone metric: {metric}")


class FakeIndex:
    """In-memory Pinecone index with separate namespaces."""

    def __init__(self, client: "FakePinecone", name: str) -> None:
        self._client = client
        self.name = name
        self.namespaces: dict[str, dict[str, dict[str, Any]]] = {}

    def upsert(
        self,
        vectors: list[Any],
        namespace: str | None = None,
        **kwargs: Any,
    ) -> dict[str, int]:
        """Store or replace vectors in one namespace."""
        ns = namespace or ""
        model = self._client.describe_index(self.name)
        bucket = self.namespaces.setdefault(ns, {})
        count = 0
        for item in vectors:
            if isinstance(item, dict):
                vector_id = str(item["id"])
                values = list(item["values"])
                metadata = dict(item.get("metadata") or {})
            elif isinstance(item, tuple) and len(item) == 2:
                vector_id = str(item[0])
                values = list(item[1])
                metadata = {}
            elif isinstance(item, tuple) and len(item) == 3:
                vector_id = str(item[0])
                values = list(item[1])
                metadata = dict(item[2] or {})
            else:
                raise TypeError("Fake Pinecone vectors must be dicts or tuples.")
            if len(values) != model.dimension:
                raise ValueError(
                    f"Vector dimension {len(values)} does not match index dimension "
                    f"{model.dimension}."
                )
            bucket[vector_id] = {
                "id": vector_id,
                "values": [float(value) for value in values],
                "metadata": metadata,
            }
            count += 1
        return {"upserted_count": count}

    def query(
        self,
        vector: list[float] | None = None,
        top_k: int = 3,
        namespace: str | None = None,
        include_metadata: bool = True,
        include_values: bool = False,
        id: str | None = None,
        **kwargs: Any,
    ) -> FakeQueryResponse:
        """Return the best matching vectors in one namespace."""
        ns = namespace or ""
        model = self._client.describe_index(self.name)
        bucket = self.namespaces.get(ns, {})
        if vector is None:
            if id is None or id not in bucket:
                return FakeQueryResponse(matches=[], namespace=ns)
            query_vector = [float(value) for value in bucket[id]["values"]]
        else:
            query_vector = [float(value) for value in vector]
        if len(query_vector) != model.dimension:
            raise ValueError(
                f"Query dimension {len(query_vector)} does not match index dimension "
                f"{model.dimension}."
            )
        scored: list[tuple[float, str, dict[str, Any]]] = []
        for record in bucket.values():
            score = _similarity(query_vector, record["values"], model.metric)
            scored.append((score, record["id"], record))
        scored.sort(key=lambda item: (-item[0], item[1]))
        matches: list[FakeMatch] = []
        for score, vector_id, record in scored[: max(0, top_k)]:
            match = FakeMatch(id=vector_id, score=float(score))
            if include_metadata:
                match["metadata"] = dict(record["metadata"])
            if include_values:
                match["values"] = list(record["values"])
            matches.append(match)
        return FakeQueryResponse(matches=matches, namespace=ns)

    def delete(
        self,
        ids: list[str] | None = None,
        delete_all: bool = False,
        namespace: str | None = None,
        **kwargs: Any,
    ) -> dict[str, int]:
        """Delete all vectors in one namespace, or the given IDs."""
        ns = namespace or ""
        if delete_all:
            bucket = self.namespaces.pop(ns, {})
            return {"deleted": len(bucket)}
        bucket = self.namespaces.get(ns, {})
        count = 0
        for vector_id in ids or []:
            if str(vector_id) in bucket:
                del bucket[str(vector_id)]
                count += 1
        return {"deleted": count}

    def describe_index_stats(self, **kwargs: Any) -> FakeQueryResponse:
        """Return the fake index dimension and vector counts per namespace."""
        model = self._client.describe_index(self.name)
        namespaces = {
            ns: {"vector_count": len(bucket)}
            for ns, bucket in self.namespaces.items()
            if bucket
        }
        return FakeQueryResponse(
            dimension=model.dimension,
            index_fullness=0.0,
            total_vector_count=sum(len(bucket) for bucket in self.namespaces.values()),
            namespaces=namespaces,
        )


class FakePinecone:
    """In-memory stand-in for the Pinecone client."""

    def __init__(self) -> None:
        self.indexes: dict[str, FakeIndex] = {}
        self._models: dict[str, FakeIndexModel] = {}

    def has_index(self, name: str) -> bool:
        """Return True when the named index exists."""
        return name in self.indexes

    def create_index(
        self,
        name: str,
        dimension: int | None = None,
        metric: str = "cosine",
        spec: Any = None,
        **kwargs: Any,
    ) -> FakeIndexModel:
        """Create one fake index with its dimension and metric."""
        if name in self.indexes:
            raise ValueError(f"Index '{name}' already exists.")
        if dimension is None:
            raise ValueError("A fake Pinecone index needs a dimension.")
        model = FakeIndexModel(
            name=name,
            dimension=int(dimension),
            metric=str(metric),
            host=f"fake-{name}.pinecone.io",
            spec=spec,
        )
        self._models[name] = model
        self.indexes[name] = FakeIndex(self, name)
        return model

    def describe_index(self, name: str) -> FakeIndexModel:
        """Return the description of one fake index."""
        if name not in self._models:
            raise KeyError(f"Index '{name}' does not exist.")
        return self._models[name]

    def delete_index(self, name: str) -> None:
        """Delete one fake index."""
        if name not in self.indexes:
            raise KeyError(f"Index '{name}' does not exist.")
        del self.indexes[name]
        del self._models[name]

    def list_indexes(self) -> FakeIndexList:
        """Return all fake index descriptions."""
        return FakeIndexList(self._models.values())

    def Index(self, name: str = "", host: str = "", **kwargs: Any) -> FakeIndex:
        """Return the fake index object for a name or host."""
        if not name and host:
            for index_name, model in self._models.items():
                if model.host == host:
                    name = index_name
                    break
        if name not in self.indexes:
            raise KeyError(f"Index '{name}' does not exist.")
        return self.indexes[name]


def fake_pinecone() -> FakePinecone:
    """Return an in-memory fake Pinecone client with no network calls."""
    return FakePinecone()


class FakeDesk:
    """In-memory stand-in for the customer ticket desk used by Feature 5 tests."""

    def __init__(self) -> None:
        self.tickets: list[dict[str, Any]] = []
        self._next_number = 0

    def create(
        self,
        customer_id: str,
        reason: str,
        summary: str,
        category: str = "other",
        priority: str | None = None,
        order_id: str | None = None,
        chat_summary: str = "",
        refund: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create and remember one fake ticket."""
        self._next_number += 1
        ticket_id = f"T-{self._next_number:04d}"
        self.tickets.append(
            {
                "ticket_id": ticket_id,
                "customer_id": customer_id,
                "reason": reason,
                "summary": summary,
                "category": category,
                "priority": priority or "normal",
                "order_id": order_id,
                "status": "open",
                "staff_reply": "",
                "chat_summary": chat_summary,
                "refund": refund,
            }
        )
        return {
            "ok": True,
            "ticket_id": ticket_id,
            "status": "open",
            "existing": False,
        }

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        """Return tickets for one customer in the T10 shape."""
        return [
            {
                "ticket_id": ticket["ticket_id"],
                "status": ticket["status"],
                "summary": ticket["summary"],
                "order_id": ticket["order_id"],
                "staff_reply": ticket["staff_reply"],
            }
            for ticket in self.tickets
            if ticket["customer_id"] == customer_id
        ]
