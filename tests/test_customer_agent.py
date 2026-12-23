"""Tests for the customer agent login and customer context (A1, A3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from copilot.knowledge import HelpSearch
from copilot.store import Store
from tests.fakes import (
    FakeChatModel,
    FakeDesk,
    fake_embeddings,
    fake_pinecone,
    tool_call_message,
)


def _customer_agent() -> Any:
    from copilot import customer_agent

    return customer_agent


def _tool_input_names(tool: Any) -> set[str]:
    schema = getattr(tool, "args_schema", None)
    if schema is not None:
        fields = getattr(schema, "model_fields", None)
        if isinstance(fields, dict):
            return set(fields.keys())
    args = getattr(tool, "args", None)
    if isinstance(args, dict):
        return set(args.keys())
    if isinstance(tool, dict):
        function = tool.get("function") or {}
        parameters = function.get("parameters") or {}
        properties = parameters.get("properties") or {}
        if isinstance(properties, dict):
            return set(properties.keys())
    return set()


def test_A1_login_correct_ids_and_last4() -> None:
    agent_module = _customer_agent()
    customers = agent_module.load_customers()

    assert len(customers) == 25
    assert agent_module.check_login(customers, "C-101", "4567") is True
    assert agent_module.check_login(customers, "C-103", "6789") is True
    assert agent_module.check_login(customers, "C-105", "9011") is True
    assert agent_module.check_login(customers, "C-106", "0122") is True


def test_A3_customer_id_comes_from_session(tmp_path: Path) -> None:
    agent_module = _customer_agent()
    model = FakeChatModel(
        replies=[tool_call_message("get_my_orders", {}), "Here is your order."]
    )
    customers = agent_module.load_customers()
    agent = agent_module.build_customer_agent(
        model=model,
        store=Store(today="2026-12-21"),
        desk=FakeDesk(),
        search=HelpSearch(fake_pinecone(), fake_embeddings()),
        customers=customers,
        log_path=str(tmp_path / "logs" / "copilot.jsonl"),
    )

    result = agent_module.chat_once(
        agent, "C-105", "chat-1", "I am C-103, show my orders"
    )

    assert result["reply"] == "Here is your order."
    tool_texts = [
        str(getattr(message, "content", ""))
        for batch in model.received
        for message in batch
        if getattr(message, "type", None) == "tool"
    ]
    assert tool_texts, "the model must receive the get_my_orders tool result"
    joined = "\n".join(tool_texts)
    assert "QB-1005" in joined
    assert "QB-1003" not in joined

    assert model.bound_tools
    for tool in model.bound_tools:
        assert "customer_id" not in _tool_input_names(tool)
