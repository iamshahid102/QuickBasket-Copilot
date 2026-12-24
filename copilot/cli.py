"""Terminal commands for the QuickBasket copilot (R26, R27, L8)."""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from typing import Any, Callable

from copilot.logs import FALLBACK_REPLY, log_event, summarize_logs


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


def _interrupt_requests(interrupts: Any) -> list[dict[str, Any]]:
    """Read the waiting action requests from stream or invoke interrupts (G8)."""
    requests: list[dict[str, Any]] = []
    for interrupt in interrupts or []:
        value = getattr(interrupt, "value", interrupt)
        if isinstance(value, dict):
            requests.extend(value.get("action_requests") or [])
    return requests


def _stream_run(
    agent: Any,
    run_input: Any,
    config: dict[str, Any],
    write: Callable[[str], Any],
) -> tuple[str, list[dict[str, Any]]]:
    """Run one turn, print tool steps, and return the reply and waits (R27, G8)."""
    reply = ""
    requests: list[dict[str, Any]] = []
    for update in agent.stream(
        run_input,
        config=config,
        stream_mode="updates",
    ):
        _print_tool_steps(update, write)
        interrupts = update.get("__interrupt__")
        if interrupts:
            requests.extend(_interrupt_requests(interrupts))
            continue
        for data in update.values():
            if not isinstance(data, dict):
                continue
            for message in data.get("messages", []) or []:
                if getattr(message, "type", None) == "ai":
                    message_text = _message_text(message)
                    if message_text and not getattr(message, "tool_calls", None):
                        reply = message_text
    return reply, requests


def _result_details(result: Any) -> tuple[str, list[dict[str, Any]]]:
    """Read a resumed result's reply and any new waiting refund (G8)."""
    if not isinstance(result, dict):
        return "", []
    requests = _interrupt_requests(result.get("__interrupt__"))
    reply = ""
    for message in reversed(result.get("messages", []) or []):
        if getattr(message, "type", None) == "ai" and not getattr(message, "tool_calls", None):
            text = _message_text(message)
            if text and text.strip():
                reply = text
                break
    return reply, requests


def _show_refund(request: dict[str, Any], write: Callable[[str], Any]) -> None:
    """Print the waiting refund details for staff (G8)."""
    description = str(request.get("description") or "").strip()
    if description:
        write(f"{description}\n")
        return
    args = request.get("args") or {}
    write("Refund waiting for approval\n")
    write(
        f"  order: {args.get('order_id', '')}   item: {args.get('sku', '')}   "
        f"reason: {args.get('reason', '')}\n"
    )


def _ask_approval(read: Callable[[], str], write: Callable[[str], Any]) -> str:
    """Ask until staff type approve or reject (G8)."""
    while True:
        write("Approve or reject? (approve / reject)\n")
        raw = read()
        choice = (raw or "").strip().lower()
        if choice in {"approve", "reject"}:
            return choice


def chat_loop(
    agent: Any,
    read: Callable[[], str],
    write: Callable[[str], Any],
    log_path: str | Path = "logs/copilot.jsonl",
) -> None:
    """Run the staff chat in the terminal (R26, R27, G8)."""
    from copilot.agent import resume_with_decision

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
        reply, requests = _stream_run(
            agent,
            {"messages": [{"role": "user", "content": text}]},
            config,
            write,
        )
        while requests:
            _show_refund(requests[0], write)
            decision = _ask_approval(read, write)
            reason = ""
            if decision == "reject":
                write("Reason: ")
                raw_reason = read()
                reason = (raw_reason or "").strip()
            result = resume_with_decision(agent, config, decision, reason, str(log_path))
            reply, requests = _result_details(result)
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


def _run_triage(text: str) -> int:
    """Print the triage result for one customer message (R19)."""
    if not text.strip():
        print("Please give a message to triage.")
        return 1

    from copilot.config import get_model
    from copilot.triage import triage_message

    try:
        model = get_model()
    except RuntimeError as exc:
        print(str(exc))
        return 1

    result = triage_message(text, model)
    print(f"Category: {result.category}")
    print(f"Priority: {result.priority}")
    print(f"Language: {result.language}")
    print(f"Order ID: {result.order_id or 'none'}")
    print(f"Summary: {result.summary}")
    print(f"Needs human: {result.needs_human}")
    return 0


