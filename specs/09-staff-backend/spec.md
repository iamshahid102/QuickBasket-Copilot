# Spec: Staff backend on the shared server

- Feature: 09 Staff backend (SB1 to SB10)
- Status: Done
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
The Phase 1 staff copilot works in the terminal today. Staff need the same copilot in a web page, so the backend must offer protected staff routes for the chat, refund approval, logs, triage and the ticket desk. These routes live on the **same FastAPI server** as the customer assistant. Both roles share one login and frontend. FastAPI derives permissions from the server session on each request. The terminal chat and every Phase 2 customer rule keep working unchanged.

## 2. User stories
- As a support agent, I want to log in to the staff page with the staff password, so that customers cannot open our tools.
- As a support agent, I want to chat with the Phase 1 copilot in the browser, so that I can work without the terminal.
- As a support agent, I want to see the tool steps and the refund details, so that I know why the copilot asks for approval.
- As a support agent, I want to approve or reject a refund, so that no money moves without a person.
- As a support agent, I want to read the log summary and recent lines, so that I can check what happened.
- As a support agent, I want to triage one message, so that I get the category, priority and language.
- As a support agent, I want to list, open, reply to and update tickets, so that I can finish customer problems from the staff page.
- As the store owner, I want the staff password and tokens to stay in the backend, so that no secret reaches the browser or the logs.

## 3. Rules
- SB1: Staff log in with the shared staff password from the backend settings (`STAFF_PASSWORD`). A correct password gives a random session token and the name `Support staff`. A wrong password gets 401 with exactly `{"detail": "Wrong staff password."}`. If the setting is missing or empty, staff login is off and answers 503 with exactly `{"detail": "Staff login is not configured."}`.
- SB2: Every staff route except staff login needs `Authorization: Bearer <staff token>`. Staff tokens and customer tokens are separate: a customer token never opens a staff route, and a staff token never opens a customer route. Staff logout stops the token. Tokens are kept in the app memory and are never logged, never put in a URL and never shown in a reply.
- SB3: The staff chat uses the Phase 1 copilot: the same 5 tools, instructions, G1 to G10 guardrails, logs and staff approval. A staff chat request gives the reply, the tool names used in this request, and the waiting refund if one exists. Different chat IDs share nothing. The agent thread ID is `staff:<chat_id>`.
- SB4: A waiting refund gives the order ID, item, reason, amount and the same description the terminal shows. Staff approve or reject it in the same chat. An approve runs `issue_refund` and can still fail the money rules. A reject uses the reason, or `No reason given` when it is empty. The decision is logged as `approval`. After the decision the reply continues in the same chat. With no waiting refund, the decision is refused with 409. A decision other than `approve` or `reject` is refused with 400.
- SB5: At most one refund is shown for approval at a time. After a decision, if the same run asks for another refund, the answer shows the next waiting refund instead of a final reply. The G9 limit of 2 refund calls per chat is unchanged.
- SB6: Staff can read the log summary and the last log lines. The summary has the same 8 counts as the terminal `logs` command. The lines are short readable lines, not raw JSON, with time, level, event and the main details. A missing log file gives all-zero counts and no lines.
- SB7: Staff can triage one message with the Phase 1 triage rules (R19 to R23). The answer has category, priority, language, order ID (or none), summary and whether a human is needed. An empty message is refused with 400. A triage failure gives a clear error and does not crash the backend.
- SB8: Staff can use the ticket desk: list open tickets (urgent first, then oldest first), open one ticket with all its fields, reply (status becomes `waiting_on_customer`), change the status along T3, approve a refund ticket (every refund rule is checked again), and reject a refund ticket with a reason. Business refusals return `{"ok": false, "error": ...}` and change nothing. All staff changes write the existing T12 log events. Only staff tokens can use these routes.
- SB9: Allow one configured browser origin for both roles. Keep the health check public and preserve customer endpoints and response shapes.
- SB10: The staff password and API keys never appear in responses, browser files or logs. Only successful login returns the matching session token. Never bundle or log a token. Staff login writes a `staff_login` log event with `ok` true or false and never the password.

## 4. Acceptance criteria
Each criterion becomes one test, named with its ID. Tests use FastAPI's `TestClient`, the fake chat model, `TicketDesk(":memory:")` and temporary log and database files. Today is 2026-12-21. The customer endpoints and all existing Phase 1 and Phase 2 tests must stay green.

**Staff login (SB1)**
- SB1-a: Given `create_app(..., staff_password="open-sesame")`, when `POST /api/staff/login` gets `{"password": "open-sesame"}`, then the answer is 200 with a token of at least 32 characters and `name` `Support staff`.
- SB1-b: Given the same app, when the password is wrong, empty or a non-text value, then the answer is 401 with exactly `{"detail": "Wrong staff password."}` and no token.
- SB1-c: Given `create_app(..., staff_password="")`, when a correct-looking password is sent, then the answer is 503 with exactly `{"detail": "Staff login is not configured."}`.
- SB1-d: Given a successful and a failed login, when we read the log, then there is one `staff_login` line with `ok` true and one with `ok` false, and neither line contains the password.

