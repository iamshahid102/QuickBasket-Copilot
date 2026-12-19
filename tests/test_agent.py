"""Tests for Feature 2: the agent, tools, instructions, memory and terminal chat (R24 to R29)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver

import copilot.config as config
from copilot.agent import TOOL_NAMES, build_agent
from copilot.store import Store
from tests.fakes import FakeChatModel, tool_call_message

TODAY = "2026-12-21"


def _make_agent(
    tmp_path: Path,
    replies: list,
    *,
    store: Store | None = None,
    checkpointer: InMemorySaver | None = None,
    log_name: str = "copilot.jsonl",
):
    model = FakeChatModel(replies=list(replies))
    own_store = store if store is not None else Store(today=TODAY)
    log_path = tmp_path / log_name
    agent = build_agent(model=model, store=own_store, checkpointer=checkpointer, log_path=str(log_path))
    return agent, model, own_store, log_path


def _say(agent, text: str, thread_id: str = "chat-1"):
    return agent.invoke(
        {"messages": [{"role": "user", "content": text}]},
        config={"configurable": {"thread_id": thread_id}},
    )


def _reader(lines: list[str]):
    items = iter(lines)

    def read() -> str:
        try:
            return next(items)
        except StopIteration as exc:
            raise AssertionError("chat_loop read after exit") from exc

    return read


def _run_chat(tmp_path: Path, replies: list, inputs: list[str], log_name: str = "copilot.jsonl"):
    from copilot.cli import chat_loop

    agent, model, store, log_path = _make_agent(tmp_path, replies, log_name=log_name)
    outputs: list[str] = []
    chat_loop(agent, _reader(inputs), outputs.append, str(log_path))
    return "".join(outputs), model, store, log_path


def _break_get_order(monkeypatch: pytest.MonkeyPatch, store: Store) -> None:
    def broken_get_order(*args: object, **kwargs: object) -> object:
        raise RuntimeError("database exploded")

    monkeypatch.setattr(store, "get_order", broken_get_order)


# R24: the 5 tools


def test_R24a_exactly_five_tools_with_contract_names(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(tmp_path, ["Hello."])
    _say(agent, "Hi")

    names = [tool.name for tool in model.bound_tools]
    assert len(names) == 5
    assert names == ["get_order", "find_products", "check_refund", "issue_refund", "create_ticket"]
    assert names == list(TOOL_NAMES)


def test_R24b_tool_inputs_have_the_exact_names(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(tmp_path, ["Hello."])
    _say(agent, "Hi")

    by_name = {tool.name: tool for tool in model.bound_tools}
    expected = {
        "get_order": ["order_id"],
        "find_products": ["query"],
        "check_refund": ["order_id", "sku", "reason"],
        "issue_refund": ["order_id", "sku", "reason"],
        "create_ticket": ["summary", "category", "priority", "order_id"],
    }
    for name, inputs in expected.items():
        schema = by_name[name].args_schema.model_json_schema()
        assert set(schema["properties"]) == set(inputs)
    ticket_schema = by_name["create_ticket"].args_schema.model_json_schema()
    assert "order_id" not in ticket_schema.get("required", [])


def test_R24c_every_tool_has_a_real_description(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(tmp_path, ["Hello."])
    _say(agent, "Hi")

    assert len(model.bound_tools) == 5
    for tool in model.bound_tools:
        assert len((tool.description or "").strip()) >= 40


def test_R24d_get_order_runs_and_result_is_in_the_chat(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(
        tmp_path,
        [tool_call_message("get_order", {"order_id": "qb1005"}), "It is out for delivery."],
    )
    result = _say(agent, "Where is my order qb1005?")

    tool_messages = [message for message in result["messages"] if message.type == "tool"]
    assert len(tool_messages) == 1
    text = str(tool_messages[0].content)
    assert "QB-1005" in text
    assert "out_for_delivery" in text
    assert "0382-*****11" in text
    assert "0382-1679011" not in text


def test_R24e_get_order_unknown_says_not_found(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(
        tmp_path,
        [tool_call_message("get_order", {"order_id": "QB-9999"}), "I could not find that order."],
    )
    result = _say(agent, "Where is my order QB-9999?")

    tool_messages = [message for message in result["messages"] if message.type == "tool"]
    assert len(tool_messages) == 1
    assert "not found" in str(tool_messages[0].content).lower()


def test_R24f_find_products_runs(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(
        tmp_path,
        [tool_call_message("find_products", {"query": "rice"}), "Yes, we have rice."],
    )
    result = _say(agent, "Do you sell rice?")

    tool_messages = [message for message in result["messages"] if message.type == "tool"]
    assert len(tool_messages) == 1
    text = str(tool_messages[0].content)
    assert "G-201" in text
    assert "2350" in text


def test_R24g_check_refund_runs(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(
        tmp_path,
        [
            tool_call_message("check_refund", {"order_id": "QB-1003", "sku": "E-401", "reason": "damaged"}),
            "That refund is eligible.",
        ],
    )
    result = _say(agent, "Can I get a refund for the kettle?")

    tool_messages = [message for message in result["messages"] if message.type == "tool"]
    assert len(tool_messages) == 1
    text = str(tool_messages[0].content)
    assert "eligible" in text.lower()
    assert "6500" in text


def test_R24h_issue_refund_runs_the_store_refund(tmp_path: Path) -> None:
    from copilot.agent import resume_with_decision

    agent, model, store, log_path = _make_agent(
        tmp_path,
        [
            tool_call_message("issue_refund", {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}),
            "The refund is done.",
        ],
    )
    config = {"configurable": {"thread_id": "chat-1"}}
    waiting = agent.invoke(
        {"messages": [{"role": "user", "content": "Please refund my milk."}]},
        config=config,
    )
    assert waiting.get("__interrupt__")
    result = resume_with_decision(agent, config, "approve", "", str(log_path))

    tool_messages = [message for message in result["messages"] if message.type == "tool"]
    assert len(tool_messages) == 1
    text = str(tool_messages[0].content)
    assert "RF-0001" in text
    assert "520" in text
    assert store.list_refunds() == [
        {"refund_id": "RF-0001", "order_id": "QB-1001", "sku": "F-102", "reason": "damaged", "amount": 520}
    ]


def test_R24i_create_ticket_runs(tmp_path: Path) -> None:
    def run(args: dict, log_name: str) -> list[dict]:
        store = Store(today=TODAY)
        agent, model, own_store, log_path = _make_agent(
            tmp_path,
            [tool_call_message("create_ticket", args), "The ticket is made."],
            store=store,
            log_name=log_name,
        )
        _say(agent, "Please make a ticket.")
        return own_store.list_tickets()

    without_order = run(
        {"summary": "Rider was rude", "category": "complaint", "priority": "normal"},
        "without-order.jsonl",
    )
    assert without_order == [
        {
            "ticket_id": "T-0001",
            "summary": "Rider was rude",
            "category": "complaint",
            "priority": "normal",
            "order_id": None,
        }
    ]

    with_order = run(
        {
            "summary": "Rider was rude",
            "category": "complaint",
            "priority": "normal",
            "order_id": "QB-1017",
        },
        "with-order.jsonl",
    )
    assert with_order == [
        {
            "ticket_id": "T-0001",
            "summary": "Rider was rude",
            "category": "complaint",
            "priority": "normal",
            "order_id": "QB-1017",
        }
    ]


def test_R24j_tool_results_are_text(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(
        tmp_path,
        [
            tool_call_message("get_order", {"order_id": "QB-1005"}),
            tool_call_message("find_products", {"query": "rice"}),
            tool_call_message("check_refund", {"order_id": "QB-1003", "sku": "E-401", "reason": "damaged"}),
            tool_call_message("issue_refund", {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}),
            tool_call_message(
                "create_ticket",
                {"summary": "Rider was rude", "category": "complaint", "priority": "normal"},
            ),
            "All five calls are done.",
        ],
    )
    result = _say(agent, "Use all five tools.")
    assert result.get("__interrupt__")
    from copilot.agent import resume_with_decision

    result = resume_with_decision(
        agent,
        {"configurable": {"thread_id": "chat-1"}},
        "approve",
        "",
        str(log_path),
    )

    tool_messages = [message for message in result["messages"] if message.type == "tool"]
    assert len(tool_messages) == 5
    for message in tool_messages:
        assert isinstance(message.content, str)
        assert message.content.strip()
        json.loads(message.content)


# R25: instructions


def test_R25a_policies_are_in_the_instructions(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(tmp_path, ["Hello."])
    _say(agent, "Hi")

    first_call = model.received[0]
    assert first_call[0].type == "system"
    prompt = first_call[0].content
    policies = Path("data/policies.md").read_text(encoding="utf-8").strip()
    assert policies in prompt
    assert "Rs 150" in prompt
    assert "Electronics" in prompt


def test_R25b_todays_date_is_in_the_instructions(tmp_path: Path) -> None:
    for day in ("2026-12-21", "2026-12-22"):
        store = Store(today=day)
        agent, model, own_store, log_path = _make_agent(
            tmp_path,
            ["Hello."],
            store=store,
            log_name=f"{day}.jsonl",
        )
        _say(agent, "What is the date?")

        first_call = model.received[0]
        assert first_call[0].type == "system"
        assert day in first_call[0].content


def test_R25c_behaviour_rules_are_in_the_instructions(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(tmp_path, ["Hello."])
    _say(agent, "Hi")

    prompt = model.received[0][0].content.lower()
    for marker in (
        "never invent",
        "check_refund before",
        "customer's language",
        "only about quickbasket",
        "create a ticket",
        "apologise",
    ):
        assert marker in prompt, f"missing marker: {marker}"


def test_R25d_instructions_come_with_every_model_call(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(
        tmp_path,
        [tool_call_message("get_order", {"order_id": "qb1005"}), "It is out for delivery."],
    )
    _say(agent, "Where is my order qb1005?")

    assert len(model.received) == 2
    first = model.received[0][0]
    second = model.received[1][0]
    assert first.type == "system"
    assert second.type == "system"
    assert first.content == second.content


# R26: memory


def test_R26a_same_chat_remembers(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(tmp_path, ["Noted.", "No news yet."])
    _say(agent, "My order is QB-1017", "chat-a")
    _say(agent, "Any news?", "chat-a")

    second_call = model.received[1]
    assert any(message.type == "human" and "My order is QB-1017" in message.content for message in second_call)


def test_R26b_different_chat_remembers_nothing(tmp_path: Path) -> None:
    agent, model, store, log_path = _make_agent(tmp_path, ["Noted.", "I do not know."])
    _say(agent, "My order is QB-1017", "chat-1")
    _say(agent, "What was my order number?", "chat-2")

    second_call = model.received[1]
    human_texts = [message.content for message in second_call if message.type == "human"]
    assert human_texts == ["What was my order number?"]
    assert all("My order is QB-1017" not in str(message.content) for message in second_call)


def test_R26c_two_agents_share_nothing(tmp_path: Path) -> None:
    agent_a, model_a, store_a, log_a = _make_agent(
        tmp_path,
        [
            tool_call_message("create_ticket", {"summary": "Rider was rude", "category": "complaint", "priority": "normal"}),
            "Ticket made.",
            tool_call_message("issue_refund", {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}),
            "Refund made.",
            "Anything else?",
        ],
        log_name="a.jsonl",
    )
    _say(agent_a, "Please make a ticket.", "same-chat")
    waiting = _say(agent_a, "Please refund the milk.", "same-chat")
    assert waiting.get("__interrupt__")
    from copilot.agent import resume_with_decision

    resume_with_decision(
        agent_a,
        {"configurable": {"thread_id": "same-chat"}},
        "approve",
        "",
        str(log_a),
    )

    agent_b, model_b, store_b, log_b = _make_agent(tmp_path, ["Hello from B."], log_name="b.jsonl")
    _say(agent_b, "Hello B.", "same-chat")
    _say(agent_a, "One more thing.", "same-chat")

    assert len(store_a.list_tickets()) == 1
    assert len(store_a.list_refunds()) == 1
    assert store_b.list_tickets() == []
    assert store_b.list_refunds() == []
    for message in model_b.received[0]:
        assert "Please make a ticket." not in str(message.content)
        assert "Please refund the milk." not in str(message.content)
        assert "Hello from B." not in str(message.content) or message.type == "human"
    assert [message.content for message in model_b.received[0] if message.type == "human"] == ["Hello B."]
    assert all("Hello B." not in str(message.content) for message in model_a.received[4])


def test_R26d_own_checkpointer_is_used_when_given(tmp_path: Path) -> None:
    saver = InMemorySaver()
    agent, model, store, log_path = _make_agent(
        tmp_path,
        ["First reply.", "Second reply."],
        checkpointer=saver,
    )
    _say(agent, "First message", "chat-saver")
    assert saver.get_tuple({"configurable": {"thread_id": "chat-saver"}}) is not None
    _say(agent, "Second message", "chat-saver")
    assert any("First message" in str(message.content) for message in model.received[1])

    agent2, model2, store2, log_path2 = _make_agent(
        tmp_path,
        ["One.", "Two."],
        log_name="no-saver.jsonl",
    )
    _say(agent2, "Remember this", "chat-memory")
    _say(agent2, "What did I say?", "chat-memory")
    assert any("Remember this" in str(message.content) for message in model2.received[1])


def test_R26e_each_chat_has_a_new_thread_id(tmp_path: Path) -> None:
    inputs = ["hello one", "hello two", "new", "fresh chat", "exit"]
    out, model, store, log_path = _run_chat(
        tmp_path,
        ["First reply.", "Second reply.", "Third reply."],
        inputs,
    )
    lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    message_ins = [line for line in lines if line["event"] == "message_in"]
    assert len(message_ins) == 3
    ids = [line["thread_id"] for line in message_ins]
    assert ids[0] == ids[1]
    assert ids[2] != ids[0]
    assert all(ids)
    assert all("thread_id" in line for line in lines)
    assert len(model.received) == 3


# R27: terminal chat


def test_R27a_tool_steps_are_shown_while_working(tmp_path: Path) -> None:
    out, model, store, log_path = _run_chat(
        tmp_path,
        [tool_call_message("get_order", {"order_id": "qb1005"}), "Your order is out for delivery."],
        ["Where is my order qb1005?", "exit"],
    )

    assert "get_order" in out
    assert "Your order is out for delivery." in out
    assert out.index("get_order") < out.index("Your order is out for delivery.")


def test_R27b_reply_is_printed_once_at_the_end(tmp_path: Path) -> None:
    out, model, store, log_path = _run_chat(
        tmp_path,
        [tool_call_message("get_order", {"order_id": "qb1005"}), "Final reply text."],
        ["Hi", "exit"],
    )

    assert out.count("Final reply text.") == 1
    assert "get_order" in out
    assert out.index("get_order") < out.index("Final reply text.")


def test_R27c_new_and_exit_work(tmp_path: Path) -> None:
    out, model, store, log_path = _run_chat(
        tmp_path,
        ["Hello.", "Again hello."],
        ["hello", " NEW ", "again", "  ExIt  "],
    )

    assert len(model.received) == 2
    human_texts = [call[-1].content for call in model.received]
    assert human_texts == ["hello", "again"]
    assert "new" not in [text.strip().lower() for text in human_texts]
    assert "exit" not in [text.strip().lower() for text in human_texts]


def test_R27d_empty_line_is_ignored(tmp_path: Path) -> None:
    out, model, store, log_path = _run_chat(
        tmp_path,
        ["Hello there."],
        ["", "   ", "hello", "exit"],
    )

    assert len(model.received) == 1
    human_texts = [message.content for call in model.received for message in call if message.type == "human"]
    assert human_texts == ["hello"]


# R28: a broken tool


def test_R28a_broken_tool_does_not_crash_the_chat(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = Store(today=TODAY)
    _break_get_order(monkeypatch, store)
    agent, model, own_store, log_path = _make_agent(
        tmp_path,
        [tool_call_message("get_order", {"order_id": "QB-1001"}), "Sorry, something went wrong."],
        store=store,
    )

    result = _say(agent, "Where is my order?")

    assert result["messages"][-1].content == "Sorry, something went wrong."
    assert len(model.received) == 2


def test_R28b_model_gets_a_short_plain_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = Store(today=TODAY)
    _break_get_order(monkeypatch, store)
    agent, model, own_store, log_path = _make_agent(
        tmp_path,
        [tool_call_message("get_order", {"order_id": "QB-1001"}), "Sorry about that."],
        store=store,
    )

    result = _say(agent, "Where is my order?")

    tool_messages = [message for message in result["messages"] if message.type == "tool"]
    assert len(tool_messages) == 1
    text = str(tool_messages[0].content)
    assert "get_order" in text
    assert "runtime" in text.lower()
    assert "traceback" not in text.lower()
    assert ".py" not in text


def test_R28c_chat_continues_after_a_broken_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = Store(today=TODAY)
    _break_get_order(monkeypatch, store)
    agent, model, own_store, log_path = _make_agent(
        tmp_path,
        [
            tool_call_message("get_order", {"order_id": "QB-1001"}),
            "Sorry about that.",
            "Second reply.",
        ],
        store=store,
    )
    _say(agent, "Where is my order?", "chat-break")
    result = _say(agent, "Are you there?", "chat-break")

    assert result["messages"][-1].content == "Second reply."
    assert len(model.received) == 3


def test_R28d_broken_tool_is_in_the_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = Store(today=TODAY)
    _break_get_order(monkeypatch, store)
    agent, model, own_store, log_path = _make_agent(
        tmp_path,
        [tool_call_message("get_order", {"order_id": "QB-1001"}), "Sorry about that."],
        store=store,
    )
    _say(agent, "Where is my order?", "chat-log")

    lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    tool_lines = [line for line in lines if line.get("event") == "tool_call"]
    assert len(tool_lines) == 1
    assert tool_lines[0]["tool"] == "get_order"
    assert tool_lines[0]["ok"] is False

    error_lines = [line for line in lines if line.get("event") == "error"]
    assert len(error_lines) == 1
    error_line = error_lines[0]
    assert error_line["level"] == "ERROR"
    assert "where" in error_line and "error" in error_line
    details = f"{error_line['where']} {error_line['error']}".lower()
    assert "get_order" in details
    assert "runtime" in details


# R29: settings and the model


def test_R29a_no_key_or_model_name_in_the_code() -> None:
    for path in sorted(Path("copilot").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "AIza" not in text, f"key start found in {path}"
        assert "gemini-" not in text.lower(), f"model name found in {path}"


def test_R29b_agent_uses_the_model_it_is_given(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_get_model():
        raise AssertionError("the real model must not be made")

    monkeypatch.setattr(config, "get_model", fail_get_model)
    agent, model, store, log_path = _make_agent(tmp_path, ["Reply from fake."])

    result = _say(agent, "Hello")

    assert result["messages"][-1].content == "Reply from fake."
    assert len(model.received) >= 1
