# Plan: Tickets, handover and staff desk

- Spec: specs/06-tickets/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
- One SQLite file (`DB_PATH`) holds all saved data. `TicketDesk(db_path=":memory:")` owns the customer `tickets` table using `sqlite3` from Python's standard library (small functions, no ORM). `Store(..., db_path=None)` keeps Phase 1 behaviour in memory; with `db_path` it saves refunds and Phase 1 tickets in the same SQLite file and loads them again on start (X3, R13).
- Ticket fields, statuses and moves follow T2 and T3 exactly (`STATUSES`, `MOVES`). Ticket numbers use the next `T-####` from the table (max + 1); refund numbers in `Store` use the next `RF-####` from the saved refunds.
- Handover: `detect_handover(text)` checks safety words (R21), then legal words (R22), then T5 person phrases. `POST /api/chat` runs it before the agent; the customer `create_ticket` tool covers AI-requested reasons. T7 dedupe happens inside `desk.create` (one open ticket per customer+order, or customer+reason when no order).
- Triage (T6, X4): a helper in `tickets.py` (for example `create_with_triage(desk, model, customer_id, reason, summary, message, ...)`) calls `triage_message(message, model)` once, keeps the higher priority, uses the triage category/order ID as the spec says, and falls back to reason defaults if triage fails. `desk.create` itself does not call the model; it stays testable without one. Existing T7 tickets do not call triage again.
- Customer refunds (T8, X2): `request_refund` tool (in `customer_agent.py`) checks the order belongs to the runtime customer, calls `store.check_refund`, and then:
  - not eligible → `{"result": "refused", "message": ...}`;
  - amount ≤ 1000 → `store.issue_refund` → `{"result": "paid", "refund_id", "amount"}`;
  - amount > 1000 → `create_with_triage` with reason `refund_review`, `refund={"sku", "amount", "refund_reason"}` → `{"result": "ticket", "ticket_id", "status", "amount"}`.
  The Rs 1,000 threshold is a constant like `AUTO_REFUND_LIMIT = 1000` in one place; never inside a prompt.
- Staff desk: functions `approve_refund_ticket`, `reject_refund_ticket` and `TicketDesk` methods `open_tickets`, `reply`, `add_note`, `set_status`, plus CLI subcommands in `copilot/cli.py`. Approving calls `store.issue_refund` (all rules again) and only marks the ticket resolved on success. Staff commands read `DB_PATH` from settings.
- Logging (T12): ticket and refund log events are written by the caller layers that already have `log_path` (the customer tools, `api.py`, and the staff CLI). `TicketDesk` itself stays free of log paths so direct unit tests do not write log files; API/tool/CLI tests pass `tmp_path` log files. Log lines include `customer_id` when a customer is known, masked text and never tokens/keys.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/tickets.py | new | `REASONS`, `STATUSES`, `MOVES`, `detect_handover`, `TicketDesk`, `approve_refund_ticket`, `reject_refund_ticket`, triage helper |
| copilot/store.py | changed | `Store(db_path=None)` saves/loads refunds and Phase 1 tickets in SQLite (X3, R13) |
| copilot/customer_agent.py | changed | `request_refund` tool (T8), `create_ticket` tool with triage + T7, `check_my_tickets`, log events `refund_paid`/`refund_ticket`/`ticket_created` |
| copilot/api.py | changed | pre-agent `detect_handover` ticket creation, T9 ticket sentence in reply, `ticket` field in chat response, ticket/refund logs |
| copilot/cli.py | changed | `staff tickets`, `staff ticket`, `staff reply`, `staff status`, `staff approve`, `staff reject` (T11) |
| tests/test_tickets.py | new | tests for T1 to T13 (with fakes, tmp SQLite and CLI capsys) |
| tests/test_api.py | changed | T4-g/h, T8/T9/T10/T13 checks through the backend |
| tests/test_customer_agent.py | changed | T8 tool result shapes, T13 tool list check |

