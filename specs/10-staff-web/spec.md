# Spec: Staff web page

- Feature: 10 Staff web page (SW1 to SW8)
- Status: Done
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Extend the customer app with one login and two workspaces. Customers keep the Feature 7 chat and personal tickets. Staff use the Phase 1 copilot, approvals, logs, triage and ticket desk. FastAPI enforces the role on every protected request.

## 2. User stories
- As a support agent, I want one staff page with clear tabs, so that I can do my work without switching between terminal commands.
- As a support agent, I want to see the tools the copilot uses and the refund details, so that I can trust and approve the work.
- As a support agent, I want to reject a refund with a reason, so that the customer gets a clear answer.
- As a support agent, I want to read the log summary and recent lines, so that I can check a chat.
- As a support agent, I want to triage a pasted message, so that I get the category, priority and language.
- As a support agent, I want to list and work on tickets, so that I can reply, change status and settle refund tickets.
- As the store owner, I want a staff-only dashboard with no keys and no customer data leak, so that it is safe to give to our team.

## 3. Rules
- SW1: The shared login offers Staff mode. A correct password opens the staff dashboard. A wrong password shows the backend message `Wrong staff password.` A missing staff password setting shows the backend message that staff login is not configured. The staff token is kept in `sessionStorage` under `qb_staff_token`, never in the URL.
- SW2: The staff dashboard has four clear areas: Chat, Logs, Triage and Tickets. The Chat area has a conversation, a message box, a Send button and a "New chat" button. While the copilot works, Send is disabled and a working note is visible. Tool steps are listed in order as they happen. The reply appears after the run or after the refund decision is complete.
- SW3: When a refund waits for approval, the Chat area shows the order ID, item, reason and amount, with Approve and Reject buttons. Reject asks for a reason. The buttons are disabled while a decision is in flight. No refund approval is possible before the staff sees the details. After the decision, the final reply appears in the same chat.
- SW4: The Logs area shows the 8 summary counts and the last 20 readable log lines. A Refresh button loads the current log. A missing log shows zeros and a clear empty message. No raw token, password or key is shown.
- SW5: The Triage area has a message box and a Triage button. The result shows category, priority, language, order ID (or `none`), summary and whether a human is needed. An empty message does not send a request.
- SW6: The Tickets area lists open tickets, urgent first. A ticket opens with its full details. Staff can reply, change status, approve a refund ticket and reject a refund ticket with a reason. Each action shows success or the backend's clear error. The list refreshes after an action.
- SW7: "Log out" calls the staff logout route, removes the token and returns to the login screen. Any 401 from the backend clears the token and returns to login. Refreshing the page keeps the staff session after the backend validates the token. The dashboard has no customer login fields.
- SW8: The staff page runs in the shared app at `http://localhost:3000`. The page has no API keys or secrets, uses only `NEXT_PUBLIC_API_BASE_URL`, and calls only the staff routes on the backend. It works on a normal laptop screen without horizontal scrolling. `npx tsc --noEmit` and `npm run build` pass with no errors.

Technical stack rules from `TECH-REQUIREMENTS-PHASE-2.md` section 4 (Staff frontend contract):
- Next.js App Router + TypeScript strict in `web/`; app code is `.tsx`/`.ts`, not `.js`.
- `web/lib/api.ts` is the only place that calls the backend; `web/lib/types.ts` holds the request and response types.
- The backend address comes from `NEXT_PUBLIC_API_BASE_URL`; no other `NEXT_PUBLIC_*` value exists.
- The staff token is in `sessionStorage`, never in the URL or logs.
- The staff page uses the same backend server and never starts a second backend.

## 4. Acceptance criteria
There is no browser test framework in this project. Each criterion is checked by the hand checklist in `specs/10-staff-web/tasks.md` (ticked while trying the page in a browser), by `npx tsc --noEmit`, by `npm run build` and by a secrets scan. The backend must run at `http://localhost:8000` with `STAFF_PASSWORD` set, and the staff page at `http://localhost:3000`.

