"""Log writing and summary for the copilot (L1 to L8)."""

from __future__ import annotations

import json
import re
import time
from collections import deque
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import ToolMessage
from langgraph.config import get_config

from copilot import config
from copilot.safety import mask_pii

_VALID_LEVELS = {"INFO", "WARNING", "ERROR"}
_TEXT_LIMITS = {"message_in": 500, "message_out": 500, "guardrail_blocked": 200}
FALLBACK_REPLY = "Sorry, something went wrong. Please try again."


# Keep injected credentials local to the current request, including agent callbacks.
request_password: ContextVar[str] = ContextVar("request_password", default="")


def redact_credentials(text: str) -> str:
    """Hide configured keys, the current staff password and session tokens."""
    password = request_password.get()
    if password:
        text = text.replace(password, "[PASSWORD]")
    # Both session types use token_urlsafe(32), producing 43 URL-safe characters.
    text = re.sub(r"(?<![\w-])[A-Za-z0-9_-]{43}(?![\w-])", "[TOKEN]", text)
    return config.redact_secrets(text)


def _clean_text(text: str) -> str:
    """Remove API key values and hide personal data in text (L4)."""
    return mask_pii(redact_credentials(text))


def _clean(value: Any) -> Any:
    """Clean every string inside dicts and lists (L4)."""
    if isinstance(value, str):
        return _clean_text(value)
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            clean_key = _clean_text(key) if isinstance(key, str) else key
            cleaned[clean_key] = _clean(item)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [_clean(item) for item in value]
    return value


