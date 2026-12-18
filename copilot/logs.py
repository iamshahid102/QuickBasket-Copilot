"""Log writing and summary for the copilot (L1 to L8)."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from copilot.safety import mask_pii

_VALID_LEVELS = {"INFO", "WARNING", "ERROR"}
_TEXT_LIMITS = {"message_in": 500, "message_out": 500, "guardrail_blocked": 200}


def _clean_text(text: str) -> str:
    """Remove the API key value and hide personal data in text (L4)."""
    secret = os.getenv("GOOGLE_API_KEY", "").strip()
    if secret:
        text = text.replace(secret, "[KEY]")
    return mask_pii(text)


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
