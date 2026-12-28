"""Run Phase 1 staff turns and expose only the current turn's public result."""

from pathlib import Path
from threading import Lock
from typing import Any

from copilot.agent import build_agent, resume_with_decision
from copilot.cli import _interrupt_requests, _message_text
from copilot.logs import FALLBACK_REPLY, log_event
from copilot.store import Store


class NoPendingRefund(Exception):
    """The selected chat has no staff decision to resume."""


class StaffChat:
    """Keep the graph, store and per-chat synchronization local to one app."""

    def __init__(self, model: Any, store: Store, log_path: str | Path) -> None:
        self.graph = build_agent(model=model, store=store, log_path=log_path)
        self.store = store
        self.locks: dict[str, Lock] = {}


def _pending(store: Store, requests: list[dict]) -> dict | None:
    """Use the same store check as the terminal approval description."""
    if not requests:
        return None
    request = requests[0]
    args = request["args"]
    check = store.check_refund(args["order_id"], args["sku"], args["reason"])
    return {
        "tool": request["name"],
        "order_id": args["order_id"],
        "sku": args["sku"],
        "reason": args["reason"],
        "amount": check.get("amount", 0),
        "description": request["description"],
    }


def _turn(
    agent: StaffChat, chat_id: str, log_path: str | Path, *,
    message: str = "", decision: str | None = None, reason: str = "",
) -> dict:
    """Serialize each thread's check and resume so a decision cannot be replayed."""
    thread_id = f"staff:{chat_id}"
    config = {"configurable": {"thread_id": thread_id}}
    with agent.locks.setdefault(chat_id, Lock()):
        try:
            state = agent.graph.get_state(config)
            waiting = _interrupt_requests(state.interrupts)
            start = len(state.values.get("messages", []))
            if decision is not None:
                if not waiting:
                    raise NoPendingRefund
                result = resume_with_decision(agent.graph, config, decision, reason, log_path)
            elif waiting:
                return {"reply": "", "tool_steps": [], "pending_approval": _pending(agent.store, waiting)}
            else:
                result = agent.graph.invoke(
                    {"messages": [{"role": "user", "content": message}]}, config=config
                )

            requests = _interrupt_requests(result.get("__interrupt__"))
            pending = _pending(agent.store, requests)
            messages = result["messages"][start:]
            steps = [m.name for m in messages if m.type == "tool" and m.name]
            reply = ""
            if not pending:
                if messages and messages[-1].type == "ai":
                    reply = _message_text(messages[-1])
                if not reply.strip():
                    reply = FALLBACK_REPLY
            return {"reply": reply, "tool_steps": steps, "pending_approval": pending}
        except NoPendingRefund:
            raise
        except Exception as exc:
            log_event(log_path, "error", thread_id=thread_id,
                      where="staff chat", error=type(exc).__name__)
            return {"reply": FALLBACK_REPLY, "tool_steps": [], "pending_approval": None}


def run_staff_message(agent: StaffChat, chat_id: str, message: str, log_path: str | Path) -> dict:
    """Start a staff turn or re-display its outstanding decision."""
    return _turn(agent, chat_id, log_path, message=message)


def resume_staff_message(
    agent: StaffChat, chat_id: str, decision: str, reason: str, log_path: str | Path,
) -> dict:
    """Continue a paused staff turn with the selected decision."""
    return _turn(agent, chat_id, log_path, decision=decision, reason=reason)
