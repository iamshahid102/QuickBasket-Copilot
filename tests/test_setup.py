"""Setup tests: data files, the fake model in an agent, and settings."""

from __future__ import annotations

import json
from pathlib import Path

from langchain.agents import create_agent
from langchain_core.tools import tool

import copilot.config as config
from tests.fakes import FakeChatModel, tool_call_message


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
