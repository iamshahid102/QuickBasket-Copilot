# Plan: Staff backend on the shared server

- Spec: `specs/09-staff-backend/spec.md`

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Add staff routes to the existing FastAPI app in `copilot/api.py`; do not start a second server. Keep staff sessions in their own set inside `create_app`, separate from customer sessions. Build one staff agent from the existing Phase 1 `build_agent` with the same store, model and log path. Use a small helper module to run the agent, collect tool steps and return a waiting refund as data. Reuse the existing ticket desk, triage, logs and refund helpers. Keep every existing customer route and Phase 1 CLI path unchanged. Use one configured origin. Validate the token against the required role before running each protected handler.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/config.py` | Changed | Add `staff_password()` and reuse the shared origin setting |
| `copilot/staff_chat.py` | New | Run or resume one staff chat turn and return `reply`, `tool_steps` and `pending_approval` as plain data |
| `copilot/logs.py` | Changed | Add public helpers for readable log lines and the last N lines; keep existing logging and summary unchanged |
| `copilot/api.py` | Changed | Add staff sessions, staff agent, auth dependency, staff routes and single-origin CORS |
| `copilot/cli.py` | Changed | Use the shared readable-line helper if it moves; keep every command and output unchanged |
| `tests/test_staff_api.py` | New | All SB1 to SB10 acceptance tests with fakes and `TestClient` |
| `.env.example` | Changed | Document `STAFF_PASSWORD=` and remove the obsolete staff origin during implementation |
| `TECH-REQUIREMENTS-PHASE-2.md` | Changed | Add the staff settings, endpoints, contract and log event |

## 3. Data
Each app keeps a private set of valid staff tokens in the `create_app` closure. Login returns the fixed display name `Support staff`. Logout removes the token from the set.

Staff chat response example:

```
{
  "chat_id": "chat-1",
  "reply": "",
  "tool_steps": ["get_order", "check_refund"],
  "pending_approval": {
    "tool": "issue_refund",
    "order_id": "QB-1001",
    "sku": "F-102",
    "reason": "damaged",
    "amount": 520,
    "description": "Refund waiting for approval\n  order: QB-1001   item: F-102   reason: damaged   amount: 520"
  }
}
```

After a final reply, `reply` is text and `pending_approval` is `null`. A waiting refund is read from the agent interrupt's `action_requests`; the amount comes from `store.check_refund` like the Phase 1 description function.

Staff ticket endpoints return existing desk shapes and the existing helper results:

```
GET /api/staff/tickets -> {"tickets": [full ticket dicts]}
GET /api/staff/tickets/T-0001 -> full ticket dict or 404
POST /api/staff/tickets/T-0001/reply -> {"ok": true, "ticket_id": "T-0001", "status": "waiting_on_customer"}
POST /api/staff/tickets/T-0001/status -> {"ok": true, "ticket_id": "T-0001", "status": "resolved"}
POST /api/staff/tickets/T-0001/approve-refund -> {"ok": true, "refund_id": "RF-0001", "amount": 6500}
POST /api/staff/tickets/T-0001/reject-refund -> {"ok": true}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `staff_password()` | none | text or `""` when the setting is missing | SB1 |
| `run_staff_message(agent, chat_id, message, log_path)` | built agent, chat ID, text, log path | `{"reply", "tool_steps", "pending_approval"}` | SB3, SB4, SB5 |
| `resume_staff_message(agent, chat_id, decision, reason, log_path)` | built agent, chat ID, `approve` or `reject`, reason, log path | same shape after `resume_with_decision` | SB4, SB5 |
| `format_log_line(line)` | one decoded log dict | one short readable line | SB6 |
| `last_log_lines(path, count, *, include_error_details=True)` | log path, count, optional error detail flag | The staff API passes `False` to hide internal exception details. CLI output stays unchanged. | SB6, SB10 |
| `create_app(..., staff_password=None)` | existing arguments plus staff settings | FastAPI app with staff routes and one shared origin | SB1 to SB10 |

Endpoint table (all need a staff token except login):