**Staff tokens (SB2)**
- SB2-a: Given no `Authorization` header, a bad token or a customer token, when `POST /api/staff/chat`, `GET /api/staff/logs` and `GET /api/staff/tickets` run, then each answers 401.
- SB2-b: Given a staff token, when `POST /api/chat` or `GET /api/tickets` runs, then it answers 401.
- SB2-c: Given a staff login, when `POST /api/staff/logout` runs, then the answer is `{"ok": true}` and the same token gets 401 on every staff route.
- SB2-d: Given a staff token made by another app instance, when this app receives it, then it answers 401.
- SB2-e: Try every protected route with the opposite role token, including refund decisions and ticket mutations. Even with a forged role header, expect 401, no private data, no agent run and no state change.

**Staff chat (SB3, SB5)**
- SB3-a: Given a staff login and a fake model that calls `get_order` then replies, when `POST /api/staff/chat` gets `{"chat_id": "chat-1", "message": "Where is QB-1005?"}`, then the answer is 200 with `chat_id` `chat-1`, the reply text, `tool_steps` `["get_order"]` and `pending_approval` null.
- SB3-b: Given the fake model is called, when a staff chat runs, then the model receives the Phase 1 instructions with the secret line, policies and store date, and the chat uses the `staff:chat-1` thread ID in the logs.
- SB3-c: Given a jailbreak message, when staff chat runs, then the reply is exactly the G3 reply, `tool_steps` is empty, `pending_approval` is null, and the fake model was not called.
- SB3-d: Given chat `chat-1` has a message, when chat `chat-2` sends the next message, then the fake model receives none of `chat-1`'s messages.
- SB3-e: Given a tool or agent error, when staff chat runs, then the answer is 200 with a polite fallback reply and no waiting refund, the backend does not crash, and an `error` line is logged.
- SB3-f: Given a fake model that always asks for a tool, when one staff message runs, then the model is called exactly 8 times and the staff still gets a non-empty reply.

**Refund approval (SB4, SB5)**
- SB4-a: Given the fake model asks for `issue_refund` for `QB-1001`, `F-102`, `damaged`, when staff chat runs, then the answer is 200, `pending_approval` has `tool` `issue_refund`, order `QB-1001`, item `F-102`, reason `damaged` and amount 520, the store has 0 refunds, and no `issue_refund` tool call is logged yet.
- SB4-b: Given that waiting refund, when staff approve, then the store has `RF-0001` for 520, the answer has a final reply and no waiting refund, and an `approval` log line has decision `approve`.
- SB4-c: Given that waiting refund, when staff reject with `Customer already got a replacement`, then the store has 0 refunds, the model receives that reason, the answer has a final reply, and the `approval` line has decision `reject` and that reason.
- SB4-d: Given a reject with an empty reason, then the `approval` line has `No reason given` and the reply is still returned.
- SB4-e: Given no waiting refund, when a decision is sent, then the answer is 409 with exactly `{"detail": "No refund waiting for approval."}`.
- SB4-f: Given a decision `maybe`, then the answer is 400 with exactly `{"detail": "Decision must be approve or reject."}`.
- SB5-a: Given two refund requests in the same chat (one after the other), when staff approve the first and reject the second, then two approvals are logged, one refund is paid, and the final reply follows the last decision.
- SB5-b: Given a staff chat where the fake model asks for refunds 3 times, then the third refund is stopped by G9 without a new approval, the store has at most 2 refunds, and the answer is a polite reply.

**Logs (SB6)**
- SB6-a: Given a log file with known events, when `GET /api/staff/logs?last=2` runs with a staff token, then the answer is 200 with the 8 summary keys and exactly 2 readable lines.
- SB6-b: Given no log file, then the answer has all-zero summary counts and `lines` `[]`.
- SB6-c: Given `last` missing, then the default is 20; given `last=0`, `last=201` or `last=abc`, then the answer is 400 with a clear detail.
- SB6-d: Given a log line with a phone number, when staff read it, then the number is masked and no token or key appears.

**Triage (SB7)**
- SB7-a: Given the fake model returns triage for `Where is my order QB-1005?`, when `POST /api/staff/triage` runs with a staff token, then the 200 answer has `category`, `priority`, `language`, `order_id`, `summary` and `needs_human`.
- SB7-b: Given an empty or space-only message, then the answer is 400 with exactly `{"detail": "Please give a message to triage."}`.
- SB7-c: Given the triage model fails, then the answer is a clear 503 error, the backend does not crash, and an `error` line is logged.