def log_event(path: str | Path, event: str, level: str = "INFO", **fields: Any) -> dict:
    """Write one JSON line with personal data hidden and return it (L1 to L5)."""
    if not isinstance(level, str) or level not in _VALID_LEVELS:
        raise ValueError("level must be INFO, WARNING or ERROR")
    if event == "error":
        level = "ERROR"

    cleaned_fields = {}
    for key, value in fields.items():
        if key == "thread_id" and value is None:
            continue
        cleaned_fields[key] = _clean(value)

    text_limit = _TEXT_LIMITS.get(event)
    if text_limit is not None and isinstance(cleaned_fields.get("text"), str):
        cleaned_fields["text"] = cleaned_fields["text"][:text_limit]

    line: dict[str, Any] = {
        "time": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "level": level,
        "event": event,
    }
    if "thread_id" in cleaned_fields:
        line["thread_id"] = cleaned_fields.pop("thread_id")
    line.update(cleaned_fields)

    log_path = Path(path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    return line


def format_log_line(line: dict[str, Any]) -> str:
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

    text = " ".join(part for part in parts if part != "")
    return _clean_text(text).replace("\n", " ").replace("\r", " ")


def last_log_lines(
    path: str | Path, count: int, *, include_error_details: bool = True,
) -> list[str]:
    """Keep the last valid records in file order, skipping incomplete writes."""
    source = Path(path)
    if count <= 0 or not source.is_file():
        return []
    recent: deque[dict] = deque(maxlen=count)
    with source.open(encoding="utf-8") as handle:
        for raw in handle:
            try:
                record = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                if not include_error_details and record.get("event") == "error":
                    # Older logs may contain exception messages and local paths (SB10).
                    record["where"] = "Operation failed."
                    record.pop("error", None)
                recent.append(record)
    return [format_log_line(record) for record in recent]


def summarize_logs(path: str | Path) -> dict:
    """Count log events by kind; missing files give zeros (L7)."""
    summary = {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }
    log_path = Path(path)
    if not log_path.is_file():
        return summary

    for raw_line in log_path.read_text(encoding="utf-8").splitlines():
        if not raw_line.strip():
            continue
        try:
            line = json.loads(raw_line)
        except json.JSONDecodeError:
            continue
        if not isinstance(line, dict):
            continue

        event = line.get("event")
        if event == "message_in":
            summary["messages_in"] += 1
        elif event == "message_out":
            summary["messages_out"] += 1
        elif event == "tool_call":
            summary["tool_calls"] += 1
            if line.get("ok") is False:
                summary["tool_errors"] += 1
        elif event in {"guardrail_blocked", "prompt_leak_blocked"}:
            summary["blocked"] += 1
        elif event == "approval" and line.get("tool") == "issue_refund":
            decision = line.get("decision")
            if decision in {"approve", "auto"}:
                summary["refunds_approved"] += 1
            elif decision == "reject":
                summary["refunds_rejected"] += 1
        if line.get("level") == "ERROR":
            summary["errors"] += 1

    return summary


def _content_text(message: Any) -> str:
    """Read text from a message, including block content."""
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


def _current_thread_id() -> str | None:
    """Read the thread ID of the current agent run, if there is one."""
    try:
        config = get_config()
    except Exception:
        return None
    configurable = config.get("configurable") or {}
    return configurable.get("thread_id")


def _context_customer_id(runtime: Any) -> str | None:
    """Read the logged-in customer ID from an agent runtime context, if present."""
    context = getattr(runtime, "context", None)
    value = getattr(context, "customer_id", None)
    return value if isinstance(value, str) and value else None


class LogMiddleware(AgentMiddleware):
    """Log one chat turn and every tool call, including broken tools (L3 to L5)."""

    def __init__(self, log_path: str | Path) -> None:
        super().__init__()
        self.log_path = Path(log_path)

    def _write(
        self,
        event: str,
        thread_id: str | None = None,
        customer_id: str | None = None,
        **fields: Any,
    ) -> None:
        chat_id = thread_id if thread_id is not None else _current_thread_id()
        if chat_id is not None:
            fields["thread_id"] = chat_id
        if customer_id is not None:
            fields["customer_id"] = customer_id
        log_event(self.log_path, event, **fields)

    def before_agent(self, state: dict[str, Any], runtime: Any) -> dict[str, Any] | None:
        messages = state.get("messages") or []
        if messages:
            last = messages[-1]
            if getattr(last, "type", None) == "human":
                text = _content_text(last)
                self._write(
                    "message_in",
                    customer_id=_context_customer_id(runtime),
                    text=text,
                    chars=len(text),
                )
        return None

    def after_agent(self, state: dict[str, Any], runtime: Any) -> dict[str, Any] | None:
        messages = state.get("messages") or []
        if messages:
            last = messages[-1]
            if getattr(last, "type", None) == "ai":
                text = _content_text(last)
                if not text.strip():
                    text = FALLBACK_REPLY
                self._write(
                    "message_out",
                    customer_id=_context_customer_id(runtime),
                    text=text,
                )
        return None

    def wrap_tool_call(self, request: Any, handler: Any) -> Any:
        tool_call = getattr(request, "tool_call", {}) or {}
        tool_name = tool_call.get("name") or getattr(getattr(request, "tool", None), "name", "tool")
        args = tool_call.get("args") or {}
        runtime = getattr(request, "runtime", None)
        customer_id = _context_customer_id(runtime)
        config = getattr(runtime, "config", None) or {}
        thread_id = (config.get("configurable") or {}).get("thread_id") or _current_thread_id()
        started = time.perf_counter()
        try:
            result = handler(request)
        except Exception as exc:
            ms = max(0, int((time.perf_counter() - started) * 1000))
            self._write(
                "tool_call",
                thread_id,
                customer_id,
                tool=tool_name,
                args=args,
                ok=False,
                ms=ms,
            )
            self._write(
                "error",
                thread_id,
                customer_id,
                where=f"tool {tool_name}",
                error=f"{type(exc).__name__}: {exc}",
            )
            raise

        ms = max(0, int((time.perf_counter() - started) * 1000))
        failed = isinstance(result, ToolMessage) and getattr(result, "status", None) == "error"
        self._write(
            "tool_call",
            thread_id,
            customer_id,
            tool=tool_name,
            args=args,
            ok=not failed,
            ms=ms,
        )
        if failed:
            self._write(
                "error",
                thread_id,
                customer_id,
                where=f"tool {tool_name}",
                error=str(result.content),
            )
        return result
