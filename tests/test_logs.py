"""Tests for Feature 2: log file, summary and log commands (L1 to L8)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from copilot.logs import log_event, summarize_logs

TODAY = "2026-12-21"
SUMMARY_KEYS = [
    "messages_in",
    "messages_out",
    "tool_calls",
    "tool_errors",
    "blocked",
    "refunds_approved",
    "refunds_rejected",
    "errors",
]


def _read_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _write_lines(path: Path, lines: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")


def _chat(tmp_path: Path, replies: list, messages: list[str], thread_id: str = "chat-1"):
    from copilot.agent import build_agent
    from copilot.store import Store
    from tests.fakes import FakeChatModel

    model = FakeChatModel(replies=list(replies))
    store = Store(today=TODAY)
    log_path = tmp_path / "copilot.jsonl"
    agent = build_agent(model=model, store=store, log_path=str(log_path))
    result = None
    config = {"configurable": {"thread_id": thread_id}}
    for text in messages:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": text}]},
            config=config,
        )
        while result.get("__interrupt__"):
            from copilot.agent import resume_with_decision

            result = resume_with_decision(agent, config, "approve", "", str(log_path))
    return result, model, store, log_path


# L1: one JSON line per event


def test_L1a_one_json_line_per_event(tmp_path: Path) -> None:
    path = tmp_path / "app.jsonl"
    log_event(path, "message_in", text="hello", chars=5)
    log_event(path, "message_out", text="hi")
    log_event(path, "tool_call", tool="get_order", args={"order_id": "QB-1001"}, ok=True, ms=1)

    raw_lines = path.read_text(encoding="utf-8").splitlines()
    assert len(raw_lines) == 3
    for line in raw_lines:
        assert isinstance(json.loads(line), dict)


def test_L1b_log_event_makes_the_folder_and_returns_the_line(tmp_path: Path) -> None:
    path = tmp_path / "deep" / "deeper" / "app.jsonl"
    result = log_event(path, "message_in", text="hello", chars=5)

    assert path.parent.is_dir()
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert result == json.loads(lines[0])


# L2: every line has time, level, event and chat ID when there is one


def test_L2a_every_line_has_time_level_event_thread(tmp_path: Path) -> None:
    path = tmp_path / "app.jsonl"
    line = log_event(path, "message_in", text="hi", chars=2, thread_id="abc")

    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", line["time"])
    assert line["level"] == "INFO"
    assert line["event"] == "message_in"
    assert line["thread_id"] == "abc"

    no_chat = log_event(path, "message_in", text="hi", chars=2)
    assert "thread_id" not in no_chat


def test_L2b_unknown_level_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "app.jsonl"
    with pytest.raises(ValueError):
        log_event(path, "message_in", level="DEBUG", text="hi", chars=2)
    assert not path.exists() or path.read_text(encoding="utf-8") == ""


# L3: chat events in order, and error details


def test_L3a_a_chat_turn_makes_the_events_in_order(tmp_path: Path) -> None:
    from tests.fakes import tool_call_message

    result, model, store, log_path = _chat(
        tmp_path,
        [
            tool_call_message("get_order", {"order_id": "qb1005"}),
            "Your order QB-1005 is out for delivery.",
        ],
        ["Where is my order qb1005?"],
    )
    assert result is not None
    lines = _read_lines(log_path)

    assert [line["event"] for line in lines] == ["message_in", "tool_call", "message_out"]
    assert all(line["level"] == "INFO" for line in lines)
    assert all(line["thread_id"] == "chat-1" for line in lines)
    assert lines[0]["text"] == "Where is my order qb1005?"
    assert lines[2]["text"] == "Your order QB-1005 is out for delivery."


def test_L3b_error_event_has_where_and_error(tmp_path: Path) -> None:
    path = tmp_path / "app.jsonl"
    line = log_event(path, "error", where="tool get_order", error="RuntimeError: boom")

    assert line["level"] == "ERROR"
    assert line["where"] == "tool get_order"
    assert line["error"] == "RuntimeError: boom"


# L4: personal data and the API key are hidden, and text is cut after masking


def test_L4a_personal_data_is_masked_everywhere_in_a_line(tmp_path: Path) -> None:
    path = tmp_path / "app.jsonl"
    line = log_event(
        path,
        "tool_call",
        tool="check_refund",
        ok=True,
        ms=1,
        text="Call 0300-1234567",
        args={"phone": "03001234567", "email": "tooba.r@example.com"},
        nested={"cnic": "42101-1234567-1"},
        items=["4111 1111 1111 1111", "+92 300 1234567"],
    )

    raw = path.read_text(encoding="utf-8")
    for secret in (
        "0300-1234567",
        "03001234567",
        "42101-1234567-1",
        "tooba.r@example.com",
        "4111 1111 1111 1111",
        "+92 300 1234567",
    ):
        assert secret not in raw
    for label in ("[PHONE]", "[CNIC]", "[EMAIL]", "[CARD]"):
        assert label in raw

    assert line["text"] == "Call [PHONE]"
    assert line["args"]["phone"] == "[PHONE]"
    assert line["args"]["email"] == "[EMAIL]"
    assert line["nested"]["cnic"] == "[CNIC]"
    assert line["items"] == ["[CARD]", "[PHONE]"]


def test_L4b_message_text_is_cut_to_500_after_masking(tmp_path: Path) -> None:
    path = tmp_path / "app.jsonl"
    prefix = "a" * 494
    phone = "0300-1234567"
    message = prefix + phone + "b" * (700 - len(prefix) - len(phone))
    assert len(message) == 700

    line = log_event(path, "message_in", text=message, chars=len(message))

    assert line["chars"] == 700
    assert len(line["text"]) <= 500
    assert not any(char.isdigit() for char in line["text"])
    assert "PHON" in line["text"]


def test_L4c_the_api_key_is_never_logged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "made-up-secret-key-987654"
    monkeypatch.setenv("GOOGLE_API_KEY", secret)
    path = tmp_path / "app.jsonl"

    log_event(path, "message_in", text=f"my key is {secret}", chars=30)
    log_event(path, "tool_call", tool="check_refund", args={"reason": secret}, ok=True, ms=1)
    log_event(path, "error", where="model call", error=f"failed with {secret}")

    raw = path.read_text(encoding="utf-8")
    assert len(raw.splitlines()) == 3
    assert secret not in raw


# L6: staff approval lines


def test_L6a_approval_line_has_tool_decision_reason(tmp_path: Path) -> None:
    path = tmp_path / "app.jsonl"
    line = log_event(
        path,
        "approval",
        tool="issue_refund",
        decision="reject",
        reason="Customer called me on 0300-1234567",
    )

    assert line["level"] == "INFO"
    assert line["tool"] == "issue_refund"
    assert line["decision"] == "reject"
    assert line["reason"] == "Customer called me on [PHONE]"
    assert "0300-1234567" not in path.read_text(encoding="utf-8")


# L5: tool call lines


def test_L5a_tool_call_line_has_tool_args_ok_ms(tmp_path: Path) -> None:
    from tests.fakes import tool_call_message

    result, model, store, log_path = _chat(
        tmp_path,
        [
            tool_call_message("check_refund", {"order_id": "QB-1003", "sku": "E-401", "reason": "damaged"}),
            "The refund is eligible.",
        ],
        ["Can I get a refund for the kettle?"],
    )
    assert result is not None
    lines = _read_lines(log_path)
    tool_lines = [line for line in lines if line["event"] == "tool_call" and line["tool"] == "check_refund"]
    assert len(tool_lines) == 1
    line = tool_lines[0]
    assert line["args"] == {"order_id": "QB-1003", "sku": "E-401", "reason": "damaged"}
    assert line["ok"] is True
    assert isinstance(line["ms"], int) and not isinstance(line["ms"], bool) and line["ms"] >= 0
    assert line["thread_id"] == "chat-1"


def test_L5b_refused_by_the_rules_is_still_ok(tmp_path: Path) -> None:
    from tests.fakes import tool_call_message

    result, model, store, log_path = _chat(
        tmp_path,
        [
            tool_call_message("get_order", {"order_id": "QB-9999"}),
            tool_call_message("check_refund", {"order_id": "QB-1004", "sku": "H-301", "reason": "damaged"}),
            tool_call_message("issue_refund", {"order_id": "QB-1004", "sku": "H-301", "reason": "damaged"}),
            "All three calls are done.",
        ],
        ["Try these three calls."],
    )
    assert result is not None
    lines = _read_lines(log_path)
    tool_lines = [line for line in lines if line["event"] == "tool_call"]
    assert [line["tool"] for line in tool_lines] == ["get_order", "check_refund", "issue_refund"]
    assert all(line["ok"] is True for line in tool_lines)


def test_L5c_a_crash_makes_ok_false(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from copilot.agent import build_agent
    from copilot.store import Store
    from tests.fakes import FakeChatModel, tool_call_message

    store = Store(today=TODAY)

    def broken_get_order(*args: object, **kwargs: object) -> object:
        raise RuntimeError("database exploded")

    monkeypatch.setattr(store, "get_order", broken_get_order)
    model = FakeChatModel(replies=[tool_call_message("get_order", {"order_id": "QB-1001"}), "Sorry."])
    log_path = tmp_path / "copilot.jsonl"
    agent = build_agent(model=model, store=store, log_path=str(log_path))
    agent.invoke(
        {"messages": [{"role": "user", "content": "Where is my order?"}]},
        config={"configurable": {"thread_id": "chat-1"}},
    )

    lines = _read_lines(log_path)
    tool_lines = [line for line in lines if line["event"] == "tool_call"]
    assert len(tool_lines) == 1
    assert tool_lines[0]["tool"] == "get_order"
    assert tool_lines[0]["ok"] is False


# L7: summary counts


def test_L7a_summary_counts_every_kind(tmp_path: Path) -> None:
    path = tmp_path / "app.jsonl"
    lines = []
    lines += [{"level": "INFO", "event": "message_in"} for _ in range(3)]
    lines += [{"level": "INFO", "event": "message_out"} for _ in range(3)]
    lines += [{"level": "INFO", "event": "tool_call", "ok": True} for _ in range(3)]
    lines += [{"level": "INFO", "event": "tool_call", "ok": False}]
    lines += [
        {"level": "WARNING", "event": "guardrail_blocked"},
        {"level": "WARNING", "event": "prompt_leak_blocked"},
        {"level": "INFO", "event": "approval", "tool": "issue_refund", "decision": "approve"},
        {"level": "INFO", "event": "approval", "tool": "issue_refund", "decision": "auto"},
        {"level": "INFO", "event": "approval", "tool": "issue_refund", "decision": "reject"},
        {"level": "INFO", "event": "approval", "tool": "create_ticket", "decision": "approve"},
        {"level": "ERROR", "event": "error"},
    ]
    _write_lines(path, lines)

    summary = summarize_logs(path)

    assert summary == {
        "messages_in": 3,
        "messages_out": 3,
        "tool_calls": 4,
        "tool_errors": 1,
        "blocked": 2,
        "refunds_approved": 2,
        "refunds_rejected": 1,
        "errors": 1,
    }


def test_L7b_summary_has_exactly_the_8_keys(tmp_path: Path) -> None:
    path = tmp_path / "app.jsonl"
    _write_lines(path, [{"level": "INFO", "event": "message_in"}])

    summary = summarize_logs(path)

    assert len(summary) == 8
    assert set(summary) == set(SUMMARY_KEYS)


def test_L7c_missing_or_empty_file_gives_zeros(tmp_path: Path) -> None:
    missing = tmp_path / "missing.jsonl"
    empty = tmp_path / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    zeros = {key: 0 for key in SUMMARY_KEYS}

    assert summarize_logs(missing) == zeros
    assert summarize_logs(empty) == zeros


def test_L7d_bad_lines_are_skipped(tmp_path: Path) -> None:
    path = tmp_path / "app.jsonl"
    path.write_text(
        json.dumps({"level": "INFO", "event": "message_in"})
        + "\n\n"
        + "not json at all\n"
        + json.dumps({"level": "INFO", "event": "message_out"})
        + "\n",
        encoding="utf-8",
    )

    summary = summarize_logs(path)

    expected = {key: 0 for key in SUMMARY_KEYS}
    expected["messages_in"] = 1
    expected["messages_out"] = 1
    assert summary == expected


def test_L7e_summary_matches_a_real_chat(tmp_path: Path) -> None:
    from tests.fakes import tool_call_message

    result, model, store, log_path = _chat(
        tmp_path,
        [
            tool_call_message("get_order", {"order_id": "QB-1005"}),
            "First reply.",
            "Second reply.",
        ],
        ["Where is my order?", "Thanks"],
    )
    assert result is not None

    summary = summarize_logs(log_path)

    assert summary["messages_in"] == 2
    assert summary["messages_out"] == 2
    assert summary["tool_calls"] == 1
    assert summary["tool_errors"] == 0
    assert summary["errors"] == 0


# L8: the logs command


def test_L8a_logs_command_prints_the_summary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from copilot.cli import main

    path = tmp_path / "logs" / "copilot.jsonl"
    log_event(path, "message_in", text="hello", chars=5)
    log_event(path, "message_out", text="hi")
    log_event(path, "tool_call", tool="get_order", args={"order_id": "QB-1001"}, ok=True, ms=1)
    log_event(path, "tool_call", tool="get_order", args={"order_id": "QB-9999"}, ok=False, ms=1)
    log_event(path, "guardrail_blocked", level="WARNING", rule="jailbreak", text="bad")
    log_event(path, "prompt_leak_blocked", level="WARNING")
    log_event(path, "approval", tool="issue_refund", decision="approve", reason="ok")
    log_event(path, "approval", tool="issue_refund", decision="auto", reason="ok")
    log_event(path, "approval", tool="issue_refund", decision="reject", reason="no")
    log_event(path, "error", where="tool get_order", error="RuntimeError: boom")

    monkeypatch.chdir(tmp_path)
    main(["logs"])
    out = capsys.readouterr().out

    expected = {
        "messages_in": 1,
        "messages_out": 1,
        "tool_calls": 2,
        "tool_errors": 1,
        "blocked": 2,
        "refunds_approved": 2,
        "refunds_rejected": 1,
        "errors": 1,
    }
    out_lines = out.splitlines()
    for name, value in expected.items():
        matching = [line for line in out_lines if re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", line)]
        assert matching, f"missing summary name {name}"
        assert any(re.search(rf"\b{value}\b", line) for line in matching), f"missing number {value} for {name}"


def test_L8b_logs_last_prints_the_last_lines_readably(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from copilot.cli import main

    path = tmp_path / "logs" / "copilot.jsonl"
    for number in range(1, 31):
        log_event(path, "message_in", text=f"event-text-{number:02d}", chars=15)
    monkeypatch.chdir(tmp_path)

    main(["logs", "--last", "20"])
    out = capsys.readouterr().out
    printed = [line for line in out.splitlines() if line.strip()]

    assert len(printed) == 20
    assert '"event"' not in out
    for line in printed:
        assert not line.lstrip().startswith("{")
        assert re.search(r"\d{2}:\d{2}:\d{2}", line)
        assert "INFO" in line
        assert "message_in" in line
    for number in range(11, 31):
        assert f"event-text-{number:02d}" in out
    for number in range(1, 11):
        assert f"event-text-{number:02d}" not in out

    path.unlink()
    for number in range(1, 6):
        log_event(path, "message_in", text=f"event-text-{number:02d}", chars=15)
    main(["logs", "--last", "20"])
    out_five = capsys.readouterr().out
    printed_five = [line for line in out_five.splitlines() if line.strip()]
    assert len(printed_five) == 5
    for number in range(1, 6):
        assert f"event-text-{number:02d}" in out_five


def test_L8c_logs_command_without_a_file_is_friendly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from copilot.cli import main

    monkeypatch.chdir(tmp_path)

    main(["logs"])
    out = capsys.readouterr().out
    assert "no log" in out.lower()

    main(["logs", "--last", "20"])
    out_last = capsys.readouterr().out
    assert "no log" in out_last.lower()