**Ticket desk (SB8)**
- SB8-a: Given open tickets with priorities urgent, high and normal, when `GET /api/staff/tickets` runs, then the urgent ticket is first and the other open tickets are oldest first; resolved and closed tickets are absent.
- SB8-b: Given `GET /api/staff/tickets/T-0001`, then the 200 answer has all T2 fields; for `T-9999`, then the answer is 404 with exactly `{"detail": "Ticket not found."}`.
- SB8-c: Given a reply `Your rider is on the way`, when the reply route runs, then the ticket status is `waiting_on_customer`, the answer is `{"ok": true, "ticket_id": "T-0001", "status": "waiting_on_customer"}`, and a `ticket_updated` line is written.
- SB8-d: Given an allowed status change, then it is saved and logged; given a forbidden status or a closed ticket, then `{"ok": false, "error": ...}` is returned and nothing changes.
- SB8-e: Given a refund ticket, when approve runs, then the store has the refund, the ticket is resolved, and `refund_paid` and `ticket_updated` are logged; when the line is no longer eligible, then `{"ok": false, "error": ...}` is returned and nothing is paid.
- SB8-f: Given a refund ticket, when reject runs with a reason, then the ticket is resolved, the reason is saved as the staff reply, and no refund is paid; with an empty reason, the answer is `{"ok": false, "error": ...}`.
- SB8-g: Given any ticket action, when it runs, then personal data in the reply or reason is masked in the log and no customer token or staff token appears.

**CORS and the old contract (SB9)**
- SB9-a: Preflights from `http://localhost:3000` succeed for both login endpoints.
- SB9-b: Given a preflight from `http://evil.example`, then that origin is not allowed.
- SB9-c: With `frontend_origin="http://localhost:3100"`, allow only that origin for both roles and reject the default origin.
- SB9-d: Given the app routes, then `GET /api/health`, `POST /api/login`, `POST /api/logout`, `POST /api/chat` and `GET /api/tickets` keep their exact paths and shapes.

**Secrets (SB10)**
- SB10-a: Given a staff login, a staff chat, a triage call and a ticket action, when every response and the log file are searched, then passwords and API keys are absent. The staff token appears only in the successful login response.
- SB10-b: Given the app, then no staff route returns a stack trace, a file path or a raw exception text.

## 5. Edge cases
- `STAFF_PASSWORD` is missing: the staff page cannot log in; the error says the login is not configured. Existing customer pages still work.
- Staff login is a shared password, not a personal account. There is no staff name field in the settings; the page shows `Support staff`.
- A staff token lives only in memory. Restarting the backend logs staff out.
- Staff chat and customer chat use different session stores and different agent graphs. A shared `chat_id` text never shares messages.
- A refund can wait only in the chat where it started. An approval from another chat gets 409.
- The staff web page can call only the public backend address. It never calls Gemini or Pinecone.
- Ticket actions with an unknown ticket ID return a clear data error; the detail route returns 404.
- Reading logs with a missing file is normal and returns zeros, not an error.
- Triage is a staff tool and does not create a ticket by itself; it only returns the structured result.
- The staff backend never changes the customer rate limits, login lock, customer agent or customer ticket rules.

## 6. Not included
- Personal staff accounts, roles, permissions or password reset (one shared staff password is enough)
- Staff chat streaming, push updates or saved chats after a restart
- A staff page to edit or delete tickets, merge tickets or change summaries
- A separate backend server, port or database for staff
- Email, SMS or WhatsApp notifications
- Deployment and HTTPS (bonus)

## 7. Questions and client answers
The client is not available, so these are open points. Each row says what we assume. Confirm each one with your lead, then change the row to the client's answer.
| Question | Client's answer |
|---|---|
| One shared staff password or one password per staff member? (SB1) | Assumed one shared password in `STAFF_PASSWORD`, as the bonus line in the brief says. |
| What happens when `STAFF_PASSWORD` is not set? (SB1) | Assumed staff login is off with 503; customer routes still work. |
| Which origin serves both roles? (SB9) | The existing `FRONTEND_ORIGIN`, default `http://localhost:3000`. |
| Should staff see all tickets or only open tickets? (SB8) | Assumed the list uses the existing T11 open-ticket order; one ticket can be opened by ID. |
| Is a reject reason required in the staff web page? (SB4) | Assumed no, like the terminal: an empty reason becomes `No reason given`. The ticket desk reject still requires a reason (T11). |
| How many waiting refunds can one answer show? (SB5) | Assumed one at a time; after a decision the next one may be returned. |
| Are staff login events new log events? (SB10) | Assumed yes: `staff_login` with `ok`, and never the password. |
| Does the staff API keep the terminal chat? (SB3) | Assumed yes: Phase 1 R27 and the CLI stay working (X1, P7). |

## 8. Change log
- v1 (2026-12-26): first version (Draft). Staff backend routes on the shared FastAPI server, with a separate staff frontend. Awaiting review and approval.
- v2 (2026-12-26, Draft): Shared login, one CORS origin and server-enforced RBAC. Supersedes the v1 frontend split.
- v3 (2026-12-28, Done): Verified all 12 staff routes against the contract. The staff log endpoint hides raw exception details from earlier records. All 386 offline tests passed on the feature branch.