## 3. Data
Ticket row (SQLite table `tickets`):
```json
{
  "ticket_id": "T-0001",
  "customer_id": "C-103",
  "order_id": "QB-1003",
  "category": "refund",
  "priority": "high",
  "status": "open",
  "reason": "refund_review",
  "summary": "Kettle not working",
  "chat_summary": "My kettle is not working",
  "created_at": "2026-12-21T14:05:09",
  "updated_at": "2026-12-21T14:05:09",
  "staff_reply": "",
  "internal_note": "",
  "sku": "E-401",
  "amount": 6500,
  "refund_reason": "not_working"
}
```
- `desk.for_customer(customer_id)` returns only:
  ```json
  {"ticket_id": "T-0001", "status": "open", "summary": "Kettle not working", "order_id": "QB-1003", "staff_reply": ""}
  ```
- Store SQLite tables: `refunds` (`refund_id`, `order_id`, `sku`, `reason`, `amount`), `phase1_tickets` (`ticket_id`, `summary`, `category`, `priority`, `order_id`). Numbering continues from the saved rows.
- `request_refund` results:
  ```json
  {"result": "paid", "refund_id": "RF-0001", "amount": 520}
  {"result": "ticket", "ticket_id": "T-0001", "status": "open", "amount": 6500}
  {"result": "refused", "message": "..."}
  ```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `REASONS` | | reason → priority mapping | T4 |
| `STATUSES`, `MOVES` | | statuses and allowed moves | T3 |
| `detect_handover(text)` | message | `"safety"`, `"legal"`, `"asked_for_human"` or `None` (in that order) | T4, T5 |
| `TicketDesk(db_path=":memory:")` | SQLite path | desk object; creates tables on start | T1 |
| `desk.create(customer_id, reason, summary, category="other", priority=None, order_id=None, chat_summary="", refund=None)` | see contract | `{"ok": True, "ticket_id", "status", "existing"}` or `{"ok": False, "error"}` | T2, T4, T7 |
| `desk.get(ticket_id)` | ID | full ticket dict or `None` | T2 |
| `desk.for_customer(customer_id)` | customer ID | customer-safe list | T10 |
| `desk.open_tickets()` | | open list urgent first, then oldest first | T11 |
| `desk.set_status(ticket_id, status)` | ID, new status | `{"ok": True}` or error | T3 |
| `desk.reply(ticket_id, text)` | ID, text | `{"ok": True}`; saves reply, status `waiting_on_customer` | T11 |
| `desk.add_note(ticket_id, text)` | ID, note | `{"ok": True}`; adds to internal note | T7, T11 |
| `approve_refund_ticket(desk, store, ticket_id)` | desk, store, ID | `{"ok": True, "refund_id", "amount"}` + resolved, or `{"ok": False, "error"}` | T11 |
| `reject_refund_ticket(desk, ticket_id, reason)` | desk, ID, reason | `{"ok": True}` + resolved, or `{"ok": False, "error"}` | T11 |
| `request_refund` tool (customer agent) | `order_id, sku, reason` | paid / ticket / refused dict | T8 |
| staff CLI commands | args | printed output / exit status | T11 |
| Triage helper (internal) | desk, model, ticket inputs, message | desk result after one triage call | T6 |

## 5. Screens
No web screen in this feature. Staff terminal examples:
```
$ uv run python -m copilot.cli staff tickets
T-0002  urgent  safety          C-103  QB-1003  Kettle gave a shock
T-0001  high    refund_review   C-103  QB-1003  Kettle not working

$ uv run python -m copilot.cli staff ticket T-0001
Ticket: T-0001
Customer: C-103   Order: QB-1003
Reason: refund_review   Category: refund   Priority: high   Status: open
Summary: Kettle not working
Chat summary: My kettle is not working
Refund: SKU E-401, amount 6500, reason not_working
Staff reply:
Internal note:
```
(Exact layout is free; every T2 field must be visible. Invalid status/reject reason prints a clear error.)

## 6. Test plan
All tests use `tmp_path` SQLite files or `:memory:`, the fake model and fake embeddings; no network, no `.env`.