| Endpoint | Request | Answer | Rules |
|---|---|---|---|
| `POST /api/staff/login` | `{"password": "..."}` | 200 `{"token", "name"}`; 401 wrong; 503 not configured | SB1 |
| `POST /api/staff/logout` | bearer token | `{"ok": true}` | SB2 |
| `POST /api/staff/chat` | `{"chat_id", "message"}` | 200 staff chat shape | SB3, SB5 |
| `POST /api/staff/chat/approval` | `{"chat_id", "decision", "reason"}` | 200 staff chat shape; 409 or 400 on bad state | SB4 |
| `GET /api/staff/logs?last=20` | query `last` 1 to 200 | `{"summary": {...}, "lines": [...]}` | SB6 |
| `POST /api/staff/triage` | `{"message": "..."}` | 200 triage shape; 400 empty; 503 model failure | SB7 |
| `GET /api/staff/tickets` | none | `{"tickets": [...]}` open tickets | SB8 |
| `GET /api/staff/tickets/{ticket_id}` | path | ticket dict or 404 | SB8 |
| `POST /api/staff/tickets/{ticket_id}/reply` | `{"text": "..."}` | desk result and status | SB8 |
| `POST /api/staff/tickets/{ticket_id}/status` | `{"status": "..."}` | desk result | SB8 |
| `POST /api/staff/tickets/{ticket_id}/approve-refund` | none | refund result and logs | SB8 |
| `POST /api/staff/tickets/{ticket_id}/reject-refund` | `{"reason": "..."}` | desk result and logs | SB8 |

The staff agent is built with `build_agent(model=own_model, store=own_store, log_path=log_path)` once per app. Each staff `chat_id` uses the thread ID `f"staff:{chat_id}"`. `run_staff_message` invokes the graph and collects tool steps from the current turn and `resume_staff_message` calls `resume_with_decision`. A `staff_login` event is written for each login try, with `ok` only.

## 5. Screens
No screens in this feature. The staff page calls these routes; see `specs/10-staff-web/spec.md`.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_SB1_staff_login_and_missing_password` | SB1-a to SB1-d | `tests/test_staff_api.py` |
| `test_SB2_staff_token_isolation_and_logout` | SB2-a to SB2-e | `tests/test_staff_api.py` |
| `test_SB3_staff_chat_tool_steps_and_guardrails`, `test_SB3_error_and_model_limit` | SB3-a to SB3-f | `tests/test_staff_api.py` |
| `test_SB4_staff_approval_approve_reject_and_errors` | SB4-a to SB4-f | `tests/test_staff_api.py` |
| `test_SB5_sequential_approvals_and_limit` | SB5-a, SB5-b | `tests/test_staff_api.py` |
| `test_SB6_staff_logs_summary_lines_and_limits` | SB6-a to SB6-d | `tests/test_staff_api.py` |
| `test_SB7_staff_triage_ok_empty_and_error` | SB7-a to SB7-c | `tests/test_staff_api.py` |
| `test_SB8_staff_ticket_desk_routes`, `test_SB8_refund_decisions` | SB8-a to SB8-g | `tests/test_staff_api.py` |
| `test_SB9_cors_and_existing_routes` | SB9-a to SB9-d | `tests/test_staff_api.py` |
| `test_SB10_no_secrets_in_responses_or_logs`, `test_SB10_staff_logs_hide_exception_details` | SB10-a, SB10-b | `tests/test_staff_api.py` |

Tests build apps with `create_app(model=fake_model, store=Store(today="2026-12-21"), desk=TicketDesk(":memory:"), search=fake_search, customers=..., log_path=tmp_path / "copilot.jsonl", staff_password="test-staff", frontend_origin="http://localhost:3000")`. Use `FakeChatModel` and existing fakes from `tests/fakes.py`; never use real keys or the network.

## 7. Risks
- Adding `create_app` settings must not break the many existing calls in tests. Both new arguments default to safe values and never call `_setting` for a required key, so old tests run without a staff password.
- Staff and customer sessions can mix if one dictionary is used. Keep separate session stores and two token checks; add isolation tests.
- The staff chat agent has its own checkpointer. Two staff chats must not share memory; tests use different `chat_id` values.
- Building the staff agent for every app may add startup cost or call the model on tests. It must use the passed fake model, not create a new one.
- Extracting log line formatting must not change CLI `logs --last 20` output; existing L8 tests must stay green.
- A waiting refund may be resumed with the wrong chat ID. Store the waiting state per `staff:<chat_id>` and return 409 when none waits.

## 8. Task order
1. Config and staff login/tokens.
2. Staff chat and approval helper/routes.
3. Logs and triage routes.
4. Ticket desk routes.
5. CORS and final secret/log checks; run the full suite; mark the spec Done.
