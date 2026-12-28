# Plan: Staff web page

- Spec: `specs/10-staff-web/spec.md`

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Extend Feature 7 in place. Reuse its strict TypeScript setup, styles, API client and types. Render one credential form at a time. Open the matching workspace only after the backend authenticates that form. Keep one role per tab and isolate staff components and session data.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `web/app/page.tsx` | Changed | Shared login selector and existing customer flow |
| `web/app/chat/page.tsx` | Changed | Check the customer role before mounting chat |
| `web/components/LoginForm.tsx` | Changed | Share submission state with the role selector |
| `web/components/ChatWindow.tsx` | Changed | Clear both roles on logout and ignore stale session responses |
| `web/app/dashboard/page.tsx` | New | Auth guard and four-tab dashboard shell |
| `web/app/globals.css` | Changed | Shared login, mobile customer view and laptop dashboard |
| `web/components/StaffLogin.tsx` | New | Password form, error message and token storage |
| `web/components/StaffDashboard.tsx` | New | Tabs and logout |
| `web/components/StaffChat.tsx` | New | Chat, tool steps, New chat and approval card |
| `web/components/ApprovalCard.tsx` | New | Refund details, Approve/Reject and reason input |
| `web/components/LogsPanel.tsx` | New | Summary counts, last 20 lines and Refresh |
| `web/components/TriagePanel.tsx` | New | Message box and triage result |
| `web/components/TicketsPanel.tsx` | New | Open ticket list, details, reply, status and refund actions |
| `web/lib/api.ts` | Changed | Add staff methods and role-specific bearer handling |
| `web/lib/types.ts` | Changed | Add staff request and response types |
| `specs/10-staff-web/tasks.md` | Changed | Tick the hand checklist as the page is tried |

## 3. Data
The browser keeps only public and session data:

```
sessionStorage:
  qb_staff_token = "<staff token>"
  qb_staff_name  = "Support staff"
```

Each chat turn holds the staff message, an optional backend result and an optional error. The result has `chat_id`, `reply`, `tool_steps` and `pending_approval`. The API returns steps and reply together. The UI lists steps in order above the reply and preserves earlier steps when resuming an approval.

`StaffApproval`:

```
{
  tool: "issue_refund",
  order_id: "QB-1001",
  sku: "F-102",
  reason: "damaged",
  amount: 520,
  description: "Refund waiting for approval\n..."
}
```

The staff token is read from `sessionStorage` only by the dashboard and API client. It is never put in a URL, a message, a ticket reply or a log.

## 4. Functions
The API client reads the token from the current tab. All staff operations except login and logout accept an AbortSignal as the final argument so that a panel can cancel its pending requests when unmounted.

| Function | Input | Output | Rules |
|---|---|---|---|
| `staffLogin(password)` | staff password | stores the token and display name in this tab | SW1 |
| `staffLogout()` | token | calls staff logout and clears local state | SW7 |
| `sendStaffMessage(chatId, message, signal)` | token, chat ID, message | staff chat response | SW2, SW3 |
| `sendStaffDecision(chatId, decision, reason, signal)` | token, chat ID, decision, reason | staff chat response | SW3 |
| `getLogs(last, signal)` | token and count | summary and readable lines | SW4 |
| `triageMessage(text, signal)` | token and text | triage result | SW5 |
| `validateStaffSession(signal)` | cancellation signal | verifies staff access via the ticket list | SW7 |
| `getStaffTickets(signal)` | token | open ticket list | SW6 |
| `getTicket(ticketId, signal)` | token and ID | full ticket | SW6 |
| `replyTicket(ticketId, text, signal)` | token, ID, text | action result | SW6 |
| `setTicketStatus(ticketId, status, signal)` | token, ID, status | action result | SW6 |
| `approveRefundTicket(ticketId, signal)` | token and ID | refund result | SW6 |
| `rejectRefundTicket(ticketId, reason, signal)` | token, ID, reason | action result | SW6 |

The shared client sends login requests without a token. For protected calls, select only the matching token. On staff refresh, validate access via `GET /api/staff/tickets` before showing the dashboard. On logout call the active logout endpoint. On logout or protected 401 clear both sessions, reset views and discard stale responses.
The API client uses `NEXT_PUBLIC_API_BASE_URL` and adds `Authorization: Bearer <token>` to protected requests. A protected 401 clears both sessions and returns the user to `/`. Errors use the backend's `detail` text when present.

## 5. Screens
- `/`: Customer and Staff selector. Show only the selected login form and clear fields on switch. Customer success continues the existing chat flow. Staff success opens `/dashboard`.
- `/dashboard`, tab Chat: conversation list, tool-step chips, message box, Send, New chat, working note and refund approval card. Empty chat shows a short hint.
- `/dashboard`, tab Logs: 8 summary cards, last 20 lines, Refresh, empty message.
- `/dashboard`, tab Triage: message textarea, Triage button, result cards for category, priority, language, order ID, summary and needs human.
- `/dashboard`, tab Tickets: open ticket list (urgent first), selected ticket details, reply box, status select, Approve refund and Reject refund with reason.
- Header: `Support staff` name, connection state and Log out.

## 6. Test plan
There is no browser test framework. Use the hand checklist in `specs/10-staff-web/tasks.md` plus code checks. The checklist covers:

| Test name | Checks criterion | Test file |
|---|---|---|
| Login checklist | SW1-a to SW1-e | `specs/10-staff-web/tasks.md` |
| Chat and tool-step checklist | SW2-a to SW2-g | `specs/10-staff-web/tasks.md` |
| Approval checklist | SW3-a to SW3-f | `specs/10-staff-web/tasks.md` |
| Logs checklist | SW4-a to SW4-e | `specs/10-staff-web/tasks.md` |
| Triage checklist | SW5-a to SW5-c | `specs/10-staff-web/tasks.md` |
| Tickets checklist | SW6-a to SW6-g | `specs/10-staff-web/tasks.md` |
| Session and separation checklist | SW7-a to SW7-f | `specs/10-staff-web/tasks.md` |
| Build and secret scan | SW8-a to SW8-f | `specs/10-staff-web/tasks.md` |

Backend tests for the staff routes live in `tests/test_staff_api.py` in Feature 9; the staff page depends on those routes.

## 7. Risks
- The staff page can look like the customer page and confuse users. Use a clear staff title and distinct navigation; keep all four staff areas visible in the header.
- Guard against stale state on Back, refresh or role changes. Reject conflicting tokens and require a new login. FastAPI checks every protected operation.
- `sessionStorage` is per tab. A refresh must keep the token; a new tab asks for the password again. This is acceptable for the staff page.
- The approval card must not disappear before the backend reply. Keep the pending details in state until a final reply arrives.
- A long ticket detail can break the laptop layout. Use a scrollable details panel and wrap long text.
- The staff token must never go into a URL. Keep navigation as tabs, not token query strings.
- The build can accidentally include a secret if a developer copies `.env`. Keep only `NEXT_PUBLIC_API_BASE_URL` in `web/.env.example` and scan the build.

## 8. Task order
1. Extend the login and API client in `web/`. Verify customer sign-in and staff sign-in.
2. Add the dashboard shell, auth guard, logout and 401 handling.
3. Add the chat, tool steps and refund approval card.
4. Add the logs and triage areas.
5. Add the ticket list and ticket actions.
6. Finish the hand checklist, secret scan, typecheck, build and final checks; mark the spec Done.