| Test name | Checks criterion | Test file |
|---|---|---|
| test_T1_tickets_saved_across_desks | T1-a, T1-c, T1-d | tests/test_tickets.py |
| test_T1_store_refunds_saved_across_restart | T1-b, T1-e | tests/test_tickets.py |
| test_T1_settings_db_path_used_by_cli, test_T1_backend_uses_settings_db_path_for_refunds | T1-f | tests/test_tickets.py |
| test_T2_created_ticket_fields_and_mask | T2-a, T2-d, T2-e | tests/test_tickets.py |
| test_T2_refund_ticket_fields | T2-b | tests/test_tickets.py |
| test_T2_summary_limits_and_order_id | T2-c, T2-f | tests/test_tickets.py |
| test_T3_all_allowed_moves | T3-a to T3-d | tests/test_tickets.py |
| test_T3_blocked_moves_and_unknown | T3-e to T3-g | tests/test_tickets.py |
| test_T4_reasons_defaults_and_higher_priority | T4-a to T4-c | tests/test_tickets.py |
| test_T4_detect_handover_order_and_words | T4-d to T4-f | tests/test_tickets.py |
| test_T4T5_api_handover_creates_ticket_and_logs | T4-g, T4-h, T5-a, T5-b, T5-c | tests/test_api.py |
| test_T6_triage_priority_and_category | T6-a, T6-b | tests/test_tickets.py |
| test_T6_triage_failure_keeps_defaults | T6-c | tests/test_tickets.py |
| test_T6_existing_ticket_not_retriaged | T6-d, T6-e | tests/test_tickets.py |
| test_T7_one_open_ticket_per_issue | T7-a to T7-e | tests/test_tickets.py |
| test_T8_small_refund_paid_at_once | T8-a | tests/test_tickets.py |
| test_T8_exactly_1000_paid_1001_ticket | T8-b, T8-c, T8-d | tests/test_tickets.py |
| test_T8_refusals_create_nothing | T8-e to T8-h | tests/test_tickets.py |
| test_T8_refund_ticket_visible_to_customer | T8-i | tests/test_tickets.py |
| test_T9_reply_has_ticket_sentence | T9-a to T9-c | tests/test_api.py |
| test_T10_for_customer_only_safe_fields | T10-a to T10-d | tests/test_tickets.py |
| test_T11_open_tickets_sort_and_filter | T11-a, T11-b | tests/test_tickets.py |
| test_T11_reply_and_status_rules | T11-c, T11-d | tests/test_tickets.py |
| test_T11_approve_refund_ticket | T11-e, T11-f, T11-h | tests/test_tickets.py |
| test_T11_reject_refund_ticket | T11-g | tests/test_tickets.py |
| test_T11_staff_cli_commands | T11-d, T11-i | tests/test_tickets.py |
| test_T12_ticket_and_refund_log_events | T12-a to T12-e | tests/test_tickets.py / tests/test_api.py |
| test_T13_customers_cannot_approve_or_change_status | T13-a to T13-c | tests/test_api.py / tests/test_customer_agent.py |

Minimum 12 tests; every criterion has a test named with its ID. `monkeypatch` the time function (or sleep-free fixed clock where allowed) if a test needs different `created_at` values; tie-break by `ticket_id` keeps sorting deterministic.

## 7. Risks
- **SQLite connections**: open a connection per call (`with sqlite3.connect(path)`) so the CLI, backend and tests never share a locked connection; commit on every write. Tests use `tmp_path` files.
- **Existing Phase 1 refunds tests**: `Store()` without `db_path` must behave exactly as before (P7). Add the DB code on a separate branch and run the full suite.
- **T7 race/dedupe**: within one process SQLite transactions are enough; the contract does not require multi-process locking.
- **Triage model call cost/failure**: triage is called once per new ticket; a failing triage never blocks ticket creation. Tests inject the fake model; real model only in evals.
- **Auto-refund threshold** appears in one constant; tests check exactly 1000 (paid) and 1001/1020/6500 (ticket) so an off-by-one is caught.
- **Customer data leaks**: `for_customer` uses a whitelist of 5 keys; tests assert exact key sets. Order ownership is checked before every refund or order lookup (A7).
- **Approval after restart**: `approve_refund_ticket` calls `store.issue_refund` on the current store file, so a line refunded before restart is refused.
- **Feature 5 dependency**: Feature 6 supplies the real `TicketDesk` that `api.create_app` uses when `desk is None`; after Task 1, the Feature 5 hand checks through `/docs` can run.
- **Logging placement**: logs are written at the callers with `log_path`; direct desk tests do not create logs. API/tool/CLI tests pass `tmp_path` and check T12 events.
- **Staff reply on resolved/closed tickets**: refused; make the CLI print the error and not change anything.