**Login (SW1)**
- SW1-a: At `/`, show Customer and Staff with Customer selected. Staff mode replaces the ID and digits fields with one labelled password field and Login. Switching modes clears inputs and errors. Never submit credentials to both endpoints.
- SW1-b: Given `STAFF_PASSWORD` is `staff-demo` and the staff enters `staff-demo`, then the dashboard opens and the page shows `Support staff`.
- SW1-c: Given a wrong password, then `Wrong staff password.` appears on the login screen and the dashboard does not open.
- SW1-d: Given the password setting is empty, then the page shows the backend's not-configured message and does not crash.
- SW1-e: Given a successful login, then `qb_staff_token` is in `sessionStorage` and the token is not in the URL; a page refresh keeps the staff session.

**Chat and tool steps (SW2)**
- SW2-a: Given a logged-in staff member, then the Chat area shows the conversation, a message box, a Send button and a New chat button.
- SW2-b: Given the staff types `Where is order QB-1005?` and clicks Send, then the message appears, Send is disabled and a working note is visible.
- SW2-c: Given the copilot calls `get_order`, then `get_order` appears in the tool-step list before the final reply.
- SW2-d: Given the reply arrives, then the working note disappears, Send is enabled and the reply appears after the staff message.
- SW2-e: Given the message box is empty or only spaces, then Send does not send a request.
- SW2-f: Given a request is in flight, then a second click on Send sends no second message.
- SW2-g: Given the backend is not reachable, then the page shows a friendly message and Send is enabled again.

**Refund approval (SW3)**
- SW3-a: Given the copilot asks for a refund for `QB-1001`, `F-102`, `damaged`, then the Chat area shows order `QB-1001`, item `F-102`, reason `damaged` and amount `520` with Approve and Reject buttons.
- SW3-b: Given the staff clicks Approve, then the page sends `approve` and shows the final reply; the approval card disappears.
- SW3-c: Given the staff clicks Reject, then a reason box appears; an empty reason is accepted as `No reason given`, and a typed reason is sent.
- SW3-d: Given a decision is in flight, then the Approve and Reject buttons are disabled.
- SW3-e: Given the backend answers 409 (no waiting refund), then the page shows the backend's message and keeps the conversation.
- SW3-f: Given a refund is approved, then the page never shows a refund number or "paid" before the backend reply.

**Logs (SW4)**
- SW4-a: Given a logged-in staff member opens Logs, then the 8 summary names and their numbers are visible.
- SW4-b: Given the log has more than 20 lines, then the last 20 readable lines are shown; each line has a time, level and event.
- SW4-c: Given no log file, then the page shows zeros and `No log yet.`.
- SW4-d: Given the Refresh button is clicked after a new chat, then the new lines appear.
- SW4-e: Given a log line with a phone number, then the number is masked in the page.

**Triage (SW5)**
- SW5-a: Given the staff opens Triage and enters `Where is my order QB-1005?`, then the result shows category, priority, language, order ID, summary and needs-human.
- SW5-b: Given an empty message, then Triage does not send a request.
- SW5-c: Given the backend returns an error, then the page shows a clear message and does not crash.

**Tickets (SW6)**
- SW6-a: Given open tickets with urgent, high and normal priorities, then the list shows the urgent ticket first.
- SW6-b: Given the staff clicks a ticket, then its full details are visible (customer, order, category, priority, status, reason, summary, chat summary, staff reply and internal note, plus refund fields when present).
- SW6-c: Given a reply is typed and saved, then the ticket status becomes `waiting_on_customer` and the new reply is shown.
- SW6-d: Given a valid status is chosen, then the ticket shows the new status; an invalid status shows the backend error.
- SW6-e: Given a refund ticket, then Approve refund pays it and shows the refund number and amount; a failed approval shows the rule message and pays nothing.
- SW6-f: Given a refund ticket, then Reject refund requires a reason, saves it and resolves the ticket.
- SW6-g: Given any action succeeds, then the ticket list refreshes; given a business error, then nothing changes and the error is visible.