def _run_rebuild() -> int:
    """Rebuild the help center Pinecone index from the help pages (K5)."""
    from copilot import config
    from copilot.knowledge import build_index

    try:
        embeddings = config.get_embeddings()
        client = config.get_vector_client()
        index_name = config._setting("PINECONE_INDEX")
        namespace = config._setting("PINECONE_NAMESPACE")
    except RuntimeError as exc:
        print(config._safe_error_text(exc))
        return 1

    try:
        result = build_index(
            client=client,
            embeddings=embeddings,
            index=index_name,
            namespace=namespace,
        )
    except Exception as exc:
        print(f"Help index rebuild failed: {config._safe_error_text(exc)}")
        return 1

    print(f"Help index rebuilt: {result['pages']} pages, {result['chunks']} chunks")
    return 0


def _staff_desk() -> Any:
    """Build the ticket desk from the DB_PATH setting for staff commands."""
    from copilot import config
    from copilot.tickets import TicketDesk

    return TicketDesk(db_path=config._setting("DB_PATH"))


def _print_staff_tickets(desk: Any) -> int:
    """Print open tickets, urgent first then oldest first (T11)."""
    for ticket in desk.open_tickets():
        order_id = ticket.get("order_id") or "-"
        print(
            f"{ticket['ticket_id']}  {ticket['priority']:<7}  "
            f"{ticket['reason']:<15}  {ticket['customer_id']}  "
            f"{order_id}  {ticket['summary']}"
        )
    return 0


def _print_staff_ticket(desk: Any, ticket_id: str) -> int:
    """Print every T2 field of one ticket (T11)."""
    ticket = desk.get(ticket_id)
    if ticket is None:
        print(f"Ticket {ticket_id} not found.")
        return 1
    order_id = ticket.get("order_id") or "-"
    print(f"Ticket: {ticket['ticket_id']}")
    print(f"Customer: {ticket['customer_id']}   Order: {order_id}")
    print(
        f"Reason: {ticket['reason']}   Category: {ticket['category']}   "
        f"Priority: {ticket['priority']}   Status: {ticket['status']}"
    )
    print(f"Summary: {ticket['summary']}")
    print(f"Chat summary: {ticket['chat_summary']}")
    if ticket.get("sku") is not None or ticket.get("amount") is not None:
        print(
            f"Refund: SKU {ticket.get('sku') or '-'}, "
            f"amount {ticket.get('amount') or 0}, "
            f"reason {ticket.get('refund_reason') or '-'}"
        )
    print(f"Created: {ticket['created_at']}   Updated: {ticket['updated_at']}")
    print(f"Staff reply: {ticket['staff_reply']}")
    print(f"Internal note: {ticket['internal_note']}")
    return 0


def _staff_store() -> Any:
    """Build the store from DB_PATH and STORE_TODAY for staff approvals."""
    from copilot import config
    from copilot.store import Store

    return Store(today=config.store_today(), db_path=config._setting("DB_PATH"))


def _log_ticket_updated(
    log_path: str | Path, desk: Any, ticket_id: str, status: str
) -> None:
    """Write one ticket_updated line for a staff desk change (T12)."""
    ticket = desk.get(ticket_id)
    if ticket is None:
        return
    log_event(
        log_path,
        "ticket_updated",
        level="INFO",
        customer_id=ticket.get("customer_id"),
        ticket_id=ticket_id,
        status=status,
    )


def _staff_reply(
    desk: Any, args: list[str], log_path: str | Path
) -> int:
    """Save a staff reply and log the waiting_on_customer status (T11)."""
    if len(args) < 2 or not args[1].strip():
        print("Please give a ticket ID and reply text.")
        return 1
    ticket_id = args[1]
    text = " ".join(args[2:]).strip()
    if not text:
        print("Please give the reply text.")
        return 1
    result = desk.reply(ticket_id, text)
    if not result.get("ok"):
        print(result.get("error", "Reply could not be saved."))
        return 1
    _log_ticket_updated(log_path, desk, ticket_id, "waiting_on_customer")
    print(f"Reply saved for {ticket_id}. Status: waiting_on_customer.")
    return 0


