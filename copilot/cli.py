"""Terminal commands for the QuickBasket copilot (R26, R27, L8)."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Callable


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
        write(f"{reply}\n")