**Session, separation and build (SW7, SW8)**
- SW7-a: Given New chat, start a fresh chat ID and clear the conversation, tool steps and approval card.
- SW7-e: With no valid staff session, direct navigation to `/dashboard`, browser Back or editing a role flag cannot reveal staff content. Validate restored access before rendering private data.
- SW7-f: Logout or a protected 401 clears both role tokens and private state. Ignore late responses. If both tokens are present on reload, clear them and require login. Changing roles requires signing out and authenticating again.
- SW7-b: Given Log out, then the token is removed, the login screen shows, and the old token gets 401 from the backend.
- SW7-c: Given a 401 during any request, then the page clears the staff token and returns to login.
- SW7-d: Given the staff page, then it has no customer ID or customer last-4 login field and no customer "My tickets" view.
- SW8-a: Given all files under `web/` (excluding `node_modules/` and `.next/`), then none contains `STAFF_PASSWORD`, `GOOGLE_API_KEY`, `PINECONE_API_KEY`, `GEMINI_API_KEY`, `AIza`, `QB-SECRET-7731` or a real key value; only `NEXT_PUBLIC_API_BASE_URL` is in `web/.env.example`.
- SW8-b: Given the browser Network tab, then every request goes only to `http://localhost:8000` staff routes, never to Gemini, Pinecone or another service.
- SW8-c: Given a laptop viewport (about 1280 × 800), then Chat, Logs, Triage and Tickets are usable without horizontal scrolling.
- SW8-d: Given `cd web && npx tsc --noEmit`, then it passes with no errors; given `cd web && npm run build`, then the production build passes with no secret warnings.
- SW8-e: Given the build output in `web/.next`, then it contains none of the secret names or values from SW8-a.
- SW8-f: One production build serves both roles on port 3000. In separate tabs sign in as a customer and as staff. Each tab shows only its own workspace and sends only its matching token.

## 5. Edge cases
- The staff password box accepts any text; it does not trim or change the password before sending.
- A wrong password shows the same error for every wrong value; the page never shows whether a setting exists.
- A 401 in any panel returns to login and clears the staff token; another staff session is not opened automatically.
- Double-click on Send, Triage, login or any ticket action sends one request only.
- A long reply wraps in the chat area; the page does not scroll sideways on a laptop screen.
- Empty staff reply, empty log and no tickets each show a clear empty message, not a blank panel or `undefined`.
- A refund approval card is tied to one chat; a new chat clears it.
- A ticket action on a resolved/closed ticket shows the backend error and keeps the ticket unchanged.
- If the backend is down, each panel shows a friendly message and the page does not crash.
- The staff dashboard has no customer support screens, no source citations from the help center and no customer login.

## 6. Not included
- Streaming replies or push updates
- Personal staff accounts, roles or permissions
- Editing or deleting tickets, merging tickets or changing summaries
- A second backend, a second database or staff routes on a different port
- Phone-size layout (the staff page targets a laptop; the customer page stays phone-friendly)
- Deployment and HTTPS (bonus)
- Frontend unit or end-to-end test framework (hand checklist, typecheck, build and secret scan is the minimum)

## 7. Questions and client answers
The client is not available, so these are open points. Each row says what we assume. Confirm each one with your lead, then change the row to the client's answer.
| Question | Client's answer |
|---|---|
| Should the staff page be one dashboard with tabs or separate routes? (SW2) | Assumed one dashboard at `/dashboard` with four tabs; login is `/`. |
| Where is the staff token kept? (SW1) | Assumed `sessionStorage` under `qb_staff_token`, like the customer token, never in the URL. |
| Is a reject reason required on the staff page? (SW3) | Assumed no; an empty reason is sent as `No reason given`, like the terminal. |
| Which tickets does the list show? (SW6) | Assumed open tickets only, in T11 order; one ticket can be opened by ID. |
| Does the staff page need a phone layout? (SW8) | Assumed no; it targets a laptop. The customer page keeps its phone layout. |
| Should the staff page show customer chat sources? (SW2) | Assumed no: staff chat is the Phase 1 staff copilot, not the help center assistant. |
| Is a frontend test framework required? (SW8) | Assumed no: hand checklist, `tsc`, `npm run build` and secret scan. |
| Which origin serves both roles? (SW8) | The shared app uses `http://localhost:3000`. |

## 8. Change log
- v1 (2026-12-26): first version (Draft). Separate staff Next.js page for the Phase 1 copilot, sharing the customer backend. Awaiting review and approval.
- v2 (2026-12-26, Draft): Shared login and role-based access in the existing app. Awaiting review.
- v3 (2026-12-28, Done): Verified SW1 to SW8 on the feature branch. TypeScript, the production build, the secret scan and 386 offline tests passed. Chrome checks covered both roles in separate tabs with an isolated FastAPI backend and scripted responses.