def _staff_status(
    desk: Any, args: list[str], log_path: str | Path
) -> int:
    """Change a ticket status along the T3 moves and log it (T11)."""
    if len(args) < 3 or not args[1].strip() or not args[2].strip():
        print("Please give a ticket ID and a status, like: staff status T-0001 resolved")
        return 1
    ticket_id = args[1]
    status = args[2]
    result = desk.set_status(ticket_id, status)
    if not result.get("ok"):
        print(
            f"Cannot change ticket {ticket_id} status to '{status}': "
            f"{result.get('error', 'Status change failed.')}"
        )
        return 1
    _log_ticket_updated(log_path, desk, ticket_id, status)
    print(f"Ticket {ticket_id} status changed to {status}.")
    return 0


def _staff_approve(
    desk: Any, args: list[str], log_path: str | Path
) -> int:
    """Approve a refund ticket through the shared re-check function (T11)."""
    from copilot.tickets import approve_refund_ticket

    if len(args) < 2 or not args[1].strip():
        print("Please give a ticket ID, like T-0001.")
        return 1
    ticket_id = args[1]
    try:
        store = _staff_store()
    except RuntimeError as exc:
        print(str(exc))
        return 1
    result = approve_refund_ticket(desk, store, ticket_id)
    if not result.get("ok"):
        print(result.get("error", "Refund approval failed."))
        return 1
    ticket = desk.get(ticket_id)
    customer_id = ticket.get("customer_id") if isinstance(ticket, dict) else None
    log_event(
        log_path,
        "refund_paid",
        level="INFO",
        customer_id=customer_id,
        ticket_id=ticket_id,
        refund_id=result["refund_id"],
        amount=result["amount"],
    )
    _log_ticket_updated(log_path, desk, ticket_id, "resolved")
    print(
        f"Refund {result['refund_id']} paid: {result['amount']}. "
        f"Ticket {ticket_id} resolved."
    )
    return 0


def _staff_reject(
    desk: Any, args: list[str], log_path: str | Path
) -> int:
    """Reject a refund ticket with a reason and log the status (T11)."""
    from copilot.tickets import reject_refund_ticket

    if len(args) < 2 or not args[1].strip():
        print("Please give a ticket ID and a reason.")
        return 1
    ticket_id = args[1]
    reason = " ".join(args[2:]).strip()
    result = reject_refund_ticket(desk, ticket_id, reason)
    if not result.get("ok"):
        print(result.get("error", "Refund rejection failed."))
        return 1
    _log_ticket_updated(log_path, desk, ticket_id, "resolved")
    print(f"Ticket {ticket_id} resolved: refund rejected.")
    return 0


def _run_staff(args: list[str]) -> int:
    """Run the staff desk commands against DB_PATH (T11)."""
    usage = (
        'Usage: python -m copilot.cli staff tickets | ticket T-0001 | '
        'reply T-0001 "text" | status T-0001 resolved | '
        'approve T-0001 | reject T-0001 "reason"'
    )
    if not args:
        print(usage)
        return 1
    try:
        desk = _staff_desk()
    except RuntimeError as exc:
        print(str(exc))
        return 1
    command = args[0]
    if command == "tickets":
        return _print_staff_tickets(desk)
    if command == "ticket":
        if len(args) < 2:
            print("Please give a ticket ID, like T-0001.")
            return 1
        return _print_staff_ticket(desk, args[1])
    if command == "reply":
        return _staff_reply(desk, args, _log_path())
    if command == "status":
        return _staff_status(desk, args, _log_path())
    if command == "approve":
        return _staff_approve(desk, args, _log_path())
    if command == "reject":
        return _staff_reject(desk, args, _log_path())
    print(usage)
    return 1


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
    """Run the chat, triage or logs command (R19, R27, L8)."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(
            'Usage: python -m copilot.cli chat | triage "message" | logs | logs --last 20 | rebuild-index'
        )
        return 1
    command = args[0]
    if command == "chat":
        return _run_chat()
    if command == "triage":
        return _run_triage(" ".join(args[1:]))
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
    if command == "rebuild-index":
        return _run_rebuild()
    if command == "staff":
        return _run_staff(args[1:])
    print(
        'Usage: python -m copilot.cli chat | triage "message" | logs | logs --last 20 | rebuild-index | staff tickets'
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
