"""Terminal commands for the QuickBasket copilot (R26, R27, L8)."""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from typing import Any, Callable

from copilot.logs import FALLBACK_REPLY, summarize_logs


def _message_text(message: Any) -> str:
    """Read plain text from a message."""
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    return str(content or "")


def _print_tool_steps(update: dict[str, Any], write: Callable[[str], Any]) -> None:
    """Print one line for each tool the model asks to use in an update (R27)."""
    for data in update.values():
        if not isinstance(data, dict):
            continue
        for message in data.get("messages", []) or []:
            if getattr(message, "type", None) != "ai":
                continue
            for call in getattr(message, "tool_calls", None) or []:
                if isinstance(call, dict):
                    name = call.get("name", "tool")
                else:
                    name = getattr(call, "name", "tool")
                write(f"...using {name}\n")


def chat_loop(
    agent: Any,
    read: Callable[[], str],
    write: Callable[[str], Any],
    log_path: str | Path = "logs/copilot.jsonl",
) -> None:
    """Run the staff chat in the terminal (R26, R27)."""
    thread_id = str(uuid.uuid4())
    while True:
        raw = read()
        if raw is None:
            break
        text = raw.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered == "exit":
            break
        if lowered == "new":
            thread_id = str(uuid.uuid4())
            write("New chat started.\n")
            continue

        config = {"configurable": {"thread_id": thread_id}}
        reply = ""
        for update in agent.stream(
            {"messages": [{"role": "user", "content": text}]},
            config=config,
            stream_mode="updates",
        ):
            _print_tool_steps(update, write)
            for data in update.values():
                if not isinstance(data, dict):
                    continue
                for message in data.get("messages", []) or []:
                    if getattr(message, "type", None) == "ai":
                        message_text = _message_text(message)
                        if message_text and not getattr(message, "tool_calls", None):
                            reply = message_text
        if not reply.strip():
            reply = FALLBACK_REPLY
        write(f"{reply}\n")


def _log_path() -> Path:
    """Return the default log file path."""
    return Path("logs/copilot.jsonl")


def _format_log_line(line: dict[str, Any]) -> str:
    """Turn one log record into one short readable line (L8)."""
    time_text = str(line.get("time", ""))
    if len(time_text) >= 19 and "T" in time_text:
        time_text = time_text[11:19]
    event = str(line.get("event", "?"))
    level = str(line.get("level", "?"))
    parts = [time_text, level, event]

    if event in {"message_in", "message_out"}:
        parts.append(str(line.get("text", "")))
    elif event == "tool_call":
        status = "failed" if line.get("ok") is False else "ok"
        parts.append(f"{line.get('tool', '')} {status} {line.get('ms', 0)}ms")
        if line.get("args") is not None:
            parts.append("args=" + json.dumps(line["args"], ensure_ascii=False))
    elif event == "approval":
        parts.append(f"{line.get('tool', '')} {line.get('decision', '')} {line.get('reason', '')}")
    elif event == "guardrail_blocked":
        parts.append(f"{line.get('rule', '')} {line.get('text', '')}")
    elif event == "chat_flagged":
        parts.append(f"ticket={line.get('ticket_id', '')}")
    elif event == "error":
        parts.append(f"{line.get('where', '')} {line.get('error', '')}")

    return " ".join(part for part in parts if part != "").replace("\n", " ")


def _show_summary(path: Path) -> int:
    """Print the eight summary numbers, or a friendly message (L7, L8)."""
    if not path.is_file():
        print("No log yet.")
        return 0
    summary = summarize_logs(path)
    for name, value in summary.items():
        print(f"{name}: {value}")
    return 0


def _show_last(path: Path, count: int) -> int:
    """Print the last few log records as readable lines (L8)."""
    if not path.is_file():
        print("No log yet.")
        return 0
    raw_lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for raw in raw_lines[-max(0, count):]:
        try:
            line = json.loads(raw)
        except json.JSONDecodeError:
            print(raw)
            continue
        if isinstance(line, dict):
            print(_format_log_line(line))
        else:
            print(raw)
    return 0


def _run_chat() -> int:
    """Start the real terminal chat with the configured model."""
    from copilot.agent import build_agent
    from copilot.config import get_model
    from copilot.store import Store

    try:
        store = Store()
        model = get_model()
    except RuntimeError as exc:
        print(str(exc))
        return 1

    log_path = _log_path()
    agent = build_agent(model=model, store=store, log_path=str(log_path))

    def read() -> str:
        try:
            return input("You: ")
        except EOFError:
            return "exit"

    chat_loop(agent, read, lambda text: print(text, end=""), str(log_path))
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the chat or logs command (R27, L8)."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("Usage: python -m copilot.cli chat | logs | logs --last 20")
        return 1
    command = args[0]
    if command == "chat":
        return _run_chat()
    if command == "logs":
        path = _log_path()
        if "--last" in args:
            index = args.index("--last")
            try:
                count = int(args[index + 1])
            except (IndexError, ValueError):
                print("Usage: python -m copilot.cli logs --last 20")
                return 1
            return _show_last(path, count)
        return _show_summary(path)
    print("Usage: python -m copilot.cli chat | logs | logs --last 20")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
