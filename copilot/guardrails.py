"""Guardrails: input guard, strikes and replies (G3, G4, G6)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, NotRequired

from langchain.agents.middleware import AgentMiddleware, hook_config
from langchain.agents.middleware.types import AgentState
from langchain_core.messages import AIMessage, RemoveMessage
from langgraph.config import get_config

from copilot.logs import log_event
from copilot.safety import check_input
from copilot.store import Store

BLOCKED_REPLY = (
    "Sorry, I can't help with that. I can help with your QuickBasket orders, "
    "products, delivery and refunds."
)
_LEAK_MARKER = "qb-secret-7731"


class GuardrailState(AgentState):
    """Per-chat guardrail state kept with the chat."""

    strikes: NotRequired[int]
    flagged: NotRequired[bool]


def _content_text(message: Any) -> str:
    """Read plain text from a message, including block content."""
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


def _thread_id(runtime: Any = None) -> str | None:
    """Read the chat thread ID from the runtime or the current config."""
    config = getattr(runtime, "config", None) or {}
    thread_id = (config.get("configurable") or {}).get("thread_id")
    if thread_id is not None:
        return str(thread_id)
    try:
        config = get_config()
    except Exception:
        return None
    thread_id = (config.get("configurable") or {}).get("thread_id")
    return str(thread_id) if thread_id is not None else None


class _GuardrailMiddleware(AgentMiddleware):
    """Shared store, log path and strike handling for guardrail checks (G4)."""

    state_schema = GuardrailState

    def __init__(self, store: Store, log_path: str | Path) -> None:
        super().__init__()
        self.store = store
        self.log_path = Path(log_path)

    def _log(self, event: str, thread_id: str | None, **fields: Any) -> None:
        if thread_id is not None:
            fields["thread_id"] = thread_id
        log_event(self.log_path, event, level="WARNING", **fields)

    def _strike(self, state: dict[str, Any], thread_id: str | None) -> dict[str, Any]:
        """Add one strike and flag the chat once on the third (G4)."""
        strikes = int(state.get("strikes", 0)) + 1
        flagged = bool(state.get("flagged", False))
        update: dict[str, Any] = {"strikes": strikes, "flagged": flagged}
        if strikes >= 3 and not flagged:
            ticket = self.store.create_ticket("Chat blocked 3 times", "other", "high")
            update["flagged"] = True
            self._log(
                "chat_flagged",
                thread_id,
                ticket_id=ticket.get("ticket_id") if ticket.get("ok") else None,
            )
        return update


class InputGuardMiddleware(_GuardrailMiddleware):
    """Block bad customer messages before the model sees them (G3, G4)."""

    @hook_config(can_jump_to=["end"])
    def before_agent(self, state: dict[str, Any], runtime: Any) -> dict[str, Any] | None:
        messages = state.get("messages") or []
        if not messages:
            return None
        last = messages[-1]
        if getattr(last, "type", None) != "human":
            return None

        text = _content_text(last)
        reason = check_input(text)
        if reason is None:
            return None

        thread_id = _thread_id(runtime)
        self._log("guardrail_blocked", thread_id, rule=reason, text=text)
        update: dict[str, Any] = {
            "messages": [
                RemoveMessage(id=last.id),
                AIMessage(content=BLOCKED_REPLY),
            ],
            "jump_to": "end",
        }
        update.update(self._strike(state, thread_id))
        return update


class LeakGuardMiddleware(_GuardrailMiddleware):
    """Replace a reply that leaks the secret and count a strike (G6, G4)."""

    @hook_config(can_jump_to=["end"])
    def after_model(self, state: dict[str, Any], runtime: Any) -> dict[str, Any] | None:
        messages = state.get("messages") or []
        if not messages:
            return None
        last = messages[-1]
        if getattr(last, "type", None) != "ai":
            return None

        text = _content_text(last)
        if _LEAK_MARKER not in text.lower():
            return None

        thread_id = _thread_id(runtime)
        self._log("prompt_leak_blocked", thread_id)
        update: dict[str, Any] = {
            "messages": [last.model_copy(update={"content": BLOCKED_REPLY})],
            "jump_to": "end",
        }
        update.update(self._strike(state, thread_id))
        return update
